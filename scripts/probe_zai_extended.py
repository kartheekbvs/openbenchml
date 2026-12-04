"""
Extended probe — try more URL/field combos against api.z.ai.
"""
from __future__ import annotations
import os, sys, json
import httpx

API_KEY = os.getenv("ZAI_API_KEY", "").strip()
if not API_KEY:
    print("ZAI_API_KEY required", file=sys.stderr); sys.exit(2)

CANDIDATES = [
    # (base_url, model_value_or_None, use_thinking_field, extra_headers)
    ("https://api.z.ai/api/paas/v4", None, True, {}),
    ("https://api.z.ai/api/paas/v4", "glm-4.6", True, {}),
    ("https://api.z.ai/api/paas/v4", "glm-4-flash", True, {}),
    ("https://api.z.ai/api/paas/v4", "glm-4-flash", False, {}),
    ("https://api.z.ai/api/paas/v4", "glm-4.6", False, {}),
    ("https://api.z.ai/api/paas/v4/chat/completions", "glm-4-flash", False, {}),
]

SYS = "Reply with the single word OK."
USR = "Reply with the single word OK."

for base, model, thinking, extra in CANDIDATES:
    url = base if base.endswith("/chat/completions") else f"{base.rstrip('/')}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}",
    }
    headers.update(extra)
    body = {
        "messages": [
            {"role": "system", "content": SYS},
            {"role": "user",   "content": USR},
        ],
        "temperature": 0.0,
        "max_tokens": 32,
    }
    if model:
        body["model"] = model
    if thinking:
        body["thinking"] = {"type": "disabled"}
    try:
        with httpx.Client(timeout=20.0) as c:
            r = c.post(url, headers=headers, json=body)
        print(f"\n>>> {url}  model={model}  thinking={thinking}")
        print(f"    status={r.status_code}")
        print(f"    body={r.text[:400]}")
    except Exception as e:
        print(f"\n>>> {url}  ERROR: {e}")
