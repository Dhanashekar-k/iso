"""Goal 2 Phase 2: Formal fact extraction from Shared Phase 1 evidence.

This stage is the LLM stage for model-checker construction. It converts Phase 1
knowledge-base/evidence blocks into typed formal facts. It does not generate NuSMV.

Processing strategy:
- Text evidence can be grouped into batches.
- Tables are processed independently.
- Figures/images are processed independently as textual descriptions.
"""

from __future__ import annotations

import argparse
import json
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List

from tqdm import tqdm

from .llm_client import maybe_build_client
from .loaders import (
    EvidenceItem,
    build_tasks,
    load_phase1_evidence,
    make_evidence_payload,
    write_json,
    write_jsonl,
)
from .prompts import FORMAL_FACT_SYSTEM_PROMPT, build_formal_fact_user_prompt
from .schemas import (
    derive_nodes_and_edges,
    extract_requirement_ids,
    stable_id,
    validate_and_clean_fact,
)


def process_task(
    task: Dict[str, Any],
    *,
    client: Any,
    max_chars_per_item: int,
    min_confidence: float,
) -> Dict[str, Any]:
    """Process one LLM task.

    A task may contain:
    - one table,
    - one figure/image description,
    - or a batch of text evidence units.
    """
    items: List[EvidenceItem] = task["items"]
    payload = make_evidence_payload(items, max_chars_per_item=max_chars_per_item)

    if client is None:
        return {
            "task_id": task["task_id"],
            "task_kind": task.get("task_kind"),
            "ok": True,
            "llm_used": False,
            "items": [
                {
                    "evidence_ids": [ev.evidence_id],
                    "evidence_role": "dry_run_no_llm",
                    "scenario_tags": [],
                    "formal_facts": [
                        {
                            "fact_type": "unsupported_or_irrelevant",
                            "reason": "LLM disabled; formal fact extraction not performed",
                            "source_evidence_ids": [ev.evidence_id],
                            "requirement_ids": ev.requirement_ids or [],
                            "confidence": 0.0,
                        }
                    ],
                }
                for ev in items
            ],
        }

    user_prompt = build_formal_fact_user_prompt(
        task_kind=task["task_kind"],
        evidence_payload=payload,
    )

    obj = client.chat_json(
        system=FORMAL_FACT_SYSTEM_PROMPT,
        user=user_prompt,
    )

    if "items" not in obj or not isinstance(obj["items"], list):
        raise ValueError("LLM JSON missing top-level items list")

    return {
        "task_id": task["task_id"],
        "task_kind": task.get("task_kind"),
        "ok": True,
        "llm_used": True,
        **obj,
    }


def flatten_results(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Flatten task-level LLM results into item-level rows."""
    rows: List[Dict[str, Any]] = []

    for res in results:
        for item in res.get("items", []):
            if not isinstance(item, dict):
                continue

            item2 = dict(item)
            item2["task_id"] = res.get("task_id")
            item2["task_kind"] = res.get("task_kind")
            rows.append(item2)

    return rows


def collect_raw_facts(item_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Collect formal facts from item rows and fill missing provenance."""
    facts: List[Dict[str, Any]] = []

    for item in item_rows:
        evidence_ids = [str(x) for x in item.get("evidence_ids", [])]

        item_requirement_ids = (
            [str(x) for x in item.get("requirement_ids", [])]
            if item.get("requirement_ids")
            else []
        )

        for fact in item.get("formal_facts", []) or []:
            if not isinstance(fact, dict):
                continue

            f = dict(fact)

            if not f.get("source_evidence_ids"):
                f["source_evidence_ids"] = evidence_ids

            if not f.get("requirement_ids"):
                text = json.dumps(f, ensure_ascii=False)
                f["requirement_ids"] = sorted(
                    set(item_requirement_ids + extract_requirement_ids(text))
                )

            if not f.get("fact_id"):
                f["fact_id"] = stable_id(
                    "fact",
                    f.get("fact_type", "unknown"),
                    json.dumps(f, sort_keys=True, ensure_ascii=False),
                )

            f["task_id"] = item.get("task_id")
            f["task_kind"] = item.get("task_kind")
            facts.append(f)

    return facts


def summarize_tasks(tasks: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {
        "text_batch": 0,
        "table": 0,
        "figure": 0,
        "image": 0,
        "other": 0,
    }

    for task in tasks:
        kind = str(task.get("task_kind", "other")).lower()

        if "text" in kind:
            counts["text_batch"] += 1
        elif "table" in kind:
            counts["table"] += 1
        elif "figure" in kind:
            counts["figure"] += 1
        elif "image" in kind:
            counts["image"] += 1
        else:
            counts["other"] += 1

    counts["total"] = len(tasks)
    return counts


def print_task_summary(
    *,
    evidence_count: int,
    task_counts: Dict[str, int],
    llm_concurrency: int,
    text_batch_size: int,
) -> None:
    print(f"[Phase2] Evidence items: {evidence_count}")
    print(f"[Phase2] Text batches: {task_counts.get('text_batch', 0)}")
    print(f"[Phase2] Tables: {task_counts.get('table', 0)}")
    print(f"[Phase2] Figures: {task_counts.get('figure', 0)}")
    print(f"[Phase2] Images: {task_counts.get('image', 0)}")

    if task_counts.get("other", 0):
        print(f"[Phase2] Other tasks: {task_counts.get('other', 0)}")

    print(f"[Phase2] Total LLM tasks: {task_counts.get('total', 0)}")
    print(f"[Phase2] LLM concurrency: {llm_concurrency}")
    print(f"[Phase2] Text batch size: {text_batch_size}")


def run_tasks_sequential(
    tasks: List[Dict[str, Any]],
    *,
    client: Any,
    args: argparse.Namespace,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    results: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    for i, task in enumerate(
        tqdm(tasks, total=len(tasks), desc="Phase 2 LLM tasks"),
        start=1,
    ):
        try:
            res = process_task(
                task,
                client=client,
                max_chars_per_item=args.max_chars_per_item,
                min_confidence=args.min_confidence,
            )
            results.append(res)

            if args.verbose:
                print(
                    f"[Phase2] {i}/{len(tasks)} ok | "
                    f"{task['task_id']} | {len(task['items'])} item(s)"
                )

        except Exception as exc:
            err = {
                "task_id": task["task_id"],
                "task_kind": task.get("task_kind"),
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
            errors.append(err)

            if args.verbose:
                print(f"[Phase2] {i}/{len(tasks)} error | {task['task_id']} | {exc}")

    return results, errors


def run_tasks_concurrent(
    tasks: List[Dict[str, Any]],
    *,
    client: Any,
    args: argparse.Namespace,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    results: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    def one(task: Dict[str, Any]) -> Dict[str, Any]:
        return process_task(
            task,
            client=client,
            max_chars_per_item=args.max_chars_per_item,
            min_confidence=args.min_confidence,
        )

    with ThreadPoolExecutor(max_workers=args.llm_concurrency) as ex:
        fut_to_task = {ex.submit(one, task): task for task in tasks}
        done = 0

        for fut in tqdm(
            as_completed(fut_to_task),
            total=len(fut_to_task),
            desc="Phase 2 LLM tasks",
        ):
            task = fut_to_task[fut]
            done += 1

            try:
                res = fut.result()
                results.append(res)

                if args.verbose:
                    print(
                        f"[Phase2] {done}/{len(tasks)} ok | "
                        f"{task['task_id']} | {len(task['items'])} item(s)"
                    )

            except Exception as exc:
                err = {
                    "task_id": task["task_id"],
                    "task_kind": task.get("task_kind"),
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
                errors.append(err)

                if args.verbose:
                    print(
                        f"[Phase2] {done}/{len(tasks)} error | "
                        f"{task['task_id']} | {exc}"
                    )

    return results, errors


def run_pipeline(args: argparse.Namespace) -> None:
    phase1_root = Path(args.phase1_root).resolve()
    output_root = Path(args.output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    evidence_jsonl = (
        Path(args.evidence_jsonl).resolve() if args.evidence_jsonl else None
    )

    evidence = load_phase1_evidence(phase1_root, evidence_jsonl)

    if args.limit and args.limit > 0:
        evidence = evidence[: args.limit]

    if not evidence:
        raise RuntimeError(
            f"No evidence items found under {phase1_root}. "
            "Pass --evidence-jsonl explicitly if needed."
        )

    write_jsonl(
        output_root / "evidence_manifest.jsonl",
        [ev.to_dict() for ev in evidence],
    )

    tasks = build_tasks(
        evidence,
        text_batch_size=args.text_batch_size,
        max_task_chars=args.max_task_chars,
        max_chars_per_item=args.max_chars_per_item,
    )

    task_counts = summarize_tasks(tasks)

    print_task_summary(
        evidence_count=len(evidence),
        task_counts=task_counts,
        llm_concurrency=args.llm_concurrency,
        text_batch_size=args.text_batch_size,
    )

    write_json(
        output_root / "phase2_task_manifest.json",
        {
            "task_count": len(tasks),
            "task_counts": task_counts,
            "evidence_count": len(evidence),
            "text_batch_size": args.text_batch_size,
            "table_processing": "one table per LLM call",
            "figure_processing": "one figure/image description per LLM call",
            "max_task_chars": args.max_task_chars,
            "max_chars_per_item": args.max_chars_per_item,
            "llm_concurrency": args.llm_concurrency,
        },
    )

    client = maybe_build_client(
        api_base=args.llm_api_base,
        api_key=args.llm_api_key,
        model=args.model,
        timeout=args.llm_timeout,
        max_retries=args.llm_max_retries,
        temperature=args.temperature,
        max_output_tokens=args.llm_max_output_tokens,
        concurrency=args.llm_concurrency,
    )

    if client is None and not args.allow_no_llm:
        raise RuntimeError(
            "Phase 2 formal fact extraction requires an LLM. "
            "Provide --llm-api-base or use --allow-no-llm for dry-run only."
        )

    if args.llm_concurrency <= 1:
        results, errors = run_tasks_sequential(tasks, client=client, args=args)
    else:
        results, errors = run_tasks_concurrent(tasks, client=client, args=args)

    results.sort(key=lambda x: str(x.get("task_id", "")))
    errors.sort(key=lambda x: str(x.get("task_id", "")))

    item_rows = flatten_results(results)
    raw_facts = collect_raw_facts(item_rows)

    clean_facts: List[Dict[str, Any]] = []
    quarantined: List[Dict[str, Any]] = []

    for fact in raw_facts:
        default_evidence_ids = [str(x) for x in fact.get("source_evidence_ids", [])]
        default_requirement_ids = [str(x) for x in fact.get("requirement_ids", [])]

        ok, cleaned, reason = validate_and_clean_fact(
            fact,
            default_evidence_ids=default_evidence_ids,
            default_requirement_ids=default_requirement_ids,
            min_confidence=args.min_confidence,
        )

        if ok:
            clean_facts.append(cleaned)
        else:
            q = dict(cleaned)
            q["quarantine_reason"] = reason
            quarantined.append(q)

    derived = derive_nodes_and_edges(clean_facts)

    write_jsonl(output_root / "llm_item_outputs.jsonl", item_rows)
    write_jsonl(output_root / "formal_facts_raw.jsonl", raw_facts)
    write_jsonl(output_root / "formal_facts_clean.jsonl", clean_facts)
    write_jsonl(output_root / "quarantined_facts.jsonl", quarantined)

    write_jsonl(output_root / "message_nodes.jsonl", derived["message_nodes"])
    write_jsonl(output_root / "state_nodes.jsonl", derived["state_nodes"])
    write_jsonl(output_root / "message_pair_nodes.jsonl", derived["message_pair_nodes"])
    write_jsonl(output_root / "timer_nodes.jsonl", derived["timer_nodes"])
    write_jsonl(output_root / "response_code_nodes.jsonl", derived["response_code_nodes"])
    write_jsonl(output_root / "field_nodes.jsonl", derived["field_nodes"])
    write_jsonl(output_root / "property_nodes.jsonl", derived["property_nodes"])
    write_jsonl(
        output_root / "protocol_fact_edges.jsonl",
        derived["protocol_fact_edges"],
    )

    write_jsonl(output_root / "task_errors.jsonl", errors)

    clean_fact_count_by_type: Dict[str, int] = {}
    for f in clean_facts:
        fact_type = str(f.get("fact_type", "unknown"))
        clean_fact_count_by_type[fact_type] = (
            clean_fact_count_by_type.get(fact_type, 0) + 1
        )

    quarantine_count_by_reason: Dict[str, int] = {}
    for q in quarantined:
        reason = str(q.get("quarantine_reason", "unknown"))
        quarantine_count_by_reason[reason] = (
            quarantine_count_by_reason.get(reason, 0) + 1
        )

    report = {
        "phase": "goal2_phase2_formal_fact_extraction",
        "phase1_root": str(phase1_root),
        "output_root": str(output_root),
        "llm_used": client is not None,
        "model": getattr(client, "model", None) if client else None,
        "evidence_count": len(evidence),
        "task_count": len(tasks),
        "task_counts": task_counts,
        "task_error_count": len(errors),
        "raw_fact_count": len(raw_facts),
        "clean_fact_count": len(clean_facts),
        "quarantined_fact_count": len(quarantined),
        "clean_fact_count_by_type": clean_fact_count_by_type,
        "quarantine_count_by_reason": quarantine_count_by_reason,
        "processing_strategy": {
            "text": f"batched with text_batch_size={args.text_batch_size}",
            "tables": "one table per LLM call",
            "figures": "one figure/image description per LLM call",
        },
        "outputs": {
            "evidence_manifest": "evidence_manifest.jsonl",
            "task_manifest": "phase2_task_manifest.json",
            "llm_item_outputs": "llm_item_outputs.jsonl",
            "formal_facts_raw": "formal_facts_raw.jsonl",
            "formal_facts_clean": "formal_facts_clean.jsonl",
            "quarantined_facts": "quarantined_facts.jsonl",
            "message_nodes": "message_nodes.jsonl",
            "state_nodes": "state_nodes.jsonl",
            "message_pair_nodes": "message_pair_nodes.jsonl",
            "timer_nodes": "timer_nodes.jsonl",
            "response_code_nodes": "response_code_nodes.jsonl",
            "field_nodes": "field_nodes.jsonl",
            "property_nodes": "property_nodes.jsonl",
            "protocol_fact_edges": "protocol_fact_edges.jsonl",
            "task_errors": "task_errors.jsonl",
        },
    }

    write_json(output_root / "phase2_formal_coverage_report.json", report)

    print("[Phase2] Done.")
    print(json.dumps(report, indent=2))


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Goal 2 Phase 2 formal fact extraction from Shared Phase 1 outputs"
    )

    p.add_argument(
        "--phase1-root",
        required=True,
        help="Path to Shared Phase 1 output directory",
    )
    p.add_argument(
        "--output-root",
        required=True,
        help="Output directory for Phase 2 formal facts",
    )
    p.add_argument(
        "--evidence-jsonl",
        default=None,
        help="Optional explicit evidence_units/blocks JSONL path",
    )
    p.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Optional limit for debugging",
    )

    p.add_argument(
        "--llm-api-base",
        default=None,
        help="OpenAI-compatible API base, e.g. http://127.0.0.1:8000/v1",
    )
    p.add_argument("--llm-api-key", default="EMPTY")
    p.add_argument("--model", default=None)
    p.add_argument("--llm-timeout", type=int, default=240)
    p.add_argument("--llm-max-retries", type=int, default=3)
    p.add_argument("--llm-max-output-tokens", type=int, default=2200)
    p.add_argument("--temperature", type=float, default=0.0)
    p.add_argument(
        "--llm-concurrency",
        type=int,
        default=4,
        help="How many independent LLM calls to run concurrently",
    )
    p.add_argument(
        "--allow-no-llm",
        action="store_true",
        help="Dry-run only; writes unsupported placeholders",
    )

    p.add_argument(
        "--text-batch-size",
        type=int,
        default=4,
        help="Number of text evidence items per LLM call",
    )
    p.add_argument(
        "--max-task-chars",
        type=int,
        default=24000,
        help="Max chars in one LLM task before text batch is flushed",
    )
    p.add_argument(
        "--max-chars-per-item",
        type=int,
        default=9000,
        help="Max chars copied per evidence item",
    )
    p.add_argument("--min-confidence", type=float, default=0.80)
    p.add_argument("--verbose", action="store_true")

    return p


def main() -> None:
    args = build_arg_parser().parse_args()
    run_pipeline(args)


if __name__ == "__main__":
    main()