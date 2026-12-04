"""Try a bunch of GLM model names to find one with available balance."""
from __future__ import annotations
import os, sys, json
import httpx

API_KEY = os.getenv("ZAI_API_KEY", "").strip()
BASE = "https://api.z.ai/api/paas/v4/chat/completions"

MODELS = [
    "glm-4.6",
    "glm-4.5",
    "glm-4.5-air",
    "glm-4.5-flash",
    "glm-4.5-x",
    "glm-4-air",
    "glm-4-airx",
    "glm-4-flash",
    "glm-4-flashx",
    "glm-4-long",
    "glm-4-plus",
    "glm-4v",
    "glm-4v-flash",
    "glm-zero-preview",
    "glm-4-0520",
    "glm-4-0915",
    "glm-3-turbo",
]

SYS = "Reply with the single word OK."
USR = "Reply with the single word OK."

for m in MODELS:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}",
    }
    body = {
        "model": m,
        "messages": [
            {"role": "system", "content": SYS},
            {"role": "user",   "content": USR},
        ],
        "temperature": 0.0,
        "max_tokens": 16,
    }
    try:
        with httpx.Client(timeout=15.0) as c:
            r = c.post(BASE, headers=headers, json=body)
        # extract just the relevant bits
        try:
            data = r.json()
            if "choices" in data:
                msg = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
                print(f"  OK   {m:25s} -> {msg!r}")
            else:
                err = data.get("error", {})
                code = err.get("code", "?")
                em = err.get("message", "?")[:80]
                print(f"  ERR  {m:25s} status={r.status_code} code={code}  {em}")
        except Exception:
            print(f"  ???  {m:25s} status={r.status_code}  body={r.text[:200]}")
    except Exception as e:
        print(f"  EXC  {m:25s} {e}")
