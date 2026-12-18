"""Tests for SQLite RuntimeConfig persistence, body cleaning, 0ms mail signals, and benchmark v2."""

from datetime import date

from benchmarks.prompts import evaluate_case
from services.llm_provider import clear_runtime_override, load_runtime_override_from_db
from utils.mail_signals import (
    compute_urgency,
    detect_amount_revision,
    detect_safety_signals,
    verify_grounded_snippet,
)
from utils.text_utils import TextUtils


def test_runtime_config_persists_in_sqlite_across_reload(app, client):
    try:
        resp = client.put(
            "/api/runtime-config",
            json={"provider": "foundry_local", "model": "qwen2.5-7b-instruct", "non_thinking": False},
        )
        assert resp.status_code == 200
        assert resp.get_json()["persisted"] is True

        clear_runtime_override()
        with app.app_context():
            loaded = load_runtime_override_from_db()
        assert loaded is not None
        assert loaded["provider"] == "foundry_local"
        assert loaded["model"] == "qwen2.5-7b-instruct"
        assert loaded["non_thinking"] is False
    finally:
        clear_runtime_override()


def test_clean_email_body_strips_quotes_signatures_and_disclaimers():
    raw = (
        "Please approve the $3,450 order by Friday.\n\n"
        "Best regards,\n"
        "Alex\n"
        "Sent from my iPhone\n\n"
        "On Tue, Dec 15, 2026 at 10:00 AM Alex wrote:\n"
        "> Old thread message\n"
        "> Another quoted line"
    )
    cleaned = TextUtils.clean_email_body(raw)
    assert "$3,450 order by Friday" in cleaned
    assert "Old thread message" not in cleaned
    assert "Sent from my iPhone" not in cleaned


def test_mail_signals_zero_ms_helpers():
    body = "Initial quote was €2,400. Revised quote is €2,100. See attached https://example.com/quote."
    rev = detect_amount_revision(body)
    assert rev == {"previous": "€2,400", "latest": "€2,100"}

    safety = detect_safety_signals("Updated Quote", body)
    assert safety["mentions_attachment"] is True
    assert safety["link_count"] == 1

    assert compute_urgency("URGENT: Action required today", body) == "urgent"
    assert compute_urgency("Weekly digest", "No action needed.", reference_date=date(2026, 1, 1)) == "info"
    assert verify_grounded_snippet(body, "Revised quote is €2,100") is True
    assert verify_grounded_snippet(body, "Revised quote is €9,999") is False


def test_benchmark_chatbot_intent_evaluator():
    case = {
        "id": "INT-TEST",
        "task": "chatbot_intent",
        "input": "Switch the app theme to dark mode",
        "expected_intent": "settings_control",
    }
    assert evaluate_case(case, "intent|settings_control", "structured_guarded")["passed"] is True
    assert evaluate_case(case, "intent|email_search", "structured_guarded")["passed"] is False


def test_sanitize_grounded_triage_keeps_grounded_and_filters_hallucinations():
    from services.prompt_templates import sanitize_grounded_triage

    body = "Please approve the revised quote of €2,100 by 2026-12-20."
    good = sanitize_grounded_triage(
        body,
        {
            "request_type": "approval",
            "action": "Approve revised quote",
            "deadline_raw": "2026-12-20",
            "amount_raw": "€2,100",
            "evidence": "approve the revised quote of €2,100 by 2026-12-20",
        },
    )
    assert good is not None
    assert good["amount_raw"] == "€2,100"
    assert good["deadline_raw"] == "2026-12-20"
    assert good["hallucinations_filtered"] == []

    # Ungrounded amount is stripped while grounded evidence survives.
    partial = sanitize_grounded_triage(
        body,
        {
            "request_type": "approval",
            "action": "Approve revised quote",
            "deadline_raw": "2026-12-20",
            "amount_raw": "€9,999",
            "evidence": "approve the revised quote of €2,100",
        },
    )
    assert partial is not None
    assert partial["amount_raw"] is None
    assert "amount_raw" in partial["hallucinations_filtered"]

    # Hallucinated evidence rejects the entire actionable item.
    rejected = sanitize_grounded_triage(
        body,
        {
            "request_type": "action",
            "action": "Wire money",
            "deadline_raw": None,
            "amount_raw": None,
            "evidence": "This sentence does not exist in the email.",
        },
    )
    assert rejected is None


def test_todo_service_uses_grounded_llm_triage_and_rejects_hallucinations(monkeypatch):
    from unittest.mock import MagicMock

    from services.llm_provider import LLMResponse
    from services.todo_service import TodoService

    body = "Please approve invoice #INV-42 for $1,250 by 2026-12-24."
    fake_router = MagicMock()
    fake_router.chat.return_value = LLMResponse(
        text=(
            '{"request_type":"approval","action":"Approve invoice #INV-42",'
            '"deadline_raw":"2026-12-24","amount_raw":"$1,250",'
            '"evidence":"approve invoice #INV-42 for $1,250 by 2026-12-24"}'
        ),
        provider="ollama",
        model="phi4-mini",
        latency_ms=110.0,
    )
    monkeypatch.setattr("services.todo_service.get_llm_router", lambda: fake_router)

    svc = TodoService(config={})
    result = svc.extract_todos_from_email(body, "Invoice Approval", "billing@example.com", "2026-12-18")
    assert result["success"] is True
    assert result["extraction_method"] == "grounded_llm_hybrid"
    grounded_items = [t for t in result["todos"] if t.get("grounded") is True]
    assert len(grounded_items) == 1
    assert grounded_items[0]["amount_raw"] == "$1,250"
    assert grounded_items[0]["date"] == "2026-12-24"

    # Now simulate hallucinated evidence: LLM item must be dropped safely.
    fake_router.chat.return_value = LLMResponse(
        text=(
            '{"request_type":"action","action":"Pay bogus fee",'
            '"deadline_raw":"2026-12-25","amount_raw":"$9,999",'
            '"evidence":"Totally fabricated line"}'
        ),
        provider="ollama",
        model="phi4-mini",
        latency_ms=90.0,
    )
    result2 = svc.extract_todos_from_email("No action needed newsletter.", "Weekly Digest", "news@example.com", "2026-12-18")
    assert result2["success"] is True
    assert [t for t in result2["todos"] if t.get("grounded") is True] == []


def test_live_services_use_guarded_prompt_templates(monkeypatch):
    from unittest.mock import MagicMock

    from routes.email_routes import _summarize_with_qwen
    from services.llm_provider import LLMResponse
    from services.reply_service import ReplyService

    captured = []

    def _fake_chat(messages, **_kwargs):
        captured.append(messages)
        return LLMResponse(text="Concise summary of €2,100 quote.", provider="ollama", model="phi4-mini", latency_ms=50.0)

    fake_router = MagicMock()
    fake_router.chat.side_effect = _fake_chat
    monkeypatch.setattr("routes.email_routes.get_llm_router", lambda: fake_router)

    summary = _summarize_with_qwen("Revised quote is €2,100.", ai_models=None, subject="Revised Quote")
    assert "€2,100" in summary
    assert "<untrusted_email_body>" in captured[0][1]["content"]
    assert "<untrusted_email_subject>Revised Quote</untrusted_email_subject>" in captured[0][1]["content"]

    reply_svc = ReplyService(ai_models=MagicMock())
    reply_msgs = reply_svc._build_reply_messages(
        sender="vendor@example.com",
        subject="Shipment #SH-992",
        body="Delivery delayed.\n\nSent from my iPhone",
        user_intent="Confirm #SH-992",
        tone_analysis="professional",
    )
    assert "<untrusted_email_body>" in reply_msgs[1]["content"]
    assert "Sent from my iPhone" not in reply_msgs[1]["content"]


def test_runtime_models_and_runtime_test_endpoints(client, monkeypatch):
    from services.llm_provider import VALID_PROVIDERS

    assert "llamacpp" in VALID_PROVIDERS
    assert "openvino" in VALID_PROVIDERS

    monkeypatch.setattr(
        "app.discover_provider_models",
        lambda provider="auto", base_url="": {
            "provider": provider,
            "base_url": base_url or "http://127.0.0.1:8080/v1",
            "available": True,
            "models": ["phi4-mini-q4.gguf"],
            "processor_hint": "llama.cpp",
        },
    )
    resp = client.get("/api/runtime-models?provider=llamacpp")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert body["models"] == ["phi4-mini-q4.gguf"]

    bad_resp = client.get("/api/runtime-models?provider=nonexistent")
    assert bad_resp.status_code == 400

    monkeypatch.setattr(
        "app.test_runtime_connection",
        lambda **_kwargs: {
            "success": True,
            "provider": "openvino",
            "model": "Qwen/Qwen2.5-7B-Instruct",
            "latency_ms": 215.4,
            "processor_hint": "Intel Core Ultra NPU",
            "reply": "OK",
        },
    )
    ok_test = client.post("/api/runtime-test", json={"provider": "openvino", "model": "Qwen/Qwen2.5-7B-Instruct"})
    assert ok_test.status_code == 200
    assert ok_test.get_json()["latency_ms"] == 215.4

    monkeypatch.setattr(
        "app.test_runtime_connection",
        lambda **_kwargs: {"success": False, "provider": "openvino", "model": "", "error": "Connection refused"},
    )
    fail_test = client.post("/api/runtime-test", json={"provider": "openvino"})
    assert fail_test.status_code == 503
    assert fail_test.get_json()["success"] is False
