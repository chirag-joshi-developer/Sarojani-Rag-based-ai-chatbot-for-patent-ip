"""Verify LangSmith API key and send a test trace (no GitHub required)."""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import get_settings
from observability.langsmith_setup import configure_langsmith_tracing


def main() -> int:
    parser = argparse.ArgumentParser(description="LangSmith connectivity smoke test")
    parser.add_argument(
        "--endpoint",
        default="",
        help="Override LANGSMITH_ENDPOINT (e.g. EU workspace URL from LangSmith settings)",
    )
    args = parser.parse_args()

    settings = get_settings()
    if args.endpoint:
        os.environ["LANGSMITH_ENDPOINT"] = args.endpoint

    if not settings.langchain_tracing_v2:
        print("Set LANGCHAIN_TRACING_V2=true in .env")
        return 1
    if not settings.langchain_api_key:
        print("Set LANGCHAIN_API_KEY (or LANGSMITH_API_KEY) in .env")
        return 1

    if not configure_langsmith_tracing():
        print("Tracing configuration failed.")
        return 1

    try:
        from langsmith import Client
        from langsmith.run_helpers import traceable
    except ImportError:
        print("Install langsmith: pip install langsmith")
        return 1

    client = Client()
    try:
        client.list_projects(limit=1)
        print("API key OK — connected to LangSmith.")
    except Exception as exc:
        print(f"API key or endpoint failed: {exc}")
        print(
            "If your account is EU-hosted, copy the API URL from "
            "LangSmith → Settings → API Keys and run:\n"
            "  python scripts/check_langsmith.py --endpoint <that-url>"
        )
        return 1

    @traceable(name="sarojani_smoke_test", run_type="chain")
    def _smoke() -> str:
        return "sarojani langsmith smoke ok"

    _smoke()
    project = settings.langchain_project
    endpoint = os.environ.get("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")
    print(f"Sent test trace to project: {project}")
    print(f"Open: https://smith.langchain.com/o/default/projects/p/{project}")
    print(f"(API endpoint in use: {endpoint})")
    print("GitHub is NOT required — traces come from your local app via API key only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
