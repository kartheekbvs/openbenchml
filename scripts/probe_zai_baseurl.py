"""
Probe candidate z-ai base URLs with the user-supplied API key.
Prints which URL returns HTTP 200 + valid chat completion JSON.

Usage:
    ZAI_API_KEY=<key> python /home/z/my-project/scripts/probe_zai_baseurl.py
"""
from __future__ import annotations
import os
import sys
import json

CANDIDATE_BASES = [
    "https://api.z.ai/v1",
    "https://internal-api.z.ai/v1",
    "https://api.z.ai/api/paas/v4",
]

SYS = "You are a concise assistant. Reply with the single word OK."
USR = "Reply with the single word OK."

def try_one(base_url: str, api_key: str) -> dict:
    import httpx
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "X-Z-AI-From": "Z",
    }
    body = {
        "messages": [
            {"role": "system", "content": SYS},
            {"role": "user",   "content": USR},
        ],
        "temperature": 0.0,
        "max_tokens": 16,
        "thinking": {"type": "disabled"},
    }
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(url, headers=headers, json=body)
        out = {"base": base_url, "status": r.status_code}
        if r.status_code >= 400:
            out["ok"] = False
            out["error"] = r.text[:300]
        else:
            try:
                data = r.json()
                msg = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
                out["ok"] = bool(msg)
                out["content"] = msg
            except Exception as e:
                out["ok"] = False
                out["error"] = f"JSON parse: {e}"
        return out
    except Exception as e:
        return {"base": base_url, "ok": False, "error": str(e)}

def main():
    api_key = os.getenv("ZAI_API_KEY", "").strip()
    if not api_key:
        print("ZAI_API_KEY env var is required", file=sys.stderr)
        sys.exit(2)

    results = [try_one(b, api_key) for b in CANDIDATE_BASES]
    print(json.dumps(results, indent=2))

    winner = next((r for r in results if r.get("ok")), None)
    if winner:
        print(f"\nWINNER: {winner['base']}")
    else:
        print("\nNo candidate worked.", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
