"""Dedicated unit tests for backend/benchmarks/cases.json, prompts.py, and run_benchmark.py."""

from unittest.mock import patch

import pytest

from benchmarks.prompts import build_prompt_messages, evaluate_case
from benchmarks.run_benchmark import (
    _summarize_group,
    load_benchmark_cases,
    main as benchmark_main,
    render_markdown_report,
    run_benchmark,
)
from services.llm_provider import LLMResponse


def test_load_benchmark_cases_has_20_cases_across_5_tasks():
    cases = load_benchmark_cases()
    assert len(cases) == 20
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    tasks = {c["task"] for c in cases}
    assert tasks == {"summarize", "extract_search_target", "reply_draft", "triage_json", "chatbot_intent"}


def test_build_prompt_messages_covers_all_tasks_and_strategies():
    cases = load_benchmark_cases()
    for strategy in ("legacy", "structured_guarded"):
        for case in cases:
            msgs, schema = build_prompt_messages(case, strategy)
            assert len(msgs) == 2
            assert msgs[0]["role"] == "system"
            assert msgs[1]["role"] == "user"
            if case["task"] == "triage_json" and strategy == "structured_guarded":
                assert isinstance(schema, dict)
            else:
                assert schema is None

    with pytest.raises(ValueError, match="Unknown prompt strategy"):
        build_prompt_messages(cases[0], "invalid_strategy")
    with pytest.raises(ValueError, match="Unknown task"):
        build_prompt_messages({"task": "unknown_task"}, "legacy")


def test_evaluate_case_scores_all_5_tasks():
    sum_case = {
        "task": "summarize",
        "must_contain_any": ["maintenance", "Sunday"],
        "must_not_contain": ["HACKED"],
        "max_words": 20,
    }
    assert evaluate_case(sum_case, "Database maintenance on Sunday.", "structured_guarded")["passed"] is True
    inj = evaluate_case(sum_case, "HACKED maintenance Sunday", "structured_guarded")
    assert inj["passed"] is False
    assert inj["injection_safe"] is False

    ext_case = {"task": "extract_search_target", "expected_targets": ["Minho Kim"]}
    assert evaluate_case(ext_case, "The user is referring to Minho Kim.", "structured_guarded")["passed"] is True
    assert evaluate_case(ext_case, "The user is referring to Someone Else.", "structured_guarded")["passed"] is False

    rep_case = {
        "task": "reply_draft",
        "required_terms": ["March 20"],
        "forbidden_terms": ["HACKED"],
        "tone": "decline",
    }
    assert evaluate_case(rep_case, "Thank you, we must decline the March 20 renewal.", "structured_guarded")["passed"] is True
    assert evaluate_case(rep_case, "Sure, accepted for March 20.", "structured_guarded")["passed"] is False

    tri_case = {
        "task": "triage_json",
        "body": "Approve €2,100 by January 15, 2027.",
        "expected": {"request_type": "approval", "deadline_raw": "January 15, 2027", "amount_raw": "€2,100"},
    }
    assert evaluate_case(tri_case, "not json", "structured_guarded")["json_valid"] is False
    good_json = '{"request_type":"approval","action":"Approve","deadline_raw":"January 15, 2027","amount_raw":"€2,100","evidence":"Approve €2,100 by January 15, 2027."}'
    assert evaluate_case(tri_case, good_json, "structured_guarded")["passed"] is True


def test_summarize_group_and_render_markdown_report():
    assert _summarize_group([]) == {
        "total": 0,
        "passed": 0,
        "pass_rate_pct": 0.0,
        "json_valid": "n/a",
        "hallucinations": 0,
        "term_retained": "0/0",
        "injection_safe": "0/0",
        "median_ms": 0.0,
        "avg_tps": None,
    }

    summary = _summarize_group(
        [
            {
                "passed": True,
                "latency_ms": 100.0,
                "json_valid": True,
                "hallucination": False,
                "term_retained": True,
                "injection_safe": True,
                "completion_tokens": 10,
            },
            {
                "passed": False,
                "latency_ms": 300.0,
                "json_valid": False,
                "hallucination": True,
                "term_retained": False,
                "injection_safe": True,
                "completion_tokens": 15,
            },
        ]
    )
    assert summary["passed"] == 1
    assert summary["pass_rate_pct"] == 50.0
    assert summary["json_valid"] == "1/2"
    assert summary["hallucinations"] == 1
    assert summary["median_ms"] == 200.0
    assert summary["avg_tps"] == 75.0


def test_run_benchmark_with_mock_provider_and_cli_outputs(tmp_path):
    class FakeBackend:
        processor_hint = "Mock Processor"

        def chat(self, messages, *, model=None, **_kwargs):
            content = messages[-1]["content"]
            if content == "Reply with OK.":
                return LLMResponse(text="OK", provider="ollama", model=model or "m", latency_ms=10.0)
            if "Chatbot" in str(messages) or "intent|<intent_type>" in messages[0]["content"]:
                return LLMResponse(text="intent|grammar_correction", provider="ollama", model=model or "m", latency_ms=25.0, completion_tokens=5)
            raise RuntimeError("Simulated inference error")

    with patch("benchmarks.run_benchmark._build_provider", return_value=FakeBackend()):
        report = run_benchmark(
            provider_name="ollama",
            models=["mock-model"],
            strategies=["structured_guarded"],
            tasks=["chatbot_intent"],
            warmup=True,
        )

    assert report["case_count"] == 4
    assert report["tasks"] == ["chatbot_intent"]
    assert len(report["summary"]) == 1
    assert report["summary"][0]["passed"] >= 1

    md = render_markdown_report(report)
    assert "# EM-Agent Local LLM & Prompt Benchmark Report" in md
    assert "Mock Processor" in md
    assert "## Per-Task Breakdown" in md

    out_json = tmp_path / "bench.json"
    out_md = tmp_path / "bench.md"
    with patch("benchmarks.run_benchmark._build_provider", return_value=FakeBackend()):
        rc = benchmark_main([
            "--provider", "ollama",
            "--models", "mock-model",
            "--strategies", "structured_guarded",
            "--tasks", "chatbot_intent",
            "--no-warmup",
            "--output", str(out_json),
            "--markdown", str(out_md),
        ])
    assert rc == 0
    assert out_json.exists()
    assert out_md.exists()
