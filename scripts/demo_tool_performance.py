"""
Time every MCP tool through the live server and print one table.

  .\\scripts\\start_demo.ps1          # window A
  python scripts/demo_tool_performance.py   # window B

Test data: files go in a new perf_<id> folder inside --root, and Neo4j entries
under a new user perf-test-<id>. Both are removed at the end. Documents added by
rag_ingest stay in the server's memory until it restarts.
"""
import argparse
import shutil
import statistics
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FAST_RUNS, MODEL_RUNS = 10, 3
MODEL_TOOLS = {"llm_inference", "rag_query"}


def error_of(result):
    """Tools report failures inside a normal 200 response, so look for them here."""
    if result.get("error"):
        return str(result["error"])
    if result.get("success") is False or result.get("valid") is False:
        return "tool reported failure"
    return None


def build_cases(folder, user, token):
    """tool name -> (input for run i, files that must exist before run i)."""
    def path(name):
        return str(Path(folder) / name)

    base, note = path("base.txt"), "Refunds are accepted within 30 days of purchase."
    return {
        "word_count": lambda i: ({"text": "one two three " * 100}, []),
        "auth_tool": lambda i: ({"action": "validate", "token": token}, []),
        "neo4j_memory": lambda i: ({"action": "retrieve", "user_id": user, "content": "perf"}, []),
        "rag_ingest": lambda i: ({"text": f"{note} Test note {i}.", "metadata": {"source": "perf-test"}}, []),
        "rag_query": lambda i: ({"query": "How many days do I have to ask for a refund?"}, []),
        "llm_inference": lambda i: ({"prompt": "What is RAG in AI? Answer in one sentence.", "use_cache": False}, []),
        "read_file": lambda i: ({"path": base}, [base]),
        "read_multiple_files": lambda i: ({"paths": [base, base]}, [base]),
        "list_directory": lambda i: ({"path": str(folder)}, [base]),
        "get_file_info": lambda i: ({"path": base}, [base]),
        "write_file": lambda i: ({"path": path(f"write{i}.txt"), "content": "hello"}, []),
        "append_file": lambda i: ({"path": base, "content": "more\n"}, [base]),
        "copy_file": lambda i: ({"source_path": base, "destination_path": path(f"copy{i}.txt")}, [base]),
        "create_directory": lambda i: ({"path": path(f"dir{i}")}, []),
        "move_file": lambda i: ({"source_path": path(f"m{i}.txt"), "destination_path": path(f"moved{i}.txt")}, [path(f"m{i}.txt")]),
        "delete_file": lambda i: ({"path": path(f"d{i}.txt")}, [path(f"d{i}.txt")]),
    }


def remove_neo4j_user(user):
    from langchain_neo4j import Neo4jGraph

    from app.core.config import settings
    graph = Neo4jGraph(url=settings.neo4j_uri, username=settings.neo4j_username, password=settings.neo4j_password)
    graph.query("MATCH (u:User {id: $id}) OPTIONAL MATCH (u)-[:HAS_MEMORY]->(m:Memory) DETACH DELETE u, m", {"id": user})
    return graph.query("MATCH (u:User {id: $id}) RETURN count(u) AS n", {"id": user})[0]["n"]


def main():
    import httpx

    parser = argparse.ArgumentParser(description="Time every MCP tool through the live server.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--root", default=str(ROOT / "demo"), help="the server's MCP_FS_ROOT folder")
    args = parser.parse_args()

    run_id = uuid.uuid4().hex[:8]
    user, folder = f"perf-test-{run_id}", Path(args.root).resolve() / f"perf_{run_id}"
    failed, stored = [], False

    with httpx.Client(base_url=f"http://127.0.0.1:{args.port}", timeout=300) as client:
        login = client.post("/auth/token", data={"username": "admin", "password": "changeme"})
        login.raise_for_status()
        token = login.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        offered = [t["name"] for t in client.get("/api/v1/tools").raise_for_status().json()["tools"]]

        def call(name, body):
            start = time.perf_counter()
            resp = client.post(f"/api/v1/tools/{name}", json=body)
            ms = (time.perf_counter() - start) * 1000
            if resp.status_code != 200:
                return ms, f"HTTP {resp.status_code}"
            return ms, error_of(resp.json()["result"])

        cases = build_cases(folder, user, token)
        folder.mkdir()
        try:
            # Untimed warm-up: load the model and embedder, connect to Neo4j, add one document.
            print("Warming up...")
            stored = call("neo4j_memory", {"action": "store", "user_id": user, "content": "perf test entry"})[1] is None
            for name in ("rag_ingest", "llm_inference"):
                call(name, cases[name](999)[0])

            print(f"\n{'Tool':<21}{'Typical':>10}{'Slowest':>10}{'Runs':>6}  Result")
            for name in offered:
                if name not in cases:
                    print(f"{name:<21}{'':>26}  NO TEST")
                    failed.append(name)
                    continue
                times, errors = [], []
                runs = MODEL_RUNS if name in MODEL_TOOLS else FAST_RUNS
                for i in range(runs):
                    body, needs = cases[name](i)
                    for f in needs:
                        Path(f).write_text("hello\n", encoding="utf-8")
                    ms, error = call(name, body)
                    times.append(ms)
                    if error:
                        errors.append(error)
                if errors:
                    failed.append(name)
                    print(f"{name:<21}{'-':>10}{'-':>10}{runs:>6}  FAILED {len(errors)}/{runs}: {errors[0][:160]}")
                else:
                    print(f"{name:<21}{statistics.median(times):>7.0f} ms{max(times):>7.0f} ms{runs:>6}  OK")
        finally:
            shutil.rmtree(folder)
            if stored:
                left = remove_neo4j_user(user)
                print(f"\nNeo4j test entries removed: {left == 0}")

    print(f"{len(offered) - len(failed)} of {len(offered)} tools passed")
    if len(offered) < len(cases):
        print("Some tools are not offered. Start the server with .\\scripts\\start_demo.ps1 to get all 16.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
