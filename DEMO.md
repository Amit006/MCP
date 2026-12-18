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

```powershell
# Run once on the Linux Ollama host.
ollama pull qwen3.5:4b

# On Windows, keep this SSH tunnel open while recording. Ollama stays bound to localhost on Linux.
ssh -N -L 11434:127.0.0.1:11434 <linux-user>@<linux-host>

# Run from this repository root in another PowerShell window.
claude.cmd -p "First list the available anthropic-mcp-hub tools. Then read demo/sample.txt, ingest its contents with rag_ingest using demo/sample.txt as the source, answer 'How long does a refund take?' with rag_query showing the source, and use llm_inference to confirm the local model is available." --allowedTools "Read,mcp__anthropic-mcp-hub__rag_ingest,mcp__anthropic-mcp-hub__rag_query,mcp__anthropic-mcp-hub__llm_inference"
```
**What you should see:** Claude Code lists the 6 tools, calls `rag_ingest` with the contents of `demo/sample.txt`, then calls `rag_query` and answers "5 to 7 business days" (from policy line 2), citing `demo/sample.txt` as the source. It then uses `llm_inference` to generate a direct response from the configured model.
