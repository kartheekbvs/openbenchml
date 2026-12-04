"""End-to-end smoke test: load .env, then exercise the agent's LLM path.

Run:  python /home/z/my-project/scripts/smoke_test_llm.py
"""
from __future__ import annotations
import os, sys, time, json
from pathlib import Path

# 1) Load .env manually (no extra dependency)
env_path = Path("/home/z/my-project/.env")
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

# 2) Import the agent + client
sys.path.insert(0, "/home/z/my-project")
from mcp_server.llm_client import is_available, call_llm, call_llm_json
from mcp_server.agent import call_llm as agent_call_llm, run_agent, _llm_available

print("=" * 60)
print("OpenBenchML — pure-Python LLM smoke test")
print("=" * 60)
print(f"ZAI_BASE_URL = {os.environ.get('ZAI_BASE_URL')}")
print(f"ZAI_MODEL    = {os.environ.get('ZAI_MODEL')}")
print(f"ZAI_API_KEY  = {'***' + os.environ.get('ZAI_API_KEY', '')[-6:] if os.environ.get('ZAI_API_KEY') else 'NOT SET'}")
print(f"available()  = {is_available()}")
print(f"_llm_available() = {_llm_available()}")
print()

# 3) Test 1 — raw text call
print("[1/3] Raw text call...")
t0 = time.time()
text = call_llm("You are a concise assistant.",
                "Reply with one short sentence confirming you are online.",
                max_tokens=64, timeout=30.0)
print(f"    elapsed={time.time()-t0:.1f}s")
print(f"    text={text!r}")
assert text, "FAIL: empty LLM response"
print("    PASS")
print()

# 4) Test 2 — JSON call
print("[2/3] JSON call...")
t0 = time.time()
parsed = call_llm_json(
    "Return ONLY valid JSON, no markdown.",
    'Return this exact JSON: {"status":"online","model":"glm-4.5-flash"}',
    max_tokens=128, timeout=30.0,
)
print(f"    elapsed={time.time()-t0:.1f}s")
print(f"    parsed={parsed}")
assert parsed and parsed.get("status") == "online", "FAIL: bad JSON"
print("    PASS")
print()

# 5) Test 3 — Agent end-to-end (ML code generation)
print("[3/3] Agent end-to-end (ML code generation)...")
t0 = time.time()
r = agent_call_llm("Train a random forest on iris and print accuracy + confusion_matrix")
print(f"    elapsed={time.time()-t0:.1f}s")
print(f"    action   = {r.get('action')}")
print(f"    cell_type= {r.get('cell_type')}")
explain = (r.get('explanation') or '')[:200]
code    = (r.get('code') or '')
print(f"    explanation (first 200): {explain}")
print(f"    code length: {len(code)} chars")
print(f"    code (first 400):")
print("    " + "\n    ".join(code.splitlines()[:15]))
assert code and "import" in code, "FAIL: agent didn't return code"
print("    PASS")
print()

print("=" * 60)
print("ALL TESTS PASSED — pure-Python LLM is wired up correctly.")
print("=" * 60)
