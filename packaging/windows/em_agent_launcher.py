"""Single-process Windows desktop launcher for EM-Agent.

Serves the pre-built React production bundle (frontend_dist/) directly from Flask
on http://127.0.0.1:5001 so end users do NOT need Node.js or Vite installed.
Works both when run via Python and when frozen into EM-Agent.exe via PyInstaller.
"""

from __future__ import annotations

import os
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path


def _resolve_roots() -> tuple[Path, Path]:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
        return base / "backend", base / "frontend_dist"
    repo_root = Path(__file__).resolve().parents[2]
    return repo_root / "backend", repo_root / "frontend" / "mailpilot-ai-dev" / "dist"


def _check_ollama(base_url: str = "http://127.0.0.1:11434/api/tags") -> bool:
    try:
        with urllib.request.urlopen(base_url, timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def _open_browser_later(url: str, delay: float = 2.0) -> None:
    def _worker():
        time.sleep(delay)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def main() -> None:
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    backend_dir, frontend_dist = _resolve_roots()

    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    if frontend_dist.is_dir():
        os.environ["FRONTEND_DIST_DIR"] = str(frontend_dist)

    port = int(os.getenv("EM_AGENT_PORT", "5001"))
    url = f"http://127.0.0.1:{port}/"

    print("=" * 60)
    print("  EM-Agent Desktop (On-Premises AI Mail Copilot)")
    print("=" * 60)
    if _check_ollama():
        print("[OK] Local Ollama runtime detected at http://127.0.0.1:11434")
    else:
        print("[INFO] Ollama not detected on port 11434. Install Ollama or configure another local runtime in Settings.")

    import app as app_module
    from db.database import db
    from services.agent.agent_scheduler import AgentScheduler

    flask_app = app_module.create_app()
    with flask_app.app_context():
        db.create_all()

    if os.getenv("AGENT_DISABLE_SCHEDULER", "0") != "1":
        AgentScheduler(flask_app).start()

    if os.getenv("EM_AGENT_NO_BROWSER", "0") != "1":
        _open_browser_later(url)

    print(f"[READY] Serving EM-Agent UI + API at {url}")
    flask_app.run(debug=False, use_reloader=False, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
