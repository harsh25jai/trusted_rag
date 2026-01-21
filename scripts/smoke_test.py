# scripts/smoke_test.py

import os
import sys
import textwrap
import time
from typing import Any, Dict

import requests

# You can override this when running:
# BACKEND_URL=http://localhost:8000 python scripts/smoke_test.py
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")


def pretty_header(title: str) -> None:
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def post_json(path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Helper to POST JSON to the backend and print useful errors."""
    url = f"{BACKEND_URL}{path}"
    print(f"\n[HTTP] POST {url}")
    try:
        resp = requests.post(url, json=payload, timeout=300)  # 5 minute timeout
    except requests.exceptions.Timeout:
        print(f"[ERROR] Request to {url} timed out after 300 seconds")
        raise
    except Exception as e:
        print(f"[ERROR] Request to {url} failed before getting a response: {e!r}")
        raise

    print(f"[HTTP] Status: {resp.status_code}")
    if not resp.ok:
        print("[HTTP] Response body (truncated to 500 chars):")
        print(resp.text[:500])
        resp.raise_for_status()

    try:
        return resp.json()
    except Exception as e:
        print("[ERROR] Failed to parse JSON from response:")
        print(resp.text[:500])
        raise e


def main() -> int:
    print(f"🔍 Smoke test against backend: {BACKEND_URL}")

    # Optional: quick ping of backend health if you have /api/health
    try:
        pretty_header("Step 0: Checking backend health (optional)")
        health_url = f"{BACKEND_URL}/api/health"
        print(f"[HTTP] GET {health_url}")
        resp = requests.get(health_url, timeout=10)
        print(f"[HTTP] Status: {resp.status_code}")
        if resp.ok:
            print("[OK] Backend health:", resp.text.strip()[:200])
        else:
            print("[WARN] /api/health not OK (this may be fine if not implemented).")
    except Exception as e:
        print(f"[WARN] Health check failed (this may be fine if not implemented): {e!r}")

    # 1. Ingest a simple test document
    pretty_header("Step 1: Ingesting test document")

    ingest_payload = {
        "document_id": "smoke-doc-1",
        "text": (
            "Trusted RAG is a retrieval-augmented generation system that uses a "
            "three-step pipeline: Relevance Agent, Generator Agent, and Fact-Check Agent. "
            "The goal is to reduce hallucinations by grounding answers in documents."
        ),
        "source": "smoke-test",
        "metadata": {"type": "smoke"},
        "async_mode": False,
    }

    ingest_resp = post_json("/api/ingest", ingest_payload)
    print("\nIngest response JSON:")
    print(ingest_resp)

    # tiny delay to avoid any race (usually not needed, but harmless)
    time.sleep(1)

    # 2. Query the system
    pretty_header("Step 2: Querying Trusted RAG")

    query_payload = {
        "query": "What is the Trusted RAG pipeline?",
        "debug": True,
    }

    query_resp = post_json("/api/query", query_payload)

    answer = query_resp.get("answer", "")
    factual_score = query_resp.get("factual_score", None)
    retries = query_resp.get("retries", None)
    sources = query_resp.get("sources", [])

    print("\n--- Answer ---")
    print(textwrap.fill(answer, width=80))

    print("\n--- Factual score ---")
    print(f"factual_score = {factual_score}")
    print(f"retries       = {retries}")

    print("\n--- Sources ---")
    if not sources:
        print("(no sources returned)")
    else:
        for s in sources:
            sid = s.get("id", "?")
            doc_id = s.get("document_id", "?")
            src = s.get("source", "?")
            snippet = s.get("snippet", "")[:120].replace("\n", " ")
            print(f"- [{sid}] doc={doc_id} source={src} snippet={snippet!r}")

    # 3. Basic sanity checks for exit code
    pretty_header("Step 3: Basic sanity checks")

    ok = True

    if not answer.strip():
        print("[FAIL] Empty answer")
        ok = False
    if factual_score is None:
        print("[FAIL] factual_score missing in response")
        ok = False
    elif factual_score <= 0.0:
        print(f"[WARN] factual_score is {factual_score} (<= 0.0)")

    if ok:
        print("\n✅ Smoke test PASSED")
        return 0
    else:
        print("\n❌ Smoke test FAILED")
        return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print("\n[EXCEPTION] Smoke test crashed:")
        print(repr(e))
        sys.exit(1)
