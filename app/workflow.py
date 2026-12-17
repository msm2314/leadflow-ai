"""LangGraph orchestration for Capture -> Qualify -> Validate -> Store -> Score -> Act -> Audit."""

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.agents.action import execute_lead_actions
from app.agents.capture import capture_instagram_lead, capture_website_lead
from app.agents.qualification import qualify_captured_lead
from app.agents.scoring import score_and_persist_lead
from app.agents.storage import store_qualified_lead
from app.config import get_settings
from app.models import Lead, WorkflowExecutionLog
from app.schemas import (
    ActionLogOut,
    InstagramLeadPayload,
    LeadProcessResponse,
    WebsiteLeadPayload,
)
from app.services.guardrails import evaluate_qualification_guardrails
from app.services.llm_service import LLMService
from app.state import LeadWorkflowState


def run_lead_workflow(
    db: Session,
    source: str,
    raw_payload: dict[str, Any],
    llm_service: Optional[LLMService] = None,
    prompt_version: Optional[str] = None,
) -> LeadProcessResponse:
    """Execute the full LangGraph workflow for an inbound lead event."""
    settings = get_settings()
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    source_event_id = str(raw_payload.get("event_id", "unknown"))
    effective_prompt_ver = prompt_version or settings.qualification_prompt_version
    start_ts = time.perf_counter()

    exec_log = WorkflowExecutionLog(
        run_id=run_id,
        source=source,
        source_event_id=source_event_id,
        status="running",
        current_stage="capture",
        stages_completed=[],
        stage_details={},
        retry_count=0,
        prompt_version=effective_prompt_ver,
    )
    db.add(exec_log)
    db.commit()

    service = llm_service or LLMService()
    stored_lead_holder: dict[str, Lead] = {}

    def node_capture(state: LeadWorkflowState) -> LeadWorkflowState:
        stages = list(state.get("stages_completed", []))
        details = dict(state.get("stage_details", {}))
        if state["source"] == "instagram":
            payload_obj = InstagramLeadPayload.model_validate(state["raw_payload"])
            captured = capture_instagram_lead(payload_obj)
        elif state["source"] == "website":
            payload_obj = WebsiteLeadPayload.model_validate(state["raw_payload"])
            captured = capture_website_lead(payload_obj)
        else:
            raise ValueError(f"Unsupported lead source: {state['source']}")

        stages.append("capture")
        details["capture"] = {"source": captured.source, "event_id": captured.source_event_id}
        return {
            "captured": captured,
            "current_stage": "qualify",
            "stages_completed": stages,
            "stage_details": details,
        }

    def node_qualify(state: LeadWorkflowState) -> LeadWorkflowState:
        stages = list(state.get("stages_completed", []))
        details = dict(state.get("stage_details", {}))
        captured = state["captured"]
        assert captured is not None

        qualified, retries, err = qualify_captured_lead(
            captured,
            llm_service=service,
            prompt_version=state.get("prompt_version"),
        )
        stages.append("qualify")
        details["qualify"] = {
            "llm_mode_used": qualified.llm_mode_used,
            "retry_count": retries,
            "confidence": qualified.extraction_confidence,
            "error": err,
        }
        return {
            "qualified": qualified,
            "retry_count": retries,
            "llm_mode_used": qualified.llm_mode_used,
            "error_message": err,
            "current_stage": "validate",
            "stages_completed": stages,
            "stage_details": details,
        }

    def node_validate(state: LeadWorkflowState) -> LeadWorkflowState:
        stages = list(state.get("stages_completed", []))
        details = dict(state.get("stage_details", {}))
        captured = state["captured"]
        qualified = state["qualified"]
        assert captured is not None and qualified is not None

        guardrail = evaluate_qualification_guardrails(qualified, captured.raw_message)
        stages.append("validate")
        details["validate"] = {
            "is_suspicious": guardrail.is_suspicious,
            "should_escalate": guardrail.should_escalate,
            "risk_level": guardrail.risk_level,
            "reasons": guardrail.reasons,
        }
        return {
            "guardrail": guardrail,
            "current_stage": "store",
            "stages_completed": stages,
            "stage_details": details,
        }

    def node_store(state: LeadWorkflowState) -> LeadWorkflowState:
        stages = list(state.get("stages_completed", []))
        details = dict(state.get("stage_details", {}))
        captured = state["captured"]
        qualified = state["qualified"]
        assert captured is not None and qualified is not None

        outcome = store_qualified_lead(db, captured, qualified)
        stored_lead_holder["lead"] = outcome.lead

        stages.append("store")
        details["store"] = {
            "lead_id": outcome.lead.lead_id,
            "is_duplicate_event": outcome.is_duplicate_event,
            "is_cross_source_duplicate": outcome.is_cross_source_duplicate,
            "conflicting_fields": list(outcome.conflicting_fields.keys()),
        }
        return {
            "lead_id": outcome.lead.lead_id,
            "is_duplicate_event": outcome.is_duplicate_event,
            "is_cross_source_duplicate": outcome.is_cross_source_duplicate,
            "conflicting_fields": outcome.conflicting_fields,
            "current_stage": "audit" if outcome.is_duplicate_event else "score",
            "stages_completed": stages,
            "stage_details": details,
        }

    def route_after_store(state: LeadWorkflowState) -> str:
        if state.get("is_duplicate_event"):
            return "audit"
        return "score"

    def node_score(state: LeadWorkflowState) -> LeadWorkflowState:
        stages = list(state.get("stages_completed", []))
        details = dict(state.get("stage_details", {}))
        qualified = state["qualified"]
        lead = stored_lead_holder["lead"]
        assert qualified is not None

        scoring = score_and_persist_lead(db, lead, qualified)
        stages.append("score")
        details["score"] = {
            "total_score": scoring.total_score,
            "classification": scoring.classification,
            "rubric_version": scoring.rubric_version,
        }
        return {
            "scoring": scoring,
            "current_stage": "act",
            "stages_completed": stages,
            "stage_details": details,
        }

    def node_act(state: LeadWorkflowState) -> LeadWorkflowState:
        stages = list(state.get("stages_completed", []))
        details = dict(state.get("stage_details", {}))
        captured = state["captured"]
        scoring = state["scoring"]
        guardrail = state["guardrail"]
        lead = stored_lead_holder["lead"]
        assert captured is not None and scoring is not None and guardrail is not None

        actions, review_id, escalation_reason = execute_lead_actions(
            db=db,
            lead=lead,
            source_event_id=captured.source_event_id,
            scoring=scoring,
            guardrail=guardrail,
            conflicting_fields=state.get("conflicting_fields"),
            raw_message=captured.raw_message,
            llm_service=service,
        )
        actions_out = [ActionLogOut.model_validate(a) for a in actions]
        stages.append("act")
        details["act"] = {
            "actions_count": len(actions_out),
            "review_id": review_id,
            "escalation_reason": escalation_reason,
        }
        return {
            "actions_created": actions_out,
            "review_id": review_id,
            "escalation_reason": escalation_reason,
            "current_stage": "audit",
            "stages_completed": stages,
            "stage_details": details,
        }

    def node_audit(state: LeadWorkflowState) -> LeadWorkflowState:
        stages = list(state.get("stages_completed", []))
        stages.append("audit")
        status = "duplicate_ignored" if state.get("is_duplicate_event") else (
            "pending_review" if state.get("review_id") else "completed"
        )
        return {
            "status": status,
            "current_stage": "completed",
            "stages_completed": stages,
        }

    graph = StateGraph(LeadWorkflowState)
    graph.add_node("capture", node_capture)
    graph.add_node("qualify", node_qualify)
    graph.add_node("validate", node_validate)
    graph.add_node("store", node_store)
    graph.add_node("score", node_score)
    graph.add_node("act", node_act)
    graph.add_node("audit", node_audit)

    graph.set_entry_point("capture")
    graph.add_edge("capture", "qualify")
    graph.add_edge("qualify", "validate")
    graph.add_edge("validate", "store")
    graph.add_conditional_edges(
        "store",
        route_after_store,
        {"audit": "audit", "score": "score"},
    )
    graph.add_edge("score", "act")
    graph.add_edge("act", "audit")
    graph.add_edge("audit", END)

    compiled = graph.compile()

    try:
        final_state = compiled.invoke(
            {
                "run_id": run_id,
                "source": source,
                "raw_payload": raw_payload,
                "prompt_version": effective_prompt_ver,
                "stages_completed": [],
                "stage_details": {},
                "retry_count": 0,
            }
        )
        latency_ms = round((time.perf_counter() - start_ts) * 1000, 2)

        exec_log.lead_id = final_state.get("lead_id")
        exec_log.status = final_state.get("status", "completed")
        exec_log.current_stage = final_state.get("current_stage", "completed")
        exec_log.stages_completed = final_state.get("stages_completed", [])
        exec_log.stage_details = final_state.get("stage_details", {})
        exec_log.retry_count = final_state.get("retry_count", 0)
        exec_log.llm_mode_used = final_state.get("llm_mode_used")
        exec_log.error_message = final_state.get("error_message")
        exec_log.latency_ms = latency_ms
        exec_log.completed_at = datetime.now(timezone.utc)
        db.commit()

        lead = stored_lead_holder.get("lead")
        scoring = final_state.get("scoring")
        return LeadProcessResponse(
            run_id=run_id,
            lead_id=final_state["lead_id"],
            source=source,
            source_event_id=source_event_id,
            status=final_state["status"],
            is_duplicate_event=final_state.get("is_duplicate_event", False),
            is_cross_source_duplicate=final_state.get("is_cross_source_duplicate", False),
            classification=scoring.classification if scoring else (lead.classification if lead else None),
            total_score=scoring.total_score if scoring else (lead.latest_score if lead else None),
            scoring=scoring,
            actions_created=final_state.get("actions_created", []),
            review_id=final_state.get("review_id"),
            escalation_reason=final_state.get("escalation_reason"),
            llm_mode_used=final_state.get("llm_mode_used", "offline"),
        )
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start_ts) * 1000, 2)
        db.rollback()
        exec_log = db.query(WorkflowExecutionLog).filter(WorkflowExecutionLog.run_id == run_id).first()
        if exec_log:
            exec_log.status = "failed"
            exec_log.error_message = str(exc)
            exec_log.latency_ms = latency_ms
            exec_log.completed_at = datetime.now(timezone.utc)
            db.commit()
        raise
