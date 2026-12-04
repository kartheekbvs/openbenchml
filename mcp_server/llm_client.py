"""
Pure-Python LLM Client for the z-ai API.

NO Node.js. NO subprocess. NO z-ai CLI. NO llm_bridge.js.

This module talks DIRECTLY to the z-ai HTTP API (the same endpoint
the `z-ai-web-dev-sdk` Node.js package wraps under the hood) using
`httpx`, which is already in requirements.txt.

How it works
------------
1.  Read the SAME `.z-ai-config` files the Node SDK reads, in the same
    priority order:
        a. <cwd>/.z-ai-config
        b. ~/.z-ai-config
        c. /etc/.z-ai-config
    Each file is JSON with: { baseUrl, apiKey, chatId, userId, token }

2.  POST to  {baseUrl}/chat/completions
    Headers:
        Content-Type: application/json
        Authorization: Bearer <apiKey>
        X-Z-AI-From: Z
        X-Chat-Id: <chatId>     (if present)
        X-User-Id: <userId>     (if present)
        X-Token:    <token>     (if present)
    Body:
        {
            "messages": [
                {"role": "system", "content": <system>},
                {"role": "user",   "content": <user>}
            ],
            "temperature": 0.3,
            "max_tokens":  2000,
            "thinking":    {"type": "disabled"}
        }

3.  Return the assistant text  (response["choices"][0]["message"]["content"]).

If anything fails (no config, network down, bad status, malformed JSON),
every public function returns None / empty result and the caller falls
back to the MCP template engine in mcp_server/agent.py.

Environment override
--------------------
Operators may also set the config via env vars (higher priority than files):
    ZAI_BASE_URL
    ZAI_API_KEY
    ZAI_CHAT_ID   (optional)
    ZAI_USER_ID   (optional)
    ZAI_TOKEN     (optional)
This is the recommended path on Render / Fly / Docker.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Optional, Dict, Any

try:
    import httpx  # already in requirements.txt
except ImportError:  # pragma: no cover
    httpx = None  # we'll fall back to urllib below


# ═══════════════════════════════════════════════════════════════════════════
#  Config loading
# ═══════════════════════════════════════════════════════════════════════════

_CONFIG_CACHE: Optional[Dict[str, Any]] = None
_CONFIG_CACHE_AT: str = ""  # tracks the file path the cache was loaded from


def _candidate_config_paths() -> list:
    """Same priority order as the Node SDK: cwd → home → /etc."""
    paths = []
    try:
        paths.append(os.path.join(os.getcwd(), ".z-ai-config"))
    except Exception:
        pass
    try:
        paths.append(os.path.join(os.path.expanduser("~"), ".z-ai-config"))
    except Exception:
        pass
    paths.append("/etc/.z-ai-config")
    return paths


def _load_zai_config() -> Optional[Dict[str, Any]]:
    """Load z-ai config from env vars first, then from the JSON config files.

    Returns a dict with keys: baseUrl, apiKey, chatId, userId, token, model
    (chatId/userId/token may be missing). Returns None if nothing usable.
    """
    global _CONFIG_CACHE, _CONFIG_CACHE_AT

    # 1) Environment variables take priority (operator override on Render/Fly)
    env_base = os.getenv("ZAI_BASE_URL", "").strip()
    env_key  = os.getenv("ZAI_API_KEY",  "").strip()
    if env_base and env_key:
        return {
            "baseUrl": env_base,
            "apiKey":  env_key,
            "chatId":  os.getenv("ZAI_CHAT_ID", "") or None,
            "userId":  os.getenv("ZAI_USER_ID", "") or None,
            "token":   os.getenv("ZAI_TOKEN",   "") or None,
            "model":   os.getenv("ZAI_MODEL",   "glm-4.5-flash") or "glm-4.5-flash",
        }

    # 2) Look for the JSON config files in priority order (local dev)
    for cfg_path in _candidate_config_paths():
        try:
            if not os.path.isfile(cfg_path):
                continue
            with open(cfg_path, "r", encoding="utf-8") as fh:
                cfg = json.load(fh)
            if not (cfg.get("baseUrl") and cfg.get("apiKey")):
                continue
            # JSON configs from the local SDK don't carry a model name —
            # default to glm-4.5-flash (the free-tier model on api.z.ai).
            cfg.setdefault("model", "glm-4.5-flash")
            # Cache it (so we don't re-read on every call)
            _CONFIG_CACHE = cfg
            _CONFIG_CACHE_AT = cfg_path
            return cfg
        except Exception as e:
            print(f"[llm-client] Bad config at {cfg_path}: {e}", file=sys.stderr)
            continue

    return None


# ═══════════════════════════════════════════════════════════════════════════
#  HTTP call
# ═══════════════════════════════════════════════════════════════════════════

def _build_headers(cfg: Dict[str, Any]) -> Dict[str, str]:
    """Replicate the headers the Node SDK sends."""
    h = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg['apiKey']}",
        "X-Z-AI-From": "Z",
    }
    if cfg.get("chatId"):
        h["X-Chat-Id"] = str(cfg["chatId"])
    if cfg.get("userId"):
        h["X-User-Id"] = str(cfg["userId"])
    if cfg.get("token"):
        h["X-Token"] = str(cfg["token"])
    return h


def _build_body(system: str, user: str,
                temperature: float = 0.3,
                max_tokens: int = 2000,
                model: str = "glm-4.5-flash") -> Dict[str, Any]:
    """Replicate the request body the Node SDK sends, plus the model field
    required by the public api.z.ai endpoint.

    Notes:
      - `model` defaults to glm-4.5-flash (free-tier model on api.z.ai).
        Override via the ZAI_MODEL env var or the `model` config key.
      - `thinking: {type: 'disabled'}` is what the Node SDK sends by default.
        If you want the model's reasoning_content, set
        ZAI_THINKING=enabled in the env.
    """
    thinking_mode = os.getenv("ZAI_THINKING", "disabled").lower()
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": system or "You are a helpful assistant."},
            {"role": "user",   "content": user or ""},
        ],
        "temperature": temperature,
        "max_tokens":  max_tokens,
        "thinking":    {"type": thinking_mode},
    }


def _extract_text(resp_json: Any) -> str:
    """Pull the assistant text out of the z-ai OpenAI-compatible response."""
    try:
        choices = resp_json.get("choices") or []
        if not choices:
            return ""
        msg = choices[0].get("message") or {}
        return msg.get("content") or ""
    except Exception:
        return ""


def _http_post_json(url: str, headers: Dict[str, str], body: Dict[str, Any],
                    timeout: float = 25.0) -> Optional[Dict[str, Any]]:
    """POST JSON and parse JSON response. Returns None on any failure."""
    # Preferred path: httpx (already in requirements.txt)
    if httpx is not None:
        try:
            with httpx.Client(timeout=timeout) as client:
                r = client.post(url, headers=headers, json=body)
                if r.status_code >= 400:
                    print(f"[llm-client] HTTP {r.status_code}: {r.text[:300]}",
                          file=sys.stderr)
                    return None
                return r.json()
        except Exception as e:
            print(f"[llm-client] httpx error: {e}", file=sys.stderr)
            return None

    # Fallback path: stdlib urllib (no extra deps)
    try:
        import urllib.request
        import urllib.error
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            err_body = ""
        print(f"[llm-client] urllib HTTP {e.code}: {err_body}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"[llm-client] urllib error: {e}", file=sys.stderr)
        return None


# ═══════════════════════════════════════════════════════════════════════════
#  Public API
# ═══════════════════════════════════════════════════════════════════════════

def is_available() -> bool:
    """Return True if a usable z-ai config exists (env or file)."""
    return _load_zai_config() is not None


def call_llm(system_prompt: str,
             user_prompt: str,
             temperature: float = 0.3,
             max_tokens: int = 2000,
             timeout: float = 25.0) -> Optional[str]:
    """Call the z-ai chat completions API and return the assistant text.

    Returns None if:
      - No config is available
      - The HTTP call fails
      - The response is malformed
    The caller is expected to fall back to the MCP template engine.
    """
    cfg = _load_zai_config()
    if cfg is None:
        print("[llm-client] No z-ai config found "
              "(set ZAI_BASE_URL+ZAI_API_KEY env vars, "
              "or create .z-ai-config).", file=sys.stderr)
        return None

    url = f"{cfg['baseUrl'].rstrip('/')}/chat/completions"
    headers = _build_headers(cfg)
    body = _build_body(system_prompt, user_prompt, temperature, max_tokens,
                       model=cfg.get("model") or "glm-4.5-flash")

    resp = _http_post_json(url, headers, body, timeout=timeout)
    if resp is None:
        return None

    return _extract_text(resp) or None


def call_llm_json(system_prompt: str,
                  user_prompt: str,
                  temperature: float = 0.3,
                  max_tokens: int = 2000,
                  timeout: float = 25.0) -> Optional[dict]:
    """Call the LLM and parse the response as JSON.

    Tries (in order):
      1. Direct json.loads on the whole response
      2. Extract the first {...} substring and parse that
    Returns None if neither works.
    """
    text = call_llm(system_prompt, user_prompt, temperature, max_tokens, timeout)
    if not text:
        return None

    # 1) Direct parse
    try:
        return json.loads(text)
    except Exception:
        pass

    # 2) Extract first {...}
    s = text.find("{")
    e = text.rfind("}")
    if s != -1 and e > s:
        try:
            return json.loads(text[s:e + 1])
        except Exception:
            pass

    return None


# ═══════════════════════════════════════════════════════════════════════════
#  Legacy compat — the old Node-bridge-backed API
# ═══════════════════════════════════════════════════════════════════════════

def call_llm_via_bridge(system_prompt: str, user_prompt: str,
                        timeout: int = 25) -> Optional[str]:
    """DEPRECATED alias kept so any old caller still works.

    Now a thin wrapper around the pure-Python call_llm().
    """
    return call_llm(system_prompt, user_prompt, timeout=float(timeout))


def shutdown_bridge() -> None:
    """DEPRECATED no-op. The Node bridge no longer exists."""
    return None


# ═══════════════════════════════════════════════════════════════════════════
#  CLI smoke test:  python -m mcp_server.llm_client "Hello, who are you?"
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?", default="Say hello in one short sentence.")
    ap.add_argument("--system", default="You are a concise assistant.")
    ap.add_argument("--max-tokens", type=int, default=200)
    args = ap.parse_args()

    print(f"[llm-client] available={is_available()}", file=sys.stderr)
    text = call_llm(args.system, args.prompt, max_tokens=args.max_tokens)
    if text is None:
        print("[llm-client] FAILED — call_llm returned None", file=sys.stderr)
        sys.exit(1)
    print(text)
