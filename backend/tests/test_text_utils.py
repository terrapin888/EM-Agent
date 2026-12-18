"""Dedicated unit tests for backend/utils/text_utils.py."""

from utils.text_utils import TextUtils


def test_clean_email_body_handles_empty_and_non_string():
    assert TextUtils.clean_email_body(None) == ""
    assert TextUtils.clean_email_body("") == ""
    assert TextUtils.clean_email_body(12345) == ""


def test_clean_email_body_strips_reply_dividers_and_quotes():
    orig_msg = (
        "Confirmed for Thursday at 2 PM.\r\n\r\n"
        "-----Original Message-----\r\n"
        "From: bob@example.com\r\n"
        "Old thread content."
    )
    assert TextUtils.clean_email_body(orig_msg) == "Confirmed for Thursday at 2 PM."

    outlook_style = (
        "Please proceed with the order.\n\n"
        "From: alice@example.com\n"
        "Sent: Friday, December 18, 2026 9:00 AM\n"
        "Earlier message here."
    )
    assert TextUtils.clean_email_body(outlook_style) == "Please proceed with the order."

    on_wrote = (
        "Approved.\n"
        "> inline quote that should disappear\n"
        "On Fri, Dec 18, 2026 at 10:00 AM Bob wrote:\n"
        "> Older message."
    )
    assert TextUtils.clean_email_body(on_wrote) == "Approved."


def test_clean_email_body_strips_signatures_and_disclaimers():
    with_std_sig = "Please send the invoice.\n-- \nJane Doe\nFinance"
    assert TextUtils.clean_email_body(with_std_sig) == "Please send the invoice."

    with_mobile = "Looks good to me.\nSent from my Galaxy"
    assert TextUtils.clean_email_body(with_mobile) == "Looks good to me."

    with_disclaimer = (
        "Meeting moved to Room 302.\n"
        "CONFIDENTIALITY NOTICE: Do not distribute."
    )
    assert TextUtils.clean_email_body(with_disclaimer) == "Meeting moved to Room 302."


def test_clean_email_body_preserves_quote_only_fallback_and_truncates():
    quote_only = "> Only quoted content in this message."
    assert TextUtils.clean_email_body(quote_only) == quote_only

    long_text = "A" * 50 + "   "
    cleaned = TextUtils.clean_email_body(long_text, max_chars=20)
    assert cleaned == "A" * 20
    assert len(cleaned) == 20


def test_text_utils_other_helpers():
    assert TextUtils.clean_text("  Hello   world \n test  ", max_length=11) == "Hello world..."
    assert TextUtils.clean_text("") == ""
    assert TextUtils.extract_email_addresses("Contact alice@example.com or bob+1@corp.co.kr") == [
        "alice@example.com",
        "bob+1@corp.co.kr",
    ]
    assert TextUtils.is_korean_text("회의 일정 안내") is True
    assert TextUtils.is_korean_text("Meeting schedule") is False
    assert TextUtils.truncate_text("abcdef", 6) == "abcdef"
    assert TextUtils.truncate_text("abcdefghij", 7) == "abcd..."
    assert TextUtils.decode_email_header("Plain Subject") == "Plain Subject"
    assert TextUtils.decode_email_header("=?utf-8?b?7ZWc6riAIOygnOuqqQ==?=") == "한글 제목"
