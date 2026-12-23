import argparse
import time

import httpx

DEFAULT_PROMPT = "Explain what an MCP server is in two sentences, then give one real-world example."

parser = argparse.ArgumentParser(description="Time the llm_inference tool: cold call vs warm call.")
parser.add_argument("--port", type=int, default=8000)
parser.add_argument("--prompt", default=DEFAULT_PROMPT)
args = parser.parse_args()

BASE = f"http://127.0.0.1:{args.port}"

token = httpx.post(f"{BASE}/auth/token", data={"username": "admin", "password": "changeme"}).json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

print(f"Prompt: {args.prompt}")

walls = []
for label in ("CALL 1 (cold)", "CALL 2 (warm)"):
    start = time.time()
    resp = httpx.post(
        f"{BASE}/api/v1/tools/llm_inference",
        json={"prompt": args.prompt},
        headers=headers,
        timeout=300,
    )
    wall_s = time.time() - start
    resp.raise_for_status()
    r = resp.json()["result"]
    walls.append(wall_s)

    tokens = r.get("tokens_generated", 0)
    load_s = r.get("load_ms", 0) / 1000
    write_s = r.get("generate_ms", 0) / 1000
    speed = tokens / write_s if write_s else 0

    print(f"\n=== {label} ===")
    print(f"Model:         {r['model']}")
    print(f"Total time:    {wall_s:.1f} s")
    print(f"  loading:     {load_s:.1f} s")
    print(f"  writing:     {write_s:.1f} s")
    print(f"Tokens:        {tokens}")
    print(f"Speed:         {speed:.0f} tokens/s")
    print(f"Answer:        {r['response'].strip()}")

print(f"\nSecond call was {walls[0] / walls[1]:.1f}x faster")
