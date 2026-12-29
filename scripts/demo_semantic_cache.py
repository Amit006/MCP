"""
Semantic cache demo for the Reel. Runs in-process (no server, no login on screen).

Round 1: 3 new questions -> the model answers (MISS), the cache stores them.
Round 2: the same questions, reworded -> should come back from the cache (HIT).
Round 3: look-alike questions that mean something else -> should MISS.
Round 4: round 3 again with a loose threshold, to show what goes wrong.
Each line shows the best similarity score, even on a miss.

  python scripts/demo_semantic_cache.py              # real model (Ollama)
  python scripts/demo_semantic_cache.py --users      # two users: private by default, shared on request
  python scripts/demo_semantic_cache.py --fake-llm   # no model: a 2 s fake answer (also works with --users)
"""
import asyncio
import sys
import time
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.identity import current_user_id  # noqa: E402
from app.core.semantic_cache import semantic_cache  # noqa: E402
from app.tools.llm_inference import LLMInferenceTool  # noqa: E402

SYSTEM = "Answer in one short sentence."
FIRST = ["What is RAG in AI?", "How do I reset my password?", "What is the refund policy?"]
REWORDED = ["Can you explain RAG in AI?", "How can I reset my password?", "Tell me the refund policy."]
LOOKALIKE = ["What is RAM in a computer?", "How do I delete my password?", "What is the shipping policy?"]
STRICT, LOOSE = 0.92, 0.70


def best_score(prompt):
    """Highest similarity to anything already cached (shown even when it is a miss)."""
    if not len(semantic_cache):
        return None
    v = semantic_cache._vector(prompt)
    return float(np.max(np.stack([e.vector for e in semantic_cache._entries.values()]) @ v))


async def ask(tool, prompt):
    score = best_score(prompt)
    t0 = time.perf_counter()
    r = await tool.run({"prompt": prompt, "system_prompt": SYSTEM})
    ms = (time.perf_counter() - t0) * 1000
    tag = "HIT " if r["cache_hit"] else "MISS"
    sc = f"{score:.2f}" if score is not None else "  - "
    print(f"  {tag}  score {sc}  {ms:7.0f} ms   {prompt}")
    if r["cache_hit"]:
        print(f"  {'':24}answer: {r['response'][:70]}")
    return r["cache_hit"], ms


async def run_round(tool, threshold, title, questions):
    semantic_cache._threshold = threshold
    print(f"\n{title}   (threshold {threshold})")
    return [await ask(tool, q) for q in questions]


async def main():
    tool = LLMInferenceTool()
    semantic_cache.enabled = True
    semantic_cache.clear()
    semantic_cache._vector("warm up")  # load the embedding model before timing anything

    first = await run_round(tool, STRICT, "ROUND 1: new questions", FIRST)
    reworded = await run_round(tool, STRICT, "ROUND 2: same meaning, new words", REWORDED)
    saved = OrderedDict(semantic_cache._entries)  # cache holds only round 1 answers here
    trap = await run_round(tool, STRICT, "ROUND 3: look-alike, different meaning", LOOKALIKE)
    semantic_cache._entries = OrderedDict(saved)  # forget round 3, so round 4 is a fair test
    loose = await run_round(tool, LOOSE, "ROUND 4: same look-alikes, LOOSE threshold", LOOKALIKE)

    model_ms = [ms for _, ms in first]
    hit_ms = [ms for hit, ms in reworded if hit]
    print("\nRESULT")
    print(f"  model answer (avg)  {sum(model_ms) / len(model_ms):7.0f} ms")
    if hit_ms:
        print(f"  cache hit (avg)     {sum(hit_ms) / len(hit_ms):7.0f} ms")
    print(f"  strict {STRICT}: reworded hits {sum(h for h, _ in reworded)}/3, wrong hits {sum(h for h, _ in trap)}/3")
    print(f"  loose  {LOOSE}: wrong hits {sum(h for h, _ in loose)}/3")


async def ask_as(tool, user, prompt, share=False):
    token = current_user_id.set(user)  # the server sets this from the login token
    try:
        r = await tool.run({"prompt": prompt, "system_prompt": SYSTEM, "share": share})
    finally:
        current_user_id.reset(token)
    tag = f"HIT  ({r['cache_source']})" if r["cache_hit"] else "MISS (model)"
    print(f"  {user:6}{tag:15}{r['time_ms']:7.0f} ms   {prompt}{'   [share=true]' if share else ''}")


async def users_demo():
    tool = LLMInferenceTool()
    semantic_cache.enabled = True
    semantic_cache._threshold = STRICT
    semantic_cache.clear()
    semantic_cache._vector("warm up")

    print("\nSTEP 1: private by default")
    await ask_as(tool, "alice", "How do I reset my password?")
    await ask_as(tool, "alice", "How can I reset my password?")
    await ask_as(tool, "bob", "How can I reset my password?")

    print("\nSTEP 2: shared only when asked")
    await ask_as(tool, "alice", "What is the refund policy?", share=True)
    await ask_as(tool, "bob", "Tell me the refund policy.")


if __name__ == "__main__":
    demo = users_demo if "--users" in sys.argv else main
    if "--fake-llm" in sys.argv:
        async def slow(_messages):
            await asyncio.sleep(2)
            return SimpleNamespace(content="(fake answer)", usage_metadata={"output_tokens": 3}, response_metadata={})
        with patch("app.tools.llm_inference.llm", SimpleNamespace(ainvoke=slow)):
            asyncio.run(demo())
    else:
        asyncio.run(demo())
