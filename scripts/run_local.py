"""Local dev only: start uvicorn with the Gemini key from the vault.

Mirrors the beginner-research-agent run.py pattern: asks authd for the
registered custom.gemini credential, holds the surrogate in memory
only, sets LLM_API_KEY, then starts uvicorn. The key is never printed,
stored, or passed as a command argument. Never used on Render — there
the key is set in the dashboard as an env var.

Usage: python scripts/run_local.py [host] [port]
"""

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")

from dynamic_credentials import dynamic_credential_entry  # noqa: E402

entry = dynamic_credential_entry("custom.gemini")
os.environ["LLM_API_KEY"] = entry["surrogate"]

import uvicorn  # noqa: E402

host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 8000

print(f"Starting Job Application Helper on http://{host}:{port} (live LLM mode)")
uvicorn.run("app.main:app", host=host, port=port, reload=False)
