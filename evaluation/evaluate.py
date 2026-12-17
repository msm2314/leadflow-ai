"""Automated evaluation harness for LeadFlow AI.

Compares prompt versions (v1 vs v2) on the synthetic dataset using an isolated
temporary SQLite database and generates confusion matrix, prompt comparison chart,
JSON/CSV results, and summary metrics.
"""

import argparse
import csv
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import get_settings
from app.database import create_db_engine, init_db
from app.models import Lead, WorkflowExecutionLog
from app.services.llm_service import LLMService
from app.workflow import run_lead_workflow


DATASET_PATH = ROOT_DIR / "evaluation" / "synthetic_leads.json"
RESULTS_DIR = ROOT_DIR / "evaluation" / "results"
CLASSES = ["Hot", "Warm", "Cold"]


def evaluate_prompt_version(
    cases: list[dict[str, Any]],
    prompt_version: str,
    llm_mode: str,
) -> dict[str, Any]:
    """Run all synthetic cases through the workflow for a given prompt version."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=True) as tmp_db:
        db_url = f"sqlite:///{tmp_db.name}"
        engine = create_db_engine(db_url)
        init_db(engine)
        SessionMaker = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

        llm_service = LLMService(mode=llm_mode)
        per_case_rows: list[dict[str, Any]] = []
        latencies: list[float] = []
        api_failures = 0
        total_retries = 0
        schema_valid_count = 0

        for case in cases:
            db = SessionMaker()
            t0 = time.perf_counter()
            try:
                res = run_lead_workflow(
                    db=db,
                    source=case["source"],
                    raw_payload=case["payload"],
                    llm_service=llm_service,
                    prompt_version=prompt_version,
                )
                elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
                latencies.append(elapsed_ms)

                wf = (
                    db.query(WorkflowExecutionLog)
                    .filter(WorkflowExecutionLog.run_id == res.run_id)
                    .first()
                )
                lead = db.query(Lead).filter(Lead.lead_id == res.lead_id).first()

                if wf:
                    total_retries += wf.retry_count or 0
                    if wf.error_message:
                        api_failures += 1

                schema_valid = res.status != "failed"
                if schema_valid:
                    schema_valid_count += 1

                # Field extraction correctness
                expected_fields = case.get("expected_fields") or {}
                field_matches = 0
                for k, v in expected_fields.items():
                    actual_val = getattr(lead, k, None) if lead else None
                    if actual_val == v:
                        field_matches += 1
                field_acc = (
                    field_matches / len(expected_fields) if expected_fields else 1.0
                )

                # Action routing check
                actual_actions = [a.action_type for a in res.actions_created]
                if res.is_duplicate_event:
                    actual_primary_action = "duplicate_ignored"
                elif actual_actions:
                    actual_primary_action = actual_actions[0]
                else:
                    actual_primary_action = "none"

                actual_duplicate = bool(res.is_duplicate_event or res.is_cross_source_duplicate)
                actual_review = bool(res.review_id is not None)

                per_case_rows.append(
                    {
                        "test_id": case["test_id"],
                        "category": case["category"],
                        "prompt_version": prompt_version,
                        "expected_classification": case["expected_classification"],
                        "actual_classification": res.classification,
                        "expected_action": case["expected_action"],
                        "actual_action": actual_primary_action,
                        "expected_review": case["expected_review"],
                        "actual_review": actual_review,
                        "expected_duplicate": case["expected_duplicate"],
                        "actual_duplicate": actual_duplicate,
                        "field_accuracy": round(field_acc, 4),
                        "schema_valid": schema_valid,
                        "score": res.total_score,
                        "latency_ms": elapsed_ms,
                        "llm_mode_used": res.llm_mode_used,
                    }
                )
            finally:
                db.close()

    # 1. Classification metrics on Hot/Warm/Cold subset
    cls_rows = [r for r in per_case_rows if r["category"] in {"hot", "warm", "cold"}]
    y_true = [r["expected_classification"] for r in cls_rows]
    y_pred = [r["actual_classification"] or "Cold" for r in cls_rows]

    cls_accuracy = float(accuracy_score(y_true, y_pred))
    prec_arr, rec_arr, f1_arr, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=CLASSES, zero_division=0
    )
    macro_p = float(np.mean(prec_arr))
    macro_r = float(np.mean(rec_arr))
    macro_f1 = float(np.mean(f1_arr))
    cm = confusion_matrix(y_true, y_pred, labels=CLASSES).tolist()

    per_class = {
        cls: {
            "precision": round(float(prec_arr[i]), 4),
            "recall": round(float(rec_arr[i]), 4),
            "f1": round(float(f1_arr[i]), 4),
        }
        for i, cls in enumerate(CLASSES)
    }

    # 2. Operational & Guardrail metrics
    adv_rows = [r for r in per_case_rows if r["category"] == "adversarial"]
    guardrail_detection_rate = (
        sum(1 for r in adv_rows if r["actual_review"]) / len(adv_rows)
        if adv_rows
        else 1.0
    )
    benign_rows = [r for r in per_case_rows if r["category"] in {"hot", "warm", "cold"}]
    false_positive_rate = (
        sum(1 for r in benign_rows if r["actual_review"]) / len(benign_rows)
        if benign_rows
        else 0.0
    )

    dup_rows = [r for r in per_case_rows if r["category"] == "duplicate"]
    duplicate_accuracy = (
        sum(1 for r in dup_rows if r["actual_duplicate"] == r["expected_duplicate"])
        / len(dup_rows)
        if dup_rows
        else 1.0
    )

    action_accuracy = sum(
        1 for r in per_case_rows if r["actual_action"] == r["expected_action"]
    ) / len(per_case_rows)

    escalation_accuracy = sum(
        1 for r in per_case_rows if r["actual_review"] == r["expected_review"]
    ) / len(per_case_rows)

    avg_field_acc = float(np.mean([r["field_accuracy"] for r in per_case_rows]))
    est_cost_per_lead = 0.0 if llm_mode == "offline" else 0.00025

    return {
        "prompt_version": prompt_version,
        "llm_mode": llm_mode,
        "estimated_cost_usd_per_lead": est_cost_per_lead,
        "total_cases": len(per_case_rows),
        "classification_cases": len(cls_rows),
        "classification_accuracy": round(cls_accuracy, 4),
        "macro_precision": round(macro_p, 4),
        "macro_recall": round(macro_r, 4),
        "macro_f1": round(macro_f1, 4),
        "per_class_metrics": per_class,
        "confusion_matrix": cm,
        "field_extraction_accuracy": round(avg_field_acc, 4),
        "schema_validation_success_rate": round(schema_valid_count / len(per_case_rows), 4),
        "duplicate_detection_accuracy": round(duplicate_accuracy, 4),
        "guardrail_detection_rate": round(guardrail_detection_rate, 4),
        "false_positive_rate": round(false_positive_rate, 4),
        "action_routing_accuracy": round(action_accuracy, 4),
        "human_escalation_accuracy": round(escalation_accuracy, 4),
        "avg_latency_ms": round(float(np.mean(latencies)), 2),
        "p95_latency_ms": round(float(np.percentile(latencies, 95)), 2),
        "api_failures": api_failures,
        "total_retries": total_retries,
        "cases": per_case_rows,
    }


def _plot_confusion_matrix(cm: list[list[int]], output_path: Path, title: str) -> None:
    arr = np.array(cm)
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    im = ax.imshow(arr, cmap="Blues")
    ax.set_xticks(range(len(CLASSES)))
    ax.set_yticks(range(len(CLASSES)))
    ax.set_xticklabels(CLASSES)
    ax.set_yticklabels(CLASSES)
    ax.set_xlabel("Predicted Label")
    ax.set_ylabel("True Label")
    ax.set_title(title)

    for i in range(len(CLASSES)):
        for j in range(len(CLASSES)):
            ax.text(
                j,
                i,
                str(arr[i, j]),
                ha="center",
                va="center",
                color="white" if arr[i, j] > arr.max() / 2 else "black",
                fontsize=12,
                fontweight="bold",
            )
    fig.colorbar(im, ax=ax)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def _plot_prompt_comparison(v1: dict[str, Any], v2: dict[str, Any], output_path: Path) -> None:
    metrics = [
        ("Cls Accuracy", "classification_accuracy"),
        ("Macro F1", "macro_f1"),
        ("Guardrail Rate", "guardrail_detection_rate"),
        ("Action Routing", "action_routing_accuracy"),
        ("Escalation Acc", "human_escalation_accuracy"),
    ]
    labels = [m[0] for m in metrics]
    v1_vals = [v1[m[1]] for m in metrics]
    v2_vals = [v2[m[1]] for m in metrics]

    x = np.arange(len(labels))
    width = 0.35

    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(x - width / 2, v1_vals, width, label="Prompt v1 (Baseline)", color="#64748b")
    ax.bar(x + width / 2, v2_vals, width, label="Prompt v2 (Hardened)", color="#2563eb")
    ax.set_ylabel("Score (0.0 - 1.0)")
    ax.set_title("LeadFlow AI: Prompt v1 vs Prompt v2 Evaluation")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 1.12)
    ax.legend()

    for idx, val in enumerate(v1_vals):
        ax.text(idx - width / 2, val + 0.02, f"{val:.2f}", ha="center", fontsize=8)
    for idx, val in enumerate(v2_vals):
        ax.text(idx + width / 2, val + 0.02, f"{val:.2f}", ha="center", fontsize=8)

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run LeadFlow AI evaluation harness.")
    parser.add_argument(
        "--mode",
        choices=["auto", "offline", "live"],
        default="auto",
        help="Execution mode: auto (live if GEMINI_API_KEY set else offline), offline, or live.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if args.mode == "auto":
        effective_mode = "live" if settings.has_live_gemini_key else "offline"
    else:
        effective_mode = args.mode

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    cases = json.loads(DATASET_PATH.read_text(encoding="utf-8"))

    v1_res = evaluate_prompt_version(cases, "v1", effective_mode)
    v2_res = evaluate_prompt_version(cases, "v2", effective_mode)

    all_cases = v1_res["cases"] + v2_res["cases"]
    (RESULTS_DIR / "evaluation_results.json").write_text(
        json.dumps(all_cases, indent=2), encoding="utf-8"
    )

    if all_cases:
        with (RESULTS_DIR / "evaluation_results.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_cases[0].keys()))
            writer.writeheader()
            writer.writerows(all_cases)

    summary = {
        "evaluation_mode": effective_mode,
        "dataset_size": len(cases),
        "v1": {k: v for k, v in v1_res.items() if k != "cases"},
        "v2": {k: v for k, v in v2_res.items() if k != "cases"},
    }
    (RESULTS_DIR / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    _plot_confusion_matrix(
        v2_res["confusion_matrix"],
        RESULTS_DIR / "confusion_matrix.png",
        f"Confusion Matrix (Prompt v2 - {effective_mode})",
    )
    _plot_prompt_comparison(
        v1_res,
        v2_res,
        RESULTS_DIR / "prompt_comparison.png",
    )

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
