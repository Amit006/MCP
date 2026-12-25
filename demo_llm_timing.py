import argparse
import time

import httpx

DEFAULT_PROMPT = "Explain what an MCP server is in two sentences, then give one real-world example."
DEFAULT_REWORDED = "Explain what an MCP server is in two sentences and then give one real world example."

parser = argparse.ArgumentParser(description="Time the llm_inference tool: cold call, warm call, then a semantic cache hit.")
parser.add_argument("--port", type=int, default=8000)
parser.add_argument("--prompt", default=DEFAULT_PROMPT)
parser.add_argument("--reworded", default=None, help="Prompt for the cache call (default: a light rewording of --prompt)")
args = parser.parse_args()
reworded = args.reworded or (DEFAULT_REWORDED if args.prompt == DEFAULT_PROMPT else args.prompt.rstrip(".") + ", please.")

BASE = f"http://127.0.0.1:{args.port}"

token = httpx.post(f"{BASE}/auth/token", data={"username": "admin", "password": "changeme"}).json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

print(f"Prompt:   {args.prompt}")
print(f"Reworded: {reworded}")

# Calls 1 and 2 skip the cache lookup so every rerun measures the model itself.
# Call 3 uses the cache: a reworded prompt should come back from memory.
calls = [
    ("CALL 1 (cold)", args.prompt, False),
    ("CALL 2 (warm)", args.prompt, False),
    ("CALL 3 (cache, reworded prompt)", reworded, True),
]

walls = []
for label, prompt, use_cache in calls:
    start = time.time()
    resp = httpx.post(
        f"{BASE}/api/v1/tools/llm_inference",
        json={"prompt": prompt, "use_cache": use_cache},
        headers=headers,
        timeout=300,
    )
    wall_s = time.time() - start
    resp.raise_for_status()
    r = resp.json()["result"]
    walls.append(wall_s)

    print(f"\n=== {label} ===")
    print(f"Model:         {r['model']}")
    print(f"Total time:    {wall_s:.2f} s")
    if r.get("cache_hit"):
        print(f"Cache:         HIT (similarity {r['similarity']:.3f})")
    else:
        tokens = r.get("tokens_generated", 0)
        load_s = r.get("load_ms", 0) / 1000
        write_s = r.get("generate_ms", 0) / 1000
        speed = tokens / write_s if write_s else 0
        print("Cache:         miss" if use_cache else "Cache:         skipped")
        print(f"  loading:     {load_s:.1f} s")
        print(f"  writing:     {write_s:.1f} s")
        print(f"Tokens:        {tokens}")
        print(f"Speed:         {speed:.0f} tokens/s")
    print(f"Answer:        {r['response'].strip()}")

print(f"\nWarm call was {walls[0] / walls[1]:.1f}x faster than cold")
print(f"Cache call was {walls[1] / walls[2]:.0f}x faster than warm")
