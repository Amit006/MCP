"""Show that re-ingesting a document makes the cache forget answers built from it.

Run from the repo root, with Ollama running:
    python scripts/demo_invalidation.py
"""
import asyncio
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.anthropic_client import llm  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.semantic_cache import semantic_cache  # noqa: E402
from app.rag.store import rag_store  # noqa: E402
from app.tools.rag_ingest import RagIngestTool  # noqa: E402
from app.tools.rag_query import RagQueryTool  # noqa: E402

QUESTION = "how many days do I have to get a refund?"
POLICY = "Refund policy: you can get a refund within {days} days of purchase."


async def ingest(path: Path, days: int) -> int:
    path.write_text(POLICY.format(days=days), encoding="utf-8")
    result = await RagIngestTool().run(
        {"text": path.read_text(encoding="utf-8"), "metadata": {"source": path.name}}
    )
    if "error" in result:
        raise SystemExit(f"ingest failed: {result['error']}")
    print(f"\nIngested the {days}-day policy. Cache entries invalidated: {result['invalidated']}")
    return result["invalidated"]


async def ask(step: str, invalidated: int) -> tuple:
    start = time.perf_counter()
    result = await RagQueryTool().run({"query": QUESTION})
    ms = (time.perf_counter() - start) * 1000
    if "error" in result:
        raise SystemExit(f"query failed: {result['error']}")
    answer = " ".join(result["answer"].split())
    print(f"\n{step}\n  answer:      {answer}\n  latency:     {ms:.0f} ms")
    print(f"  cache_hit:   {result['cache_hit']}\n  invalidated: {invalidated}")
    return step, ms, result["cache_hit"], invalidated, answer


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    semantic_cache.enabled = True
    # Load both models first, so loading time is not counted against the first answer.
    print(f"Warming up ({settings.llm_provider}: {settings.ollama_model})...")
    rag_store.warm_up()
    await llm.ainvoke("Say OK.")

    with tempfile.TemporaryDirectory() as folder:
        policy = Path(folder) / "refund_policy.md"
        removed = await ingest(policy, 30)
        rows = [await ask("1. First ask", removed)]
        rows.append(await ask("2. Same question", 0))
        removed = await ingest(policy, 15)
        rows.append(await ask("3. After the rewrite", removed))

    print(f"\n{'Step':<22}{'ms':>8}  {'cache_hit':<10}{'invalidated':<13}answer")
    for step, ms, hit, removed, answer in rows:
        print(f"{step:<22}{ms:>8.0f}  {str(hit):<10}{removed:<13}{answer[:60]}")

    # Close the connection to Ollama here. Left open, Python can crash on Windows while exiting.
    client = getattr(llm, "_async_client", None)
    if client is not None:
        await client._client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
