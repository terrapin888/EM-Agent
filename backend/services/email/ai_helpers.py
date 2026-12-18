"""AI helpers for email summarization and search target extraction."""

from ai.llm import (
    _sanitize_for_prompt,
    genie_extract_search_target,
    genie_summarize_email,
)
from ai.llm_provider import LLMUnavailableError, get_llm_router
from ai.prompt_templates import (
    build_search_target_messages,
    build_summary_messages,
)
from utils.text_utils import TextUtils


def _parse_search_target(text):
    """Extract name/email after 'The user is referring to ' if present."""
    if not text:
        return ""
    cleaned = text.strip()
    prefix = "The user is referring to "
    if prefix in cleaned:
        cleaned = cleaned.split(prefix)[-1].strip()
    return cleaned.splitlines()[0].strip().rstrip(".").strip('"')


def extract_search_target_with_qwen(text, ai_models):
    """Extract search target via LLMRouter (Genie NPU / local runtimes), falling back to HF Qwen."""
    try:
        router = get_llm_router()
        resp = router.chat(
            build_search_target_messages(text),
            temperature=0.0,
            max_tokens=50,
        )
        parsed = _parse_search_target(resp.text)
        if parsed:
            print(f"[✅ {resp.provider}] search target extracted ({resp.model})")
            return parsed
    except LLMUnavailableError:
        pass
    except Exception as re_exc:
        print(f"[⚠️ LLMRouter extraction failed] {re_exc}")

    try:
        return genie_extract_search_target(text)
    except Exception as ge:
        print(f"[⚠️ Genie extraction failed] {ge}")

    try:
        prompt = (
            "<|im_start|>system\nYou are an email assistant. "
            "Your job is to extract the email address or name the user is referring to. "
            "You must always respond in the format: The user is referring to ... \n"
            "<|im_end|>\n"
            f"<|im_start|>user\n{text}<|im_end|>\n"
            "<|im_start|>assistant\n"
        )
        inputs = ai_models.qwen_tokenizer(prompt, return_tensors="pt").to(ai_models.qwen_model.device)
        import torch
        with torch.no_grad():
            outputs = ai_models.qwen_model.generate(
                **inputs,
                max_new_tokens=50,
                do_sample=False,
                eos_token_id=ai_models.qwen_tokenizer.eos_token_id,
            )
        decoded_output = ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
        if "assistant" in decoded_output:
            after_assistant = decoded_output.split("assistant")[-1].strip()
            prefix = "The user is referring to "
            if prefix in after_assistant:
                result = after_assistant.split(prefix)[-1].strip().rstrip(".").strip('"')
                return result
        return text
    except Exception as e:
        print(f"[⚠️ Qwen extraction error] {str(e)}")
        words = text.split()
        return " ".join(words[-2:]) if len(words) >= 2 else text


def _summarize_with_qwen(text, ai_models, subject=""):
    """Summarize email via LLMRouter (Genie NPU / local runtimes), then HF Qwen, then excerpt."""
    try:
        cleaned = TextUtils.clean_email_body(text or "", max_chars=1200)
        snippet = _sanitize_for_prompt(cleaned)
        if snippet:
            router = get_llm_router()
            resp = router.chat(
                build_summary_messages(snippet, subject=subject, max_words=22),
                temperature=0.2,
                max_tokens=100,
            )
            if resp.text:
                print(f"[✅ {resp.provider}] summary generated ({resp.model})")
                return resp.text
    except LLMUnavailableError:
        pass
    except Exception as re_exc:
        print(f"[⚠️ LLMRouter summary failed] {re_exc}")

    try:
        return genie_summarize_email(text, max_words=25, max_chars=800)
    except Exception as ge:
        print(f"[⚠️ Genie summary failed] {ge}")

    try:
        if ai_models and ai_models.load_qwen_model():
            safe_text = text[:800]
            prompt = f"""<|im_start|>system
You are an email summarization expert.
<|im_end|>
<|im_start|>user
Please briefly summarize the following email body:

{safe_text}

Summary guidelines:
1. Summarize only the key content in 2-3 sentences
2. Keep it concise, within 80 characters
3. Respond in English

Summary:
<|im_end|>
<|im_start|>assistant
"""
            inputs = ai_models.qwen_tokenizer(prompt, return_tensors="pt").to(ai_models.qwen_model.device)
            import torch
            with torch.no_grad():
                outputs = ai_models.qwen_model.generate(
                    **inputs,
                    max_new_tokens=100,
                    temperature=0.3,
                    do_sample=True,
                    top_p=0.9,
                    eos_token_id=ai_models.qwen_tokenizer.eos_token_id,
                    pad_token_id=ai_models.qwen_tokenizer.pad_token_id,
                )
            generated_text = ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            if "assistant" in generated_text:
                summary = generated_text.split("assistant")[-1].strip()
            else:
                summary = generated_text[len(prompt):].strip()
            return summary if summary else text[:150] + "..."
    except Exception as e:
        print(f"[⚠️ Qwen email summary failed] {str(e)}")

    sentences = text.split(".")
    important = [s.strip() for s in sentences[:2] if len(s.strip()) > 10]
    return ". ".join(important) + "." if important else (text[:150] + "..." if len(text) > 150 else text)
