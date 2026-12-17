"""LeadFlow AI — Streamlit CRM & Agentic Operations Dashboard."""

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from app.agents.capture import capture_instagram_lead, capture_website_lead
from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models import (
    ActionLog,
    HumanReviewItem,
    Lead,
    LeadEvent,
    ScoringHistory,
    WorkflowExecutionLog,
)
from app.services.review_service import decide_review_item
from app.workflow import run_lead_workflow

init_db()
settings = get_settings()

st.set_page_config(
    page_title="LeadFlow AI — Agentic Lead Automation",
    page_icon="⚡",
    layout="wide",
)

st.markdown(
    """
    <style>
    .metric-card {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 14px 18px;
    }
    .badge-hot { color: #dc2626; font-weight: 700; }
    .badge-warm { color: #d97706; font-weight: 700; }
    .badge-cold { color: #2563eb; font-weight: 700; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.sidebar.title("⚡ LeadFlow AI")
st.sidebar.caption(f"Mode: `{settings.llm_mode}` | Prompt: `{settings.qualification_prompt_version}`")

page = st.sidebar.radio(
    "Navigation",
    [
        "Overview",
        "Lead Capture",
        "Lead Management",
        "Workflow Execution",
        "Human Review",
        "Evaluation Dashboard",
    ],
)

EXAMPLES_DIR = Path(__file__).resolve().parent / "examples"
RESULTS_DIR = Path(__file__).resolve().parent / "evaluation" / "results"


def get_session():
    return SessionLocal()


# ---------------------------------------------------------------------------
# 1. OVERVIEW
# ---------------------------------------------------------------------------
if page == "Overview":
    st.title("LeadFlow AI — Overview")
    db = get_session()
    try:
        leads = db.query(Lead).order_by(Lead.updated_at.desc()).all()
        reviews = db.query(HumanReviewItem).all()
        actions = db.query(ActionLog).order_by(ActionLog.created_at.desc()).limit(15).all()

        total_leads = len(leads)
        hot_count = sum(1 for l in leads if l.classification == "Hot")
        warm_count = sum(1 for l in leads if l.classification == "Warm")
        cold_count = sum(1 for l in leads if l.classification == "Cold")
        pending_reviews = sum(1 for r in reviews if r.status == "pending")
        dup_count = sum(l.duplicate_count or 0 for l in leads)

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Total Leads", total_leads)
        c2.metric("🔥 Hot Leads", hot_count)
        c3.metric("🌤️ Warm Leads", warm_count)
        c4.metric("❄️ Cold Leads", cold_count)
        c5.metric("🛡️ Pending Review", pending_reviews)
        c6.metric("♻️ Duplicates", dup_count)

        st.divider()
        col_left, col_right = st.columns(2)
        with col_left:
            st.subheader("Lead Source Distribution")
            if leads:
                src_df = pd.Series([l.primary_source for l in leads]).value_counts()
                st.bar_chart(src_df)
            else:
                st.info("No leads captured yet.")

        with col_right:
            st.subheader("Lead Classification Distribution")
            if leads:
                cls_df = pd.Series([l.classification or "Unclassified" for l in leads]).value_counts()
                st.bar_chart(cls_df)
            else:
                st.info("No classified leads yet.")

        st.subheader("Recent Activity")
        if actions:
            act_rows = [
                {
                    "Time": a.created_at.strftime("%Y-%m-%d %H:%M:%S") if a.created_at else "",
                    "Lead ID": a.lead_id,
                    "Action Type": a.action_type,
                    "Classification": a.classification or "-",
                    "Priority": a.priority,
                    "Status": a.status,
                    "Summary": a.summary,
                }
                for a in actions
            ]
            st.dataframe(pd.DataFrame(act_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No actions logged yet. Capture a lead in the Lead Capture tab.")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. LEAD CAPTURE
# ---------------------------------------------------------------------------
elif page == "Lead Capture":
    st.title("Lead Capture")
    st.caption("Ingest leads from Instagram, Website, or raw JSON payloads.")

    demo_files = {
        "Hot Lead (Instagram)": EXAMPLES_DIR / "hot_lead_ig.json",
        "Warm Lead (Website)": EXAMPLES_DIR / "warm_lead_web.json",
        "Cold Lead (Instagram)": EXAMPLES_DIR / "cold_lead_ig.json",
        "Adversarial Lead (Website)": EXAMPLES_DIR / "adversarial_lead_web.json",
    }

    st.subheader("Preconfigured Demo Examples")
    cols = st.columns(4)
    for idx, (label, fpath) in enumerate(demo_files.items()):
        if cols[idx].button(f"Load {label}", use_container_width=True):
            if fpath.exists():
                st.session_state["demo_json"] = fpath.read_text(encoding="utf-8")
                st.session_state["demo_source"] = "instagram" if "Instagram" in label else "website"

    tab_ig, tab_web, tab_json = st.tabs(["Instagram Form", "Website Form", "JSON Payload"])

    with tab_ig:
        with st.form("ig_form"):
            ig_event = st.text_input("Event ID", value="ig_ui_001")
            ig_user = st.text_input("Instagram Username", value="rahul123")
            ig_msg = st.text_area(
                "Direct Message",
                value="I need a business website. My budget is Rs 50000 and I need it within 7 days.",
            )
            submit_ig = st.form_submit_button("Submit & Process Instagram Lead")
        if submit_ig:
            db = get_session()
            try:
                res = run_lead_workflow(
                    db=db,
                    source="instagram",
                    raw_payload={"event_id": ig_event, "username": ig_user, "message": ig_msg},
                )
                st.success(f"Processed {res.lead_id} | Status: {res.status} | Classification: {res.classification} ({res.total_score}/100)")
                st.json(res.model_dump(mode="json"))
            except Exception as exc:
                st.error(f"Error: {exc}")
            finally:
                db.close()

    with tab_web:
        with st.form("web_form"):
            web_event = st.text_input("Event ID", value="web_ui_001")
            web_name = st.text_input("Customer Name", value="Rahul Sharma")
            web_email = st.text_input("Email", value="rahul@example.com")
            web_phone = st.text_input("Phone", value="9876543210")
            web_req = st.text_area("Requirement", value="Business website and SEO setup")
            c_b, c_t = st.columns(2)
            web_budget = c_b.number_input("Budget (INR)", min_value=0, value=50000, step=5000)
            web_timeline = c_t.text_input("Timeline", value="7 days")
            submit_web = st.form_submit_button("Submit & Process Website Lead")
        if submit_web:
            db = get_session()
            try:
                res = run_lead_workflow(
                    db=db,
                    source="website",
                    raw_payload={
                        "event_id": web_event,
                        "name": web_name,
                        "email": web_email,
                        "phone": web_phone,
                        "requirement": web_req,
                        "budget": web_budget,
                        "currency": "INR",
                        "timeline": web_timeline,
                    },
                )
                st.success(f"Processed {res.lead_id} | Status: {res.status} | Classification: {res.classification} ({res.total_score}/100)")
                st.json(res.model_dump(mode="json"))
            except Exception as exc:
                st.error(f"Error: {exc}")
            finally:
                db.close()

    with tab_json:
        default_src = st.session_state.get("demo_source", "instagram")
        src_choice = st.selectbox("Source", ["instagram", "website"], index=0 if default_src == "instagram" else 1)
        raw_json_str = st.text_area(
            "JSON Payload",
            value=st.session_state.get("demo_json", ""),
            height=200,
        )
        if st.button("Submit & Process JSON"):
            db = get_session()
            try:
                payload = json.loads(raw_json_str)
                res = run_lead_workflow(db=db, source=src_choice, raw_payload=payload)
                st.success(f"Processed {res.lead_id} | Status: {res.status} | Classification: {res.classification}")
                st.json(res.model_dump(mode="json"))
            except Exception as exc:
                st.error(f"Failed to process JSON: {exc}")
            finally:
                db.close()


# ---------------------------------------------------------------------------
# 3. LEAD MANAGEMENT
# ---------------------------------------------------------------------------
elif page == "Lead Management":
    st.title("Lead Management")
    db = get_session()
    try:
        leads = db.query(Lead).order_by(Lead.updated_at.desc()).all()
        f1, f2, f3, f4 = st.columns(4)
        search_q = f1.text_input("Search (name, email, phone, requirement)")
        cls_filter = f2.selectbox("Classification", ["All", "Hot", "Warm", "Cold"])
        src_filter = f3.selectbox("Source", ["All", "instagram", "website"])
        status_filter = f4.selectbox(
            "Status",
            ["All", "New", "Qualifying", "Scored", "Follow-up Sent", "Handed Over", "Closed", "Opted-out"],
        )

        filtered = []
        for l in leads:
            if cls_filter != "All" and l.classification != cls_filter:
                continue
            if src_filter != "All" and l.primary_source != src_filter:
                continue
            if status_filter != "All" and l.status != status_filter:
                continue
            if search_q:
                blob = f"{l.lead_id} {l.customer_name or ''} {l.email or ''} {l.phone or ''} {l.requirement or ''}".lower()
                if search_q.lower() not in blob:
                    continue
            filtered.append(l)

        if filtered:
            df = pd.DataFrame(
                [
                    {
                        "Lead ID": l.lead_id,
                        "Source": l.primary_source,
                        "Name": l.customer_name or l.instagram_username or "-",
                        "Email": l.email or "-",
                        "Phone": l.phone or "-",
                        "Budget": f"{l.currency or ''} {l.budget:g}" if l.budget is not None else "-",
                        "Timeline (d)": l.timeline_days if l.timeline_days is not None else "-",
                        "Score": l.latest_score if l.latest_score is not None else "-",
                        "Class": l.classification or "-",
                        "Status": l.status,
                    }
                    for l in filtered
                ]
            )
            st.dataframe(df, use_container_width=True, hide_index=True)

            selected_id = st.selectbox("Inspect Lead Details", [l.lead_id for l in filtered])
            lead = next(l for l in filtered if l.lead_id == selected_id)
            st.subheader(f"Lead Detail: {lead.lead_id}")

            c_info, c_score = st.columns(2)
            with c_info:
                st.markdown("**Extracted Information**")
                st.write(
                    {
                        "customer_name": lead.customer_name,
                        "instagram_username": lead.instagram_username,
                        "email": lead.email,
                        "phone": lead.phone,
                        "budget": lead.budget,
                        "currency": lead.currency,
                        "timeline_days": lead.timeline_days,
                        "purchase_intent": lead.purchase_intent,
                        "requirement_fit": lead.requirement_fit,
                        "missing_information": lead.missing_information,
                        "extraction_confidence": lead.extraction_confidence,
                        "supporting_evidence": lead.supporting_evidence,
                    }
                )
                st.markdown("**AI Qualification Summary**")
                st.info(lead.qualification_summary or "No summary recorded.")

            with c_score:
                st.markdown("**Latest Scoring Breakdown**")
                latest_score = (
                    db.query(ScoringHistory)
                    .filter(ScoringHistory.lead_id == lead.lead_id)
                    .order_by(ScoringHistory.created_at.desc())
                    .first()
                )
                if latest_score:
                    st.metric("Total Score", f"{latest_score.total_score}/100 ({latest_score.classification})")
                    st.json(latest_score.parameter_scores)
                    st.caption(latest_score.scoring_explanation)
                else:
                    st.info("No scoring record yet.")

            st.markdown("**Action History**")
            lead_actions = db.query(ActionLog).filter(ActionLog.lead_id == lead.lead_id).all()
            if lead_actions:
                for act in lead_actions:
                    with st.expander(f"{act.action_type} | {act.status} | Priority: {act.priority}"):
                        st.write(act.summary)
                        if act.draft_message:
                            st.code(act.draft_message, language="text")
            else:
                st.info("No actions recorded for this lead.")
        else:
            st.info("No leads match the current filters.")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 4. WORKFLOW EXECUTION
# ---------------------------------------------------------------------------
elif page == "Workflow Execution":
    st.title("Workflow Execution Traces")
    st.caption("LangGraph pipeline stages: Capture → Qualify → Validate → Store → Score → Act → Audit")
    db = get_session()
    try:
        logs = db.query(WorkflowExecutionLog).order_by(WorkflowExecutionLog.started_at.desc()).limit(100).all()
        if logs:
            rows = [
                {
                    "Run ID": w.run_id,
                    "Lead ID": w.lead_id or "-",
                    "Source": w.source,
                    "Event ID": w.source_event_id,
                    "Status": w.status,
                    "Stages": " → ".join(w.stages_completed or []),
                    "LLM Mode": w.llm_mode_used or "-",
                    "Prompt": w.prompt_version or "-",
                    "Retries": w.retry_count,
                    "Latency (ms)": w.latency_ms,
                    "Error": w.error_message or "-",
                }
                for w in logs
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

            sel_run = st.selectbox("Inspect Stage Details", [w.run_id for w in logs])
            w_item = next(w for w in logs if w.run_id == sel_run)
            st.json(w_item.stage_details or {})
        else:
            st.info("No workflow executions recorded yet.")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 5. HUMAN REVIEW
# ---------------------------------------------------------------------------
elif page == "Human Review":
    st.title("Human-in-the-Loop Review Queue")
    db = get_session()
    try:
        pending = db.query(HumanReviewItem).filter(HumanReviewItem.status == "pending").order_by(HumanReviewItem.created_at.desc()).all()
        history = db.query(HumanReviewItem).filter(HumanReviewItem.status != "pending").order_by(HumanReviewItem.decided_at.desc()).all()

        st.subheader(f"Pending Reviews ({len(pending)})")
        if pending:
            for item in pending:
                with st.expander(f"[{item.risk_level.upper()}] {item.review_id} — Lead {item.lead_id}", expanded=True):
                    st.write(f"**Escalation Reason:** {item.reason}")
                    if item.suspicious_indicators:
                        st.warning(f"Suspicious Indicators: {item.suspicious_indicators}")
                    if item.conflicting_fields:
                        st.warning(f"Conflicting Fields: {item.conflicting_fields}")
                    st.code(item.raw_excerpt or "", language="text")

                    reviewer = st.text_input("Reviewer Name", value="admin", key=f"rev_{item.review_id}")
                    notes = st.text_input("Decision Notes", value="", key=f"notes_{item.review_id}")
                    b1, b2 = st.columns(2)
                    if b1.button("✅ Approve", key=f"app_{item.review_id}", use_container_width=True):
                        decide_review_item(db, item.review_id, "approved", reviewer, notes)
                        st.rerun()
                    if b2.button("❌ Reject", key=f"rej_{item.review_id}", use_container_width=True):
                        decide_review_item(db, item.review_id, "rejected", reviewer, notes)
                        st.rerun()
        else:
            st.success("No pending items in the human review queue.")

        st.subheader("Audit Trail (Resolved Reviews)")
        if history:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Review ID": h.review_id,
                            "Lead ID": h.lead_id,
                            "Status": h.status,
                            "Risk": h.risk_level,
                            "Reviewer": h.reviewer or "-",
                            "Notes": h.decision_notes or "-",
                            "Reason": h.reason,
                            "Decided At": h.decided_at.strftime("%Y-%m-%d %H:%M:%S") if h.decided_at else "-",
                        }
                        for h in history
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No resolved review decisions yet.")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 6. EVALUATION DASHBOARD
# ---------------------------------------------------------------------------
elif page == "Evaluation Dashboard":
    st.title("Evaluation Dashboard")
    if st.button("🔄 Run Offline Evaluation Harness"):
        with st.spinner("Running 42 synthetic cases across Prompt v1 and v2..."):
            subprocess.run([sys.executable, "evaluation/evaluate.py", "--mode", "offline"], check=True)
        st.success("Evaluation completed!")

    summary_path = RESULTS_DIR / "summary.json"
    cases_path = RESULTS_DIR / "evaluation_results.json"
    cm_path = RESULTS_DIR / "confusion_matrix.png"
    cmp_path = RESULTS_DIR / "prompt_comparison.png"

    if summary_path.exists():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        st.caption(f"Evaluation Mode: `{summary['evaluation_mode']}` | Dataset Size: `{summary['dataset_size']}` cases")

        v2 = summary["v2"]
        v1 = summary["v1"]

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Accuracy (v2)", f"{v2['classification_accuracy']:.1%}")
        c2.metric("Macro Precision", f"{v2['macro_precision']:.1%}")
        c3.metric("Macro Recall", f"{v2['macro_recall']:.1%}")
        c4.metric("Macro F1", f"{v2['macro_f1']:.1%}")
        c5.metric("Guardrail Rate", f"{v2['guardrail_detection_rate']:.1%}")

        c6, c7, c8, c9 = st.columns(4)
        c6.metric("Schema Validation", f"{v2['schema_validation_success_rate']:.1%}")
        c7.metric("Deduplication Acc", f"{v2['duplicate_detection_accuracy']:.1%}")
        c8.metric("False Positive Rate", f"{v2['false_positive_rate']:.1%}")
        c9.metric("Avg Latency (ms)", f"{v2['avg_latency_ms']} ms")

        img1, img2 = st.columns(2)
        if cm_path.exists():
            img1.image(str(cm_path), caption="Confusion Matrix (Prompt v2)")
        if cmp_path.exists():
            img2.image(str(cmp_path), caption="Prompt v1 vs Prompt v2 Comparison")

        if cases_path.exists():
            st.subheader("Per-Case Results & Failure Analysis")
            all_rows = json.loads(cases_path.read_text(encoding="utf-8"))
            v2_rows = [r for r in all_rows if r["prompt_version"] == "v2"]
            df_eval = pd.DataFrame(v2_rows)
            show_failures_only = st.checkbox("Show mismatches / failures only")
            if show_failures_only:
                df_eval = df_eval[
                    (df_eval["actual_action"] != df_eval["expected_action"])
                    | (
                        df_eval["expected_classification"].notna()
                        & (df_eval["actual_classification"] != df_eval["expected_classification"])
                    )
                ]
            st.dataframe(df_eval, use_container_width=True, hide_index=True)
    else:
        st.warning("No evaluation results found yet. Click 'Run Offline Evaluation Harness' above.")
