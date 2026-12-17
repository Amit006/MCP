# DEMO.md — 3-shot recording script

Run these in order, on camera, from the `anthropic-mcp-hub` repo root with the venv/interpreter active.

## Shot 1 — the hub is a real MCP server Claude Code can see

```bash
claude mcp list
```
**What you should see:** `anthropic-mcp-hub` listed and connected (see README's "Connect from Claude Code" section for the exact `claude mcp add` command that registers it first, run once beforehand — not on camera).

## Shot 2 — adding a tool is one new file + one line

```bash
cat app/tools/base.py
```
**What you should see:** the `BaseTool` abstract class — `name`, `description`, `input_schema`, `async def run(...)`.

Then show the "Add a new tool" section of the README (the 6-line example), and that `word_count` already exists at `app/tools/word_count.py` as a real instance of that pattern — then add one more line to prove the loop: temporarily comment out `registry.register(WordCountTool())` in `app/main.py`, restart the server, run `claude mcp list` / hit `/` and show `word_count` is gone from the tool list; uncomment it, restart, show it reappears.

```bash
uvicorn app.main:app --port 8000
# in another terminal:
curl http://localhost:8000/
```
**What you should see:** the JSON root response's `"tools"` list with/without `word_count` depending on the comment state.

## Shot 3 — ask Claude Code to use the tools end-to-end

```bash
claude -p "Use the anthropic-mcp-hub tools. First list them, then ingest demo/sample.txt with rag_ingest, then answer 'How long does a refund take?' with rag_query and show the sources."
```
**What you should see:** Claude Code lists the 5 tools, calls `rag_ingest` with the contents of `demo/sample.txt`, then calls `rag_query` and answers "5 to 7 business days" (from policy line 2), citing `demo/sample.txt` as the source.
