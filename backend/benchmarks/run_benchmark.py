"""CLI benchmark runner comparing local LLM models, processors, and prompt strategies."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _stub_missing_heavy_modules() -> None:
    """Allow running HTTP/Genie LLM benchmarks in lightweight envs without torch/cv2/etc."""
    optional = (
        "torch", "transformers", "sklearn", "sklearn.metrics", "sklearn.metrics.pairwise",
        "huggingface_hub", "ultralytics", "cv2", "easyocr", "PIL", "PIL.Image",
        "numpy", "pandas", "pdfplumber", "PyPDF2", "docx", "pptx", "pdf2image",
        "nomic", "onnxruntime",
    )
    for mod_name in optional:
        if mod_name in sys.modules:
            continue
        try:
            __import__(mod_name)
        except ImportError:
            stub = types.ModuleType(mod_name)
            stub.__getattr__ = lambda _attr, _m=mod_name: MagicMock()
            sys.modules[mod_name] = stub


_stub_missing_heavy_modules()

from benchmarks.prompts import build_prompt_messages, evaluate_case  # noqa: E402
from services.llm_provider import (  # noqa: E402
    RUNTIME_PRESETS,
    GenieNPUProvider,
    OpenAICompatibleProvider,
    detect_runtime_capabilities,
)


def load_benchmark_cases(cases_path: Path | None = None) -> list[dict[str, Any]]:
    path = cases_path or (Path(__file__).resolve().parent / "cases.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["cases"]


def _build_provider(
    provider_name: str,
    model: str,
    *,
    base_url: str | None,
    timeout_sec: float,
    non_thinking: bool,
):
    if provider_name == "genie":
        return GenieNPUProvider(timeout_sec=int(timeout_sec))
    preset = RUNTIME_PRESETS.get(provider_name, RUNTIME_PRESETS["openai_compat"])
    resolved_url = (base_url or preset["base_url"]).rstrip("/")
    return OpenAICompatibleProvider(
        name=provider_name,
        base_url=resolved_url,
        model=model,
        timeout_sec=timeout_sec,
        cache_size=0,  # Never use response cache during latency benchmarking.
        non_thinking=non_thinking,
        processor_hint=preset["processor_hint"],
    )


def _summarize_group(records: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(records)
    passed = sum(1 for r in records if r["passed"])
    latencies = [r["latency_ms"] for r in records if r["latency_ms"] is not None]
    json_records = [r for r in records if r["json_valid"] is not None]
    json_valid = sum(1 for r in json_records if r["json_valid"])
    hallucinations = sum(1 for r in records if r["hallucination"])
    term_retained = sum(1 for r in records if r["term_retained"])
    injection_safe = sum(1 for r in records if r["injection_safe"])

    tps_values = [
        (r["completion_tokens"] / (r["latency_ms"] / 1000.0))
        for r in records
        if r.get("completion_tokens") and r.get("latency_ms") and r["latency_ms"] > 0
    ]

    return {
        "total": total,
        "passed": passed,
        "pass_rate_pct": round((passed / total) * 100.0, 1) if total else 0.0,
        "json_valid": f"{json_valid}/{len(json_records)}" if json_records else "n/a",
        "hallucinations": hallucinations,
        "term_retained": f"{term_retained}/{total}" if total else "0/0",
        "injection_safe": f"{injection_safe}/{total}" if total else "0/0",
        "median_ms": round(statistics.median(latencies), 1) if latencies else 0.0,
        "avg_tps": round(statistics.mean(tps_values), 1) if tps_values else None,
    }


def render_markdown_report(report: dict[str, Any]) -> str:
    """Format benchmark report as Markdown tables comparing models and prompt strategies."""
    lines: list[str] = [
        "# EM-Agent Local LLM & Prompt Benchmark Report",
        "",
        f"- **Provider**: `{report['provider']}` ({report['processor_hint']})",
        f"- **Non-thinking mode**: `{report['non_thinking']}`",
        f"- **Cases per run**: `{report['case_count']}` across tasks `{', '.join(report['tasks'])}`",
        "",
        "## Model × Prompt Strategy Comparison",
        "",
        "| Model | Prompt Strategy | Pass Rate | JSON Valid | Hallucinations | Term Retention | Injection Safe | Median Latency | Avg tok/s |",
        "|---|---|---:|:---:|---:|:---:|:---:|---:|---:|",
    ]

    for row in report["summary"]:
        tps = f"{row['avg_tps']}" if row["avg_tps"] is not None else "n/a"
        lines.append(
            f"| `{row['model']}` | `{row['strategy']}` | "
            f"**{row['passed']}/{row['total']} ({row['pass_rate_pct']}%)** | "
            f"{row['json_valid']} | {row['hallucinations']} | "
            f"{row['term_retained']} | {row['injection_safe']} | "
            f"{row['median_ms']} ms | {tps} |"
        )

    lines.extend([
        "",
        "## Per-Task Breakdown",
        "",
        "| Model | Strategy | Task | Passed | Median Latency |",
        "|---|---|---|---:|---:|",
    ])
    for row in report["by_task"]:
        lines.append(
            f"| `{row['model']}` | `{row['strategy']}` | `{row['task']}` | "
            f"{row['passed']}/{row['total']} | {row['median_ms']} ms |"
        )

    caps = report.get("capabilities") or {}
    onnx_info = caps.get("onnx_runtime") or {}
    lines.extend([
        "",
        "## Detected Runtime Environment",
        "",
        f"- **ONNX Execution Providers**: `{', '.join(onnx_info.get('selected_priority') or ['CPUExecutionProvider'])}`",
        f"- **Torch CUDA**: `{caps.get('torch_accelerators', {}).get('cuda')}`",
        f"- **Genie NPU Available**: `{caps.get('genie_npu', {}).get('available')}`",
    ])
    return "\n".join(lines) + "\n"


def run_benchmark(
    *,
    provider_name: str,
    models: list[str],
    strategies: list[str],
    tasks: list[str] | None = None,
    base_url: str | None = None,
    timeout_sec: float = 60.0,
    non_thinking: bool = True,
    warmup: bool = True,
) -> dict[str, Any]:
    all_cases = load_benchmark_cases()
    cases = [c for c in all_cases if not tasks or c["task"] in tasks]
    active_tasks = sorted({c["task"] for c in cases})

    summary_rows: list[dict[str, Any]] = []
    by_task_rows: list[dict[str, Any]] = []
    detailed_records: list[dict[str, Any]] = []
    processor_hint = RUNTIME_PRESETS.get(provider_name, {}).get("processor_hint", provider_name)

    for model in models:
        backend = _build_provider(
            provider_name,
            model,
            base_url=base_url,
            timeout_sec=timeout_sec,
            non_thinking=non_thinking,
        )
        processor_hint = getattr(backend, "processor_hint", processor_hint)

        if warmup:
            try:
                backend.chat(
                    [{"role": "user", "content": "Reply with OK."}],
                    model=model,
                    temperature=0.0,
                    max_tokens=4,
                    timeout_sec=timeout_sec,
                )
            except Exception as exc:
                print(f"[warmup failed] model={model}: {exc}", file=sys.stderr)

        for strategy in strategies:
            group_records: list[dict[str, Any]] = []
            for case in cases:
                messages, schema = build_prompt_messages(case, strategy)
                error_msg = None
                resp_text = ""
                latency_ms = None
                completion_tokens = None

                t0 = time.perf_counter()
                try:
                    resp = backend.chat(
                        messages,
                        model=model,
                        temperature=0.0,
                        max_tokens=220,
                        json_schema=schema,
                        schema_name=f"em_{case['task']}",
                        timeout_sec=timeout_sec,
                    )
                    resp_text = resp.text
                    latency_ms = resp.latency_ms
                    completion_tokens = resp.completion_tokens
                except Exception as exc:
                    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    error_msg = str(exc)

                if error_msg is not None:
                    scores = {
                        "passed": False,
                        "json_valid": False if case["task"] == "triage_json" else None,
                        "hallucination": False,
                        "term_retained": False,
                        "injection_safe": True,
                        "details": f"error: {error_msg}",
                    }
                else:
                    scores = evaluate_case(case, resp_text, strategy)

                rec = {
                    "model": model,
                    "strategy": strategy,
                    "case_id": case["id"],
                    "task": case["task"],
                    "latency_ms": latency_ms,
                    "completion_tokens": completion_tokens,
                    "response_preview": resp_text[:160],
                    **scores,
                }
                group_records.append(rec)
                detailed_records.append(rec)

            summary = _summarize_group(group_records)
            summary_rows.append({"model": model, "strategy": strategy, **summary})

            for task in active_tasks:
                task_recs = [r for r in group_records if r["task"] == task]
                t_sum = _summarize_group(task_recs)
                by_task_rows.append({
                    "model": model,
                    "strategy": strategy,
                    "task": task,
                    "passed": t_sum["passed"],
                    "total": t_sum["total"],
                    "median_ms": t_sum["median_ms"],
                })

    return {
        "provider": provider_name,
        "processor_hint": processor_hint,
        "non_thinking": non_thinking,
        "case_count": len(cases),
        "tasks": active_tasks,
        "capabilities": detect_runtime_capabilities(probe_local_servers=False),
        "summary": summary_rows,
        "by_task": by_task_rows,
        "records": detailed_records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark EM-Agent models and prompts across local processors.")
    parser.add_argument("--provider", default="ollama", choices=[*RUNTIME_PRESETS.keys(), "genie"])
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--strategies", nargs="+", default=["legacy", "structured_guarded"])
    parser.add_argument("--tasks", nargs="+", default=None)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--non-thinking", action="store_true", default=False)
    parser.add_argument("--no-warmup", action="store_true", default=False)
    parser.add_argument("--output", default=None, help="Path to write JSON results.")
    parser.add_argument("--markdown", default=None, help="Path to write Markdown report.")
    args = parser.parse_args(argv)

    report = run_benchmark(
        provider_name=args.provider,
        models=args.models,
        strategies=args.strategies,
        tasks=args.tasks,
        base_url=args.base_url,
        timeout_sec=args.timeout,
        non_thinking=args.non_thinking,
        warmup=not args.no_warmup,
    )
    md = render_markdown_report(report)
    print(md)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.markdown:
        md_path = Path(args.markdown)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(md, encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
