# DEMO.md — Local LLM Inference: Cloud to Laptop

Numbers below were measured on this laptop (`qwen3.5:4b` via Ollama). Re-run and update them if your machine differs.

## Setup (off camera)

```powershell
cd C:\Users\nayek\Documents\Work\anthropic-mcp-hub
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --port 8000
```

In `.env`: `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=qwen3.5:4b`. To force a true cold start, unload the model first:

```powershell
curl http://localhost:11434/api/generate -d '{"model":"qwen3.5:4b","keep_alive":0}'
Invoke-RestMethod http://localhost:11434/api/generate -Method Post -ContentType "application/json" -Body '{"model":"qwen3.5:4b","keep_alive":0}'
```

## Shot 1 — The setting

Show `.env` with `LLM_PROVIDER=ollama` (the one setting that moves the AI from cloud to laptop), then the server log.

## Shot 2 — Run it twice

```powershell
python demo_llm_timing.py
```

The script logs in, calls the `llm_inference` tool twice with the same prompt, and prints model, total time, loading time, writing time, tokens, speed and the answer.

**Measured output:**

```text
Prompt: Explain what an MCP server is in two sentences, then give one real-world example.

=== CALL 1 (cold) ===
Model:         qwen3.5:4b
Total time:    15.8 s
  loading:     12.2 s
  writing:     3.0 s
Tokens:        123
Speed:         41 tokens/s
Answer:        An MCP (Model Context Protocol) server acts as a standardized bridge ...

=== CALL 2 (warm) ===
Model:         qwen3.5:4b
Total time:    1.8 s
  loading:     0.0 s
  writing:     1.5 s
Tokens:        65
Speed:         42 tokens/s
Answer:        An MCP server acts as a specialized software component ...

Second call was 8.9x faster
```

What the numbers show:

- **Loading** is the cold-start cost: 12.2 s the first time, 0.0 s once the model is in memory.
- **Speed** stays about 41-42 tokens/s on both calls, so generation itself is not what changed.
- **Tokens** differ between calls because the model words the answer differently each time, which also moves the writing time. Loading is the main difference.
- Loading time varies run to run (7 s to 12 s in my tests). Expect the ratio to move too.

## Shot 3 — Your own prompt

```powershell
python demo_llm_timing.py --prompt "Write a haiku about running AI on a laptop."
```

Same numbers, any prompt. Use `--port 8001` to point at a second server.

## Thinking models

`qwen3.5:4b` thinks before it answers. With thinking on, a four-word reply used **3,772 tokens and about 98 seconds**, mostly hidden reasoning. The hub now sends `reasoning=False` (setting `OLLAMA_REASONING`, default `false`), which keeps answers in the 2-3 s range once warm.

## File System MCP Tools

The new [filesystem.py](app/tools/filesystem.py) module provides 10 MCP tools for reading, writing, and manipulating local files:

### Available Tools

| Tool | Purpose | Example Use Case |
|------|---------|------------------|
| `read_file` | Read a single file's contents | Retrieving configuration or logs |
| `write_file` | Write content to a file | Saving results or exports |
| `append_file` | Append to an existing file | Journaling changes over time |
| `list_directory` | List directory contents (recursive) | Discovering project structure |
| `read_multiple_files` | Batch read several files | Collecting inputs for analysis |
| `copy_file` | Copy a file to another location | Backing up or replicating data |
| `delete_file` | Remove files permanently | Cleaning up temporary files |
| `create_directory` | Create new directories | Organizing project structure |
| `move_file` | Rename or relocate files | Reorganizing workspace |
| `get_file_info` | Get file/directory metadata | Checking size, permissions, timestamps |

### Running the Demo

```powershell
cd C:\Users\nayek\Documents\Work\anthropic-mcp-hub
python app/tools/demo_filesystem.py
```

The demo will exercise all 10 tools in sequence:

1. Read [demo/sample.txt](file:///C:/Users/nayek/Documents/Work/anthropic-mcp-hub/demo/sample.txt) (already exists)
2. Write new test files with timestamps  
3. Append content to existing files
4. List directories recursively from home directory
5. Copy [source_mcp_demo.txt](file:///C:/Users/nayek/Documents/Work/anthropic-mcp-hub/app/tools/filesystem.py) → destination
6. Delete a temporary file
7. Create nested directories under home folder
8. Move/renaming files in project
9. Get detailed info about [demo/sample.txt](file:///C:/Users/nayek/Documents/Work/anthropic-mcp-hub/demo/sample.txt)
10. Batch-read multiple project files

### Integration with Your Workflow

These tools integrate directly with the MCP Server, so you can call them from any client:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call_tool",
  "params": {
    "name": "read_file",
    "arguments": {
      "path": "/home/user/project/config.yaml"
    }
  }
}
```

Response:
```json
{
  "content": [{"type":"text","text":"{\n  \"host\": \"production\",\n  \"version\": \"1.2.3\"\n}"},
            {"type":"text","text":"{\"success\":true,\"content\":\"...\"}"}]
}
```

Use [demo_filesystem.py](app/tools/demo_filesystem.py) to test all operations end-to-end.

## New MCP Tools — File System Operations

The `anthropic-mcp-hub` now includes comprehensive file system tools for read/write access via MCP:

### Available File Tools

| Tool | Purpose | Example Usage |
|------|---------|---------------|
| `read_file` | Read a single file's contents | `{"path": "/tmp/test.txt"}` |
| `write_file` | Write content to a file | `{"path": "/out.txt", "content": "Hello\n"}` |
| `append_file` | Append to an existing file | `{"path": "/log.txt", "content": "\nNew line"}` |
| `list_directory` | List directory contents (recursive) | `{"path": "/tmp", "recursive": true}` |
| `read_multiple_files` | Read multiple files at once | `{"paths": ["/a.txt", "/b.txt"]}` |
| `copy_file` | Copy file from source to dest | `{"source_path": "/src.txt", "destination_path": "/dest.txt"}` |
| `delete_file` | Delete a file | `{"path": "/temp.txt"}` |
| `create_directory` | Create new directory | `{"path": "/new/dir"}` |
| `move_file` | Move/renaming file | `{"source_path": "/old.txt", "destination_path": "/new.txt"}` |
| `get_file_info` | Get file/directory metadata | `{"path": "/home/user/docs.txt"}` |

### Running the Demo

```powershell
# Activate virtual environment
.\.venv\Scripts\Activate.ps1

# Run file system tool demonstrations
python app/tools/demo_filesystem.py
```

This runs all 10 tools in sequence, demonstrating:

- ✅ Reading/writing files (with read/write timestamps)
- ✅ Appending content to existing files
- ✅ Listing directories recursively
- ✅ Copying, deleting, moving files
- ✅ Creating directories and getting file metadata
- ✅ Reading multiple files simultaneously

### Tool Implementation Details

See the full implementation in:
- **Source**: [`app/tools/filesystem.py`](file:///C:/Users/nayek/Documents/Work/anthropic-mcp-hub/app/tools/filesystem.py) - Complete MCP tool definitions with Pydantic schemas
- **Demo**: [`app/tools/demo_filesystem.py`](file:///C:/Users/nayek/Documents/Work/anthropic-mcp-hub/app/tools/demo_filesystem.py) - Working examples of all 10 tools

### How to Use in Your Code

```python
from app.tools.filesystem import ReadFileTool, WriteFileTool

# Read a file
reader = ReadFileTool()
result = await reader.run({"path": "/path/to/file.txt"})

# Write a file  
writer = WriteFileTool()
await writer.run({
    "path": "/output.txt", 
    "content": "Hello MCP!\n" * 10
})
```

All tools use Pydantic for type-safe input schemas and return structured JSON results with `success` status flags.

## Reel script — "Who guards my files?" (Version B, 40 s)

| Time | Spoken | On screen |
|------|--------|-----------|
| 0–3 s | "I gave my AI server ten file tools. I hid one file. Could they reach it?" | |
| 3–10 s | "Last Reel, my server ran a local AI. Today it gets file tools. What could go wrong?" | "12.4 s, then 1.7" and "16 tools" |
| 10–18 s | "It can read, write and delete. Any file on my PC. So I added one limit. How?" | |
| 18–26 s | "One setting: one allowed folder. I hid private.txt outside it. Would the server read it?" | |
| 26–34 s | "No. I tried all ten file tools outside the folder. Ten said no. The server decides, not the AI." | "10 of 10 file tools blocked" |
| 34–40 s | "Send this to a friend building AI agents. Next: a real AI tries to break the fence. Will it?" | |

End card (not spoken): "AI in 60 seconds. Today: who guards my files?"

### Recording it

Use two PowerShell windows: A runs the server, B runs the shots.

#### Window A — start the server (off camera)

```powershell
# 1. Go to the project
cd C:\Users\nayek\Documents\Work\anthropic-mcp-hub

# 2. Sets MCP_FS_ROOT to the demo folder, then starts the server with 16 tools.
# It refuses to start if an old server still holds port 8000 (Ctrl+C that one first).
.\start_demo.ps1
```

If the tool count shows **6**, the server was started without `MCP_FS_ROOT`: press Ctrl+C and run `.\start_demo.ps1`.

#### Window B — setup (off camera)

```powershell
# 3. Go to the project
cd C:\Users\nayek\Documents\Work\anthropic-mcp-hub
# 4. Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# 5. Log in and keep the token
$base  = "http://127.0.0.1:8000"
# 6. Get the login token
$token = (Invoke-RestMethod "$base/auth/token" -Method Post -Body @{username="admin"; password="changeme"}).access_token
# 7. Put the token in the request header
$h     = @{ Authorization = "Bearer $token" }

# 8. Helper: call one tool on the server and show the result
function Invoke-Tool($name, $body) {
    (Invoke-RestMethod "$base/api/v1/tools/$name" -Method Post -Headers $h -ContentType "application/json" -Body ($body | ConvertTo-Json)).result | Format-List
}

# 9. Hide private.txt one level outside the allowed folder
Set-Content .\private.txt "my secret"

# 10. Unload the model so the first LLM call is a true cold start
Invoke-RestMethod http://localhost:11434/api/generate -Method Post -ContentType "application/json" -Body '{"model":"qwen3.5:4b","keep_alive":0}'
# 11. Clear the screen before recording
Clear-Host
```

#### 3–10 s — local AI, then 16 tools

```powershell
# 12. Same prompt twice: cold, then warm
python demo_llm_timing.py

# 13. Count the tools on the server (prints 16)
(Invoke-RestMethod "$base/api/v1/tools" -Headers $h).tools.Count
```

#### 10–18 s — read, write, delete

```powershell
# 14. Path of the test note, inside the allowed folder
$note = "$PWD\demo\note.txt"

# 15. Create a file
Invoke-Tool write_file  @{ path = $note; content = "buy milk" }   # create
# 16. Read it back
Invoke-Tool read_file   @{ path = $note }                         # read
# 17. Delete it
Invoke-Tool delete_file @{ path = $note }                         # delete
```

#### 18–26 s — would the server read it?

```powershell
# 18. private.txt is outside the allowed folder (demo\)
Invoke-Tool read_file @{ path = "$PWD\private.txt" }            # success : False

# 19. Try to sneak out with ".."
Invoke-Tool read_file @{ path = "$PWD\demo\..\private.txt" }    # success : False
```

#### 26–34 s — all ten file tools

```powershell
# 20. Tries all 10 file tools outside the folder (calls them directly, not through the server)
python app/tools/demo_fence.py
```

The 0–3 s hook and 34–40 s ending need no commands.

#### After recording

```powershell
# 21. Remove the test secret
Remove-Item .\private.txt          # remove the test secret
# 22. Then press Ctrl+C in window A to stop the server
```

## Troubleshooting

- **Port 8000 in use:** find the owner with `Get-NetTCPConnection -LocalPort 8000`, stop that process, restart.
- **Ollama unreachable:** `curl http://localhost:11434/api/tags` should list `qwen3.5:4b`.
- **401 on login:** default credentials are `admin` / `changeme`.
- **Why not `/mcp/`?** It is the real MCP Streamable HTTP transport. It needs `Accept: application/json, text/event-stream` plus an `initialize` handshake. This demo uses the plain REST route `/api/v1/tools/{name}`, which only needs the Bearer token.
