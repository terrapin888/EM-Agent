# -*- coding: utf-8 -*-
"""
Qwen2.5-7B (Genie · QAIRT SDK) runner utilities (Snapdragon X Elite · NPU)
- Summarize email body (<= N words)
- Extract search target (name/email) from natural-language commands

Prerequisites:
- QAIRT SDK + Genie bundle for Qwen2.5-7B
- genie_config.json (Windows: use-mmap:false recommended; tokenizer.json/ctx-bins paths must match)
- Place genie-t2t-run.exe and required runtime DLLs in the bundle folder

Environment variables (optional):
- GENIE_BUNDLE_DIR, GENIE_CONFIG_NAME, GENIE_EXE_NAME, GENIE_TIMEOUT_SEC
"""
from __future__ import annotations
import os
import re
import subprocess
import textwrap
from typing import Optional

# ==========================
# Config: paths and default parameters
# ==========================
GENIE_BUNDLE_DIR  = os.getenv("GENIE_BUNDLE_DIR",  r"C:\Genie\Qwen2_5_7B\genie_bundle")
GENIE_CONFIG_NAME = os.getenv("GENIE_CONFIG_NAME", "genie_config.json")
GENIE_EXE_NAME    = os.getenv("GENIE_EXE_NAME",    "genie-t2t-run.exe")
GENIE_TIMEOUT_SEC = int(os.getenv("GENIE_TIMEOUT_SEC", "180"))

# ======================
# Genie (Qwen) functions
# ======================

def run_qwen_with_genie(
    prompt: str,
    bundle_dir: str = GENIE_BUNDLE_DIR,
    config_name: str = GENIE_CONFIG_NAME,
    exe_name: str = GENIE_EXE_NAME,
    timeout_sec: int = GENIE_TIMEOUT_SEC
) -> str:
    """Run a Qwen prompt via the Genie runner and extract only the result text"""
    exe_path = os.path.join(bundle_dir, exe_name)
    cfg_path = os.path.join(bundle_dir, config_name)

    if not os.path.exists(exe_path):
        raise FileNotFoundError(f"Genie executable not found: {exe_path}")
    if not os.path.exists(cfg_path):
        raise FileNotFoundError(f"Genie config not found: {cfg_path}")

    prompt_path = os.path.join(bundle_dir, "__prompt_utf8.txt")
    with open(prompt_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(prompt)

    args = [exe_path, "-c", cfg_path, "--prompt_file", prompt_path]
    proc = subprocess.run(
        args,
        cwd=bundle_dir,
        capture_output=True,
        text=False,
        timeout=timeout_sec,
        shell=False,
    )

    stdout = (proc.stdout or b"").decode("utf-8", errors="ignore")
    stderr = (proc.stderr or b"").decode("utf-8", errors="ignore")

    # Skip deleting the temp prompt file since Windows may block immediate deletion (overwrite instead)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Genie failed (code {proc.returncode})\nSTDERR:\n{stderr}\nSTDOUT:\n{stdout}"
        )

    m = re.search(r"\[BEGIN\][^:]*:\s*(.*?)\s*\[END\]", stdout, flags=re.DOTALL)
    if m:
        return m.group(1).strip()

    tail = "\n".join([ln for ln in stdout.splitlines() if ln and not ln.startswith("[")])
    return tail.strip() or stdout.strip()

# =========================
# Prompt builders (original style)
# =========================

def qwen_prompt_summary(email_text: str) -> str:
    system_msg = (
        "You are a helpful assistant. "
        "Write a concise, neutral summary in one or two short sentences."
    )
    user_msg = textwrap.dedent(f"""
    Summarize the following email content in <= 25 words.

    {email_text.strip()}
    """).strip()

    prompt = f"""<|im_start|>system
{system_msg}<|im_end|>
<|im_start|>user
{user_msg}<|im_end|>
<|im_start|>assistant
"""
    return prompt


def qwen_prompt_extract_target(user_command: str) -> str:
    system_msg = (
        "You are an email assistant. "
        "Extract the single best name or email address the user is referring to. "
        "Respond in exactly one line in the format: The user is referring to <VALUE>"
    )
    prompt = f"""<|im_start|>system
{system_msg}<|im_end|>
<|im_start|>user
{user_command.strip()}<|im_end|>
<|im_start|>assistant
"""
    return prompt

# =========================
# Parser & preprocessing utilities (original style)
# =========================

def _sanitize_for_prompt(s: str) -> str:
    """Sanitize email body safely before feeding it into a prompt"""
    if not s:
        return ""

    # 1. Unicode normalization (smart quotes -> standard)
    s = unicodedata.normalize("NFKC", s)

    # 2. Replace special quotes/dashes/ellipses with ASCII
    replacements = {
        "’": "'", "‘": "'", "“": '"', "”": '"',
        "–": "-", "—": "-", "…": "...",
        " ": " ",   # NBSP -> space
    }
    for bad, good in replacements.items():
        s = s.replace(bad, good)

    # 3. Remove control chars / zero-width / BiDi markers
    s = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f]", "", s)

    # 4. Remove bytes not encodable in UTF-8
    s = s.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")

    # 5. Remove non-printable characters (only newline/tab allowed)
    s = "".join(ch for ch in s if ch.isprintable() or ch in "\n\t")

    # 6. Normalize whitespace
    s = re.sub(r"[ \t]+", " ", s)          # consecutive tabs/spaces -> single space
    s = re.sub(r"\s*\n\s*", "\n", s)       # remove whitespace around newlines
    s = s.strip()

    return s

def _ensure_utf8(s: str) -> str:
    return s.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")

def _sanitize_for_prompt(s: str) -> str:
    if not s:
        return ""
    s = _ensure_utf8(s)
    s = "".join(ch for ch in s if ch.isprintable() or ch in "\n\t")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\s*\n\s*", "\n", s).strip()
    return s

# ======================
# Public API (Flask wrappers)
# ======================

def genie_summarize_email(email_text: str, max_words: int = 25, max_chars: int = 1500) -> str:
    """Summarize email body into one line with Qwen (Genie)"""
    snippet = _sanitize_for_prompt(email_text[:max_chars])
    prompt = qwen_prompt_summary(snippet)
    prompt = _ensure_utf8(prompt)
    out = run_qwen_with_genie(prompt).strip()
    # Word count cutoff (in case the model answers too long)
    words = out.split()
    if len(words) > max_words:
        out = " ".join(words[:max_words]).rstrip(",.;") + "..."
    return out

def genie_extract_search_target(user_command: str) -> str:
    """Extract a 'single' target (name/email) from a natural-language command"""
    prompt = qwen_prompt_extract_target(user_command)
    prompt = _ensure_utf8(prompt)
    out = run_qwen_with_genie(prompt)
    return parse_extracted_target(out)

def genie_summarize_document(file_text: str, file_name: str, file_type: str, max_words: int = 25, max_chars: int = 1500) -> str:
    """Summarize email body into one line with Qwen (Genie)"""
    snippet = _sanitize_for_prompt(file_text[:max_chars])
    prompt = qwen_prompt_summary_file(snippet, file_name, file_type)
    prompt = _ensure_utf8(prompt)
    out = run_qwen_with_genie(prompt).strip()
    # Word count cutoff (in case the model answers too long)
    words = out.split()
    if len(words) > max_words:
        out = " ".join(words[:max_words]).rstrip(",.;") + "..."
    return out

def qwen_prompt_summary_file(file_text: str, file_name: str, file_type: str) -> str:
    system_msg = (
        "You are a helpful assistant. "
        "Write a concise, neutral summary in one or two short sentences."
    )
    user_msg = textwrap.dedent(f"""
    Below is the content of the ‘{file_name.strip()}’ file.
    Summarize the following file content in <= 25 words.
    
    file type: {file_type.strip()}
    file content:
    {file_text.strip()}
    """).strip()

    prompt = f"""<|im_start|>system
{system_msg}<|im_end|>
<|im_start|>user
{user_msg}<|im_end|>
<|im_start|>assistant
"""
    return prompt

def genie_analyze_intent(user_input: str) -> str:
    """Extract a 'single' target (name/email) from a natural-language command"""
    print("hi11111")
    prompt = qwen_prompt_command(user_input)
    print("hi22222")
    prompt = _ensure_utf8(prompt)
    print(f"[Prompt] {prompt}")
    out = run_qwen_with_genie(prompt)
    print("hi44444")
    return parse_extracted_target_intent(out)

def parse_extracted_target_intent(text: str) -> str:
    m = re.search(r"Result:\s+(.+)$", text.strip())
    if m:
        return m.group(1).strip().rstrip(".")
    for line in text.splitlines():
        if "Result:" in line:
            return line.split("Result:", 1)[-1].strip().rstrip(".")
    return text.strip()

def qwen_prompt_command(user_input: str) -> str:
    
    system_msg = (
        "Classify the intent of the command"
        "Format : intent|intent_type"
        "Intent types:"
"- grammar_correction: grammar/spelling correction request"
"- email_search: search mail by keyword"
"- person_search: search mail from a specific person"
"- email_statistics: mail count/statistics lookup"
"- settings_control: change app settings"
"- generate_ai_reply: generate AI reply"
        
"Examples:"
"Hello, please correct this → intent|grammar_correction"
"Find mails about the meeting → intent|email_search"
"Find notion team emails → intent|email_search"
"Show mail from Mr. John Kim → intent|person_search"
"How many mails today? → intent|email_statistics"
"Change font size to 18 → intent|settings_control"
"Generate a reply → intent|generate_ai_reply"
    )
    prompt = f"""<|im_start|>system
    {system_msg}<|im_end|>
    <|im_start|>user
    {user_input.strip()}<|im_end|>
    <|im_start|>assistant
    """

    return prompt

def genie_reply(prompt) -> str:
    """Extract a 'single' target (name/email) from a natural-language command"""
    prompt_renew = _ensure_utf8(prompt)
    out = run_qwen_with_genie(prompt_renew)
    return out