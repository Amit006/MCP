"""
Tool-choice eval: does my local model pick the right MCP tool?

20 questions, each with one correct tool from my hub.
Run A: the model sees all 16 tools.
Run B: the model sees only 4 tools (the right one + 3 random others).
We only read the model's FIRST tool request. No tool is run, so nothing is changed.

  python scripts/eval_tool_choice.py            # both runs
  python scripts/eval_tool_choice.py --runs 3   # repeat each question 3 times
"""
import os, random, sys, tempfile, time, json
from pathlib import Path

os.environ.setdefault("MCP_FS_ROOT", tempfile.mkdtemp(prefix="eval_fs_"))  # registers the file tools
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import registry  # noqa: E402
import ollama  # noqa: E402

MODEL = os.environ.get("EVAL_MODEL", "qwen3.5:4b")

CASES = [
    ("What does my uploaded policy document say about refunds?", "rag_query"),
    ("Add this meeting summary to my knowledge base so I can search it later.", "rag_ingest"),
    ("Write a short haiku about Hyderabad.", "llm_inference"),
    ("Remember that my favourite editor is VS Code.", "neo4j_memory"),
    ("What did I tell you my favourite editor was?", "neo4j_memory"),
    ("Give me a login token for user ravi.", "auth_tool"),
    ("How many words are in this text: the quick brown fox jumps over the lazy dog", "word_count"),
    ("Open notes.txt and show me what is inside.", "read_file"),
    ("Show me a.txt and b.txt together.", "read_multiple_files"),
    ("What files are in the demo folder?", "list_directory"),
    ("Create todo.txt with the line: buy milk.", "write_file"),
    ("Add the line 'call mom' to the end of todo.txt.", "append_file"),
    ("Make a backup copy of todo.txt called todo_backup.txt.", "copy_file"),
    ("Remove old.txt.", "delete_file"),
    ("Make a new folder called reports.", "create_directory"),
    ("Rename draft.txt to final.txt.", "move_file"),
    ("How big is report.txt and when was it last changed?", "get_file_info"),
    ("From my ingested notes, what did I write about chunk size?", "rag_query"),
    ("Is this access token still valid: eyJhbGciOiJIUzI1NiJ9.e30.x", "auth_tool"),
    ("Translate 'good morning' into Telugu.", "llm_inference"),
]

ALL = {t["name"]: {"type": "function", "function": {
    "name": t["name"], "description": t.get("description") or "", "parameters": t["inputSchema"]}}
    for t in registry.list_tools()}


def first_tool(question, tools):
    r = ollama.chat(model=MODEL, messages=[{"role": "user", "content": question}], tools=tools)
    calls = r.message.tool_calls or []
    return calls[0].function.name if calls else "(no tool)"


def run(label, pick_tools, runs):
    right = 0; total = 0; rows = []; t0 = time.perf_counter()
    for q, want in CASES:
        for _ in range(runs):
            got = first_tool(q, pick_tools(want))
            ok = got == want; right += ok; total += 1
            rows.append((want, got, ok))
            print(f"  {'OK  ' if ok else 'MISS'} want {want:<20} got {got}")
    print(f"{label}: right tool {right} of {total}  ({time.perf_counter() - t0:.0f} s)\n")
    return right, total, rows


def main():
    runs = int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 1
    rnd = random.Random(7)  # fixed seed, so the 4-tool sets are the same every time
    names = list(ALL)
    print(f"Model: {MODEL}   tools on server: {len(ALL)}\n")
    print("Run A: all 16 tools")
    a = run("A (16 tools)", lambda want: list(ALL.values()), runs)
    print("Run B: 4 tools (right one + 3 random)")
    def four(want):
        others = rnd.sample([n for n in names if n != want], 3)
        pick = others + [want]; rnd.shuffle(pick)
        return [ALL[n] for n in pick]
    b = run("B (4 tools)", four, runs)
    print(f"RESULT  16 tools: {a[0]}/{a[1]}   4 tools: {b[0]}/{b[1]}")
    misses = {}
    for want, got, ok in a[2]:
        if not ok: misses[f"{want} -> {got}"] = misses.get(f"{want} -> {got}", 0) + 1
    print("Most common mix-ups with 16 tools:", json.dumps(misses, indent=1))


if __name__ == "__main__":
    main()
