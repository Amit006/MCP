# DEMO.md — Local AI server, step by step

Each topic has the same layout: what it is, steps to show it, with and without it, pros and cons.

| # | Topic | Without it | With it |
| --- | --- | --- | --- |
| 1 | [Local model](#1-local-model) | Prompts go to a cloud API | Prompts stay on the laptop |
| 2 | [Warm model](#2-warm-model) | 19.7 s (cold) | 1.8 s (warm) |
| 3 | [Thinking turned off](#3-thinking-turned-off) | about 98 s for a four-word reply | 2-3 s |
| 4 | [Semantic cache](#4-semantic-cache) | 1.8 s for a repeated question | 0.04 s |
| 5 | [Huge prompts](#5-huge-prompts-and-the-cache) | Always answered by the model | **Can return a wrong answer** past 256 tokens |
| 6 | [File tools with a fence](#6-file-tools-with-a-fence) | Any file on the PC is reachable | Only one folder is reachable |

[Topic 7](#7-tool-performance) times all 16 tools.

**Showing caching?** Go straight to [CACHING: run the tests](#caching-run-the-tests).

**Where the numbers come from:** measured on this laptop on 23 Dec 2026 with `qwen3.5:4b` on Ollama, except the thinking-on figures in topic 3, which were recorded earlier. Results vary from run to run.

# CACHING: run the tests

Run these in order. Each one says what you should see. Times were measured on this laptop on 29 Dec 2026 and vary from run to run.

**Get ready**

1. Open a WSL window and leave it open, so Ollama stays reachable.
2. Open PowerShell and run:

   ```powershell
   cd C:\Users\nayek\Documents\Work\anthropic-mcp-hub
   .\.venv\Scripts\Activate.ps1
   ```

**Test 1: automated cache tests (no Ollama needed)**

3. Run:

   ```powershell
   python -m pytest tests/test_semantic_cache.py tests/test_cache_user_isolation.py tests/test_shared_cache.py -q
   ```

4. You should see `36 passed`.

**Test 2: a reworded question is answered from the cache**

5. Run:

   ```powershell
   python scripts/demo_semantic_cache.py
   ```

6. You should see:
   - Round 2: 3 `HIT`, a few milliseconds each. A model answer took about 0.6 s.
   - Round 3: 3 `MISS`, because the meaning is different.
   - Round 4: 1 wrong `HIT`, because the threshold is loosened to 0.70.

**Test 3: users are kept apart**

7. Run:

   ```powershell
   python scripts/demo_semantic_cache.py --users
   ```

8. You should see Bob get a `MISS` on Alice's private question, and a `HIT (shared)` on the one Alice shared.

**Test 4: a changed document is forgotten right away**

9. Run:

   ```powershell
   python scripts/demo_invalidation.py
   ```

10. You should see:

    | Step | Answer | Time | `cache_hit` | Invalidated |
    | --- | --- | --- | --- | --- |
    | First ask | 30 days | 662 ms | False | 0 |
    | Same question | 30 days | 9 ms | True | 0 |
    | After rewriting the policy to 15 days | 15 days | 421 ms | False | 1 |

**Test 5: speed through the live server**

11. In a second window (window A), go to the project and run `.\scripts\start_demo.ps1`.
12. In your first window, run:

    ```powershell
    python scripts/demo_llm_timing.py
    ```

13. You should see CALL 3 show `Cache: HIT` and finish far faster than CALL 2.

**More:** refreshing an answer and letting one expire are Parts D and E under [Caching demo starts here](#caching-demo-starts-here).

## Setup

Ollama runs inside WSL (Ubuntu), so Windows can reach it only while WSL is running. Keep a WSL window open for the whole demo.

1. Set these in `.env`:

   ```text
   LLM_PROVIDER=ollama
   OLLAMA_MODEL=qwen3.5:4b
   ```

2. Start the server in window A. This also sets the allowed folder for the file tools:

   ```powershell
   cd C:\Users\nayek\Documents\Work\anthropic-mcp-hub
   .\scripts\start_demo.ps1
   ```

3. Open window B for the demo commands:

   ```powershell
   cd C:\Users\nayek\Documents\Work\anthropic-mcp-hub
   .\.venv\Scripts\Activate.ps1
   ```

## 1. Local model

**What it is:** one setting, `LLM_PROVIDER=ollama`, moves the AI from the cloud to the laptop.

**Steps**

1. Show `LLM_PROVIDER=ollama` in `.env`.
2. Show the server log.
3. Ask your own question:

   ```powershell
   python scripts/demo_llm_timing.py --prompt "Write a haiku about running AI on a laptop."
   ```

| | Without (cloud) | With (local) |
| --- | --- | --- |
| Where the prompt goes | To the cloud provider | Stays on the laptop |
| Cost per call | Paid per token | No API fee |
| Internet | Needed | Not needed once the model is downloaded |

**Pros:** private, no API fee, works offline.

**Cons:** uses the laptop's memory and processor. A 4B model is less capable than a large cloud model.

## 2. Warm model

**What it is:** the first call loads the model into memory. Later calls skip that wait.

**Steps**

1. Unload the model, so the first call is a true cold start:

   ```powershell
   Invoke-RestMethod http://localhost:11434/api/generate -Method Post -ContentType "application/json" -Body '{"model":"qwen3.5:4b","keep_alive":0}'
   ```

2. Run the timing script:

   ```powershell
   python scripts/demo_llm_timing.py
   ```

3. Compare CALL 1 (cold) with CALL 2 (warm). Both skip the cache, so both measure the model.

| | Without (cold) | With (warm) |
| --- | --- | --- |
| Total time | 19.7 s | 1.8 s |
| Loading | 17.4 s | 0.0 s |
| Writing | 1.8 s (92 tokens) | 1.5 s (76 tokens) |
| Speed | about 50 tokens/s | about 50 tokens/s |

The warm call was 11.2x faster. Loading is the main difference. It took 7-17 s across test runs, so the ratio will move.

**Before recording:** run `python scripts/demo_llm_timing.py` once after every server restart, then unload the model and run it again. The first call after a restart can take many seconds longer (29.4 s in one test), most likely because the server also loads the cache's embedding model.

**Pros:** removes the loading wait on every call after the first.

**Cons:** the model occupies memory while it stays loaded. The first user still waits.

## 3. Thinking turned off

**What it is:** `qwen3.5:4b` reasons silently before it answers. The hub turns that off with `OLLAMA_REASONING=false`, which is the default.

**Steps**

1. Keep the default and run `python scripts/demo_llm_timing.py`.
2. To compare, set `OLLAMA_REASONING=true` in `.env`, restart the server and run it again. Expect a long wait.
3. Set it back to `false` and restart.

| | Without the setting (thinking on) | With the setting (thinking off) |
| --- | --- | --- |
| Time | about 98 s for a four-word reply | 2-3 s once warm |
| Tokens | 3,772, mostly hidden reasoning | 76-92 in the topic 2 run |

**Pros:** fast enough to demo live.

**Cons:** hard, multi-step questions may get weaker answers.

## 4. Semantic cache

**What it is:** the server remembers answers. If a new question means nearly the same as an old one, it returns the stored answer without calling the model.

```text
question -> similar question stored? -- yes --> return stored answer (HIT)
                                     -- no ---> call the model, store the answer (MISS)
```

### Caching demo starts here

**Before you start:** keep a WSL window open so Ollama stays reachable. If the demo hangs or cannot connect, `localhost` may not be reaching WSL. Run this in the same window first (and in window A before starting the server):

```powershell
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
```

**Part A: show how the cache decides (no server needed)**

1. Open PowerShell and go to the project:

   ```powershell
   cd C:\Users\nayek\Documents\Work\anthropic-mcp-hub
   .\.venv\Scripts\Activate.ps1
   ```

2. Run the cache demo:

   ```powershell
   python scripts/demo_semantic_cache.py
   ```

3. Point out each round as it prints:

   | Round | What it asks | What you should see |
   | --- | --- | --- |
   | 1 | New questions | 3 `MISS`: the model answers, about 1-2 s each |
   | 2 | The same questions, reworded | 3 `HIT`: answers from the cache, about 0.02 s each |
   | 3 | Similar words, different meaning | 3 `MISS`: the cache correctly refuses |
   | 4 | Round 3 again with a loose threshold (0.70) | 1 wrong `HIT`: why the threshold is strict |

**Part B: show the speed through the live server**

4. In window A, start the server:

   ```powershell
   .\scripts\start_demo.ps1
   ```

5. In window B, run the timing demo:

   ```powershell
   python scripts/demo_llm_timing.py
   ```

6. Compare the last two calls:
   - **CALL 2 (warm):** `Cache: skipped`, about 1.8 s.
   - **CALL 3 (reworded prompt):** `Cache: HIT (similarity 0.997)`, about 0.04 s.

7. End on the last line, `Cache call was ...x faster than warm`. It was 46x and 88x in two test runs.

**Part C: show that users are kept apart (no server needed)**

8. Run the two-user demo:

   ```powershell
   python scripts/demo_semantic_cache.py --users
   ```

9. Point out each line (measured 25 Dec 2026):

   | Who asks | What you should see | Why |
   | --- | --- | --- |
   | Alice, new question | `MISS (model)`, 0.9 s | Nothing stored yet |
   | Alice, reworded | `HIT (private)`, 0.03 s | Her own stored answer |
   | Bob, same reworded question | `MISS (model)`, 0.7 s | Alice's answer is private |
   | Alice, new question with `share=true` | `MISS (model)`, 0.8 s | The answer also goes into the shared pool |
   | Bob, reworded | `HIT (shared)`, 0.04 s | Alice chose to share it |

   The script sets the user directly. On the live server, the user comes from the login token.

**Part D: refresh an old answer (uses the live server)**

The question asks for a random number, so you can see at once when the answer changes.

10. Keep the server from Part B running in window A. In window B, log in and create a helper (paste once):

    ```powershell
    $base  = "http://127.0.0.1:8000"
    $token = (Invoke-RestMethod "$base/auth/token" -Method Post -Body @{username="admin"; password="changeme"}).access_token
    $h     = @{ Authorization = "Bearer $token" }

    function Ask($prompt, $use_cache = $true, $share = $false) {
        $body = @{ prompt = $prompt; use_cache = $use_cache; share = $share } | ConvertTo-Json
        (Invoke-RestMethod "$base/api/v1/tools/llm_inference" -Method Post -Headers $h -ContentType "application/json" -Body $body -TimeoutSec 300).result |
            Select-Object response, cache_hit, cache_source, similarity, time_ms | Format-List
    }

    $q = "Pick a random number between 1 and 1000000. Reply with only the number."
    ```

11. Run these one at a time:

    ```powershell
    Ask $q           # 1. New question
    Ask $q           # 2. Same question again
    Ask $q $false    # 3. Refresh (use_cache = false)
    Ask $q           # 4. Ask once more
    ```

12. Compare the numbers (measured 27 Dec 2026; yours will differ):

    | Call | `response` | `cache_hit` | Time | Why |
    | --- | --- | --- | --- | --- |
    | 1 | 742913 | False | 6.8 s | Nothing stored yet, and the first call after a server start is slow |
    | 2 | 742913 | True | 0.01 s | Stored answer |
    | 3 | **438275** | False | 0.2 s | The model answers again |
    | 4 | **438275** | True | 0.01 s | The new answer replaced the old one |

    **It works if call 4 matches call 3.** If calls 1 and 3 happen to give the same number, run call 3 again.

**Part E: let an old answer expire (uses the live server)**

Answers normally expire after 24 hours. This part shortens that to 30 seconds so you can show it.

13. In window A, stop the server with Ctrl+C, then start it with the short limit:

    ```powershell
    $env:SEMANTIC_CACHE_TTL_SECONDS = "30"
    .\scripts\start_demo.ps1
    ```

14. In window B, paste the setup from step 10 again if it is a new window. Then run all four lines together:

    ```powershell
    Ask $q            # 1. New question
    Ask $q            # 2. Same question again
    Start-Sleep 35    # Wait until the answer is older than 30 seconds
    Ask $q            # 3. Ask once more
    ```

15. Compare the results (measured 27 Dec 2026; yours will differ):

    | Call | `response` | `cache_hit` | Time | Why |
    | --- | --- | --- | --- | --- |
    | 1 | 734251 | False | 0.4 s | Nothing stored yet |
    | 2 | 734251 | True | 0.01 s | Stored answer |
    | 3 | **647291** | False | 0.2 s | The stored answer expired, so the model answers again |

    **It works if call 3 shows `cache_hit : False`.**

16. Go back to 24 hours: press Ctrl+C in window A, then run:

    ```powershell
    Remove-Item Env:SEMANTIC_CACHE_TTL_SECONDS
    .\scripts\start_demo.ps1
    ```

**Caching demo ends here.** The rest of this topic is background.

To check only the scores without Ollama, add `--fake-llm` to step 2. Its 2-second "model" time is simulated, so do not quote it.

### With and without

| | Without cache | With cache (hit) |
| --- | --- | --- |
| Repeated or reworded question | 1.8 s (warm model) | 0.04 s |
| Tokens generated | 76 | 0 |
| Same question, same wording back? | No, the wording varies | Yes, the stored answer |
| New question (miss) | Model time only | Model time plus the lookup and store |

These are full times through the server, from `demo_llm_timing.py`. The lookup alone takes about 10-20 ms.

### Should two users share the cache?

**Not by default.** Each logged-in user gets their own answers. A prompt can contain personal data, and the cache matches on *similar* meaning, so a shared cache could give one user's answer to another.

The user comes from the login token on every request, never from the tool input, so a caller cannot ask for someone else's cache. The local stdio connection has no login and counts as one user.

**To share an answer on purpose,** send `"share": true`. It goes into a second pool that every user can read:

- Your private cache is checked first, then the shared pool. A hit reports `cache_source` as `private` or `shared`, never who shared it.
- `share` skips your private cache, so an earlier personal answer is never published by accident.
- Prompts over 1,000 characters are never shared (see topic 5). The result's `shared` field says whether the answer is in the pool.
- Any logged-in user can share, and a shared answer stays for up to 24 hours or until a restart. Never share personal data.

### What if a cached answer is out of date?

An answer is deleted after 24 hours, and the next ask calls the model again. To replace it sooner, send `"use_cache": false`:

| Step | Request | Answer |
| --- | --- | --- |
| 1 | Ask a question | Model answers, and the answer is stored |
| 2 | Ask again | Stored answer from step 1 |
| 3 | Ask again with `"use_cache": false` | Model answers, and **the new answer replaces the old one** |
| 4 | Ask again | Stored answer from step 3 |

- Reworded questions are replaced too, if they score at or above the threshold.
- Only your private answer is replaced. To replace the shared one as well, add `"share": true`. Any logged-in user can do this.
- A refresh asks the same model again. It cannot add facts the model does not know, so use a tool that fetches live data for those.
- **Document answers (`rag_query`)** are cached too. Ingesting a new version with the same `source` removes the answers built from the old one (Test 4). Adding a *different* document does not clear older answers.

### Why the threshold is 0.92

| Stored question | New question | Score | At 0.92 | At 0.70 |
| --- | --- | --- | --- | --- |
| What is RAG in AI? | Can you explain RAG in AI? | 0.95 | Hit, correct | |
| How do I reset my password? | How can I reset my password? | 0.99 | Hit, correct | |
| What is the refund policy? | Tell me the refund policy. | 0.94 | Hit, correct | |
| How do I reset my password? | How do I **delete** my password? | 0.81 | Miss, correct | **Hit, wrong answer** |
| What is the refund policy? | What is the shipping policy? | 0.50 | Miss, correct | Miss, correct |

A strict threshold also misses some real matches: "What is the refund policy?" and "Can you tell me about refunds?" score only 0.794.

### Pros and cons

| Pros | Cons |
| --- | --- |
| Repeated questions return in milliseconds | No gain when every question is new |
| No model work on a hit, and no token cost with a cloud model | A close but different question can get the wrong answer |
| Different users, models and system prompts never share answers | Each user's first ask still calls the model, unless another user shared the answer |
| If the cache's embedding step fails, the model is called as normal | Answers can be up to 24 hours out of date, unless refreshed |
| Can be refreshed per call with `"use_cache": false` | A restart clears it, because it lives in memory |

**Good fit:** FAQs, support questions, repeated documentation questions.

**Poor fit:** live data, creative writing, long documents (see topic 5).

### Settings

| `.env` setting | Default | Meaning |
| --- | --- | --- |
| `SEMANTIC_CACHE_ENABLED` | `true` | Turn the cache on or off |
| `SEMANTIC_CACHE_THRESHOLD` | `0.92` | Minimum similarity for a hit |
| `SEMANTIC_CACHE_MAX_ENTRIES` | `500` | Least recently used entries are dropped first |
| `SEMANTIC_CACHE_TTL_SECONDS` | `86400` | How long an answer is kept (24 hours) |

`"use_cache": false` skips the lookup, and the new answer replaces the stored one.

## 5. Huge prompts and the cache

**What happens:** the model that compares questions (`all-MiniLM-L6-v2`) reads only the first **256 tokens**, roughly 1,300 characters in this test. It ignores the rest.

That matters when a prompt is a long document followed by a question. Two different questions about the same document look identical, because the question is never read.

**Test:** the same document with two unrelated questions, "Which warehouse handled section 3?" and "Write a poem about the sea." The right result is always a miss.

| Prompt size | Question at the end | Question at the start |
| --- | --- | --- |
| 8 tokens (no document) | -0.03, miss | -0.03, miss |
| 103 tokens | 0.88, miss | 0.68, miss |
| 494 tokens | **1.00, wrong answer returned** | 0.90, miss |
| 2,051 tokens | **1.00, wrong answer returned** | 0.90, miss |

Putting the question first helps, but 0.90 is too close to the 0.92 limit to rely on.

The same thing happened through the live server with the real model. After "Which warehouse handled section 3?", the request "Write one sentence about the sea" came back as "Warehouse 0 handled section 3."

### With and without

The answers here were short (about 10 tokens), so most of the model's time went on reading the prompt.

| | Without cache | With cache |
| --- | --- | --- |
| Exact same prompt again, 2,600 characters | about 1.0 s | about 0.09 s |
| Exact same prompt again, 10,400 characters | 1.6-2.4 s | about 0.09 s |
| Same document, new question | Correct: the model reads the question | **Wrong: returns the previous question's answer** |
| Lookup time | None | about 57 ms, against 16 ms for a short prompt |

### Pros and cons

**Pros:** an exact repeat skips the most expensive kind of call.

**Cons:** the wrong answer looks like a normal hit, with a similarity of 1.00. Raising the threshold does not fix it.

**What to do today:** send `"use_cache": false` on every long prompt.

## 6. File tools with a fence

**What it is:** ten tools that let an AI client work with files, limited to one folder set by `MCP_FS_ROOT`.

| Group | Tools |
| --- | --- |
| Read | `read_file`, `read_multiple_files`, `list_directory`, `get_file_info` |
| Write | `write_file`, `append_file`, `create_directory`, `copy_file`, `move_file` |
| Delete | `delete_file` |

**Steps**

1. Run all ten tools inside a sandbox folder:

   ```powershell
   python scripts/demo_filesystem.py
   ```

2. Try all ten tools outside the allowed folder:

   ```powershell
   python scripts/demo_fence.py
   ```

3. For the version through the live server, follow commands 14-19 in the recording section below.

| | Without the fence | With the fence |
| --- | --- | --- |
| Files the tools can reach | Any file the server's account can open | Only the `MCP_FS_ROOT` folder |
| Reading `private.txt` outside the folder | Allowed | Refused |
| Escaping with `..` | Allowed | Refused |
| Test result | | 10 of 10 tools blocked |

If `MCP_FS_ROOT` is not set, the server does not offer the file tools at all and shows 6 tools instead of 16.

**Pros:** the server enforces the limit, so it holds whatever the AI asks for.

**Cons:** only one folder is allowed. Files inside it can still be overwritten or deleted, so do not point it at anything you cannot lose.

Code: [filesystem.py](app/tools/filesystem.py)

## 7. Tool performance

**What it is:** one script that calls every tool through the live server and prints its typical (median) and slowest time.

**Steps**

1. Start the server with `.\scripts\start_demo.ps1`, and make sure Ollama and Neo4j are running.
2. In window B, run:

   ```powershell
   python scripts/demo_tool_performance.py
   ```

3. Read the table. It takes about a minute.

| Tool | Typical | Slowest | Runs |
| --- | --- | --- | --- |
| `auth_tool` | 1 ms | 2 ms | 10 |
| `word_count` | 1 ms | 2 ms | 10 |
| `list_directory` | 3 ms | 5 ms | 10 |
| `get_file_info` | 3 ms | 5 ms | 10 |
| `read_file` | 4 ms | 7 ms | 10 |
| `append_file` | 4 ms | 6 ms | 10 |
| `delete_file` | 4 ms | 7 ms | 10 |
| `write_file` | 5 ms | 9 ms | 10 |
| `create_directory` | 6 ms | 9 ms | 10 |
| `copy_file` | 7 ms | 9 ms | 10 |
| `move_file` | 7 ms | 12 ms | 10 |
| `read_multiple_files` | 7 ms | 10 ms | 10 |
| `rag_ingest` | 27 ms | 31 ms | 10 |
| `rag_query` | 708 ms | 1,054 ms | 3 |
| `llm_inference` (warm, no cache) | 1,096 ms | 1,292 ms | 3 |
| `neo4j_memory` | not measured | not measured | login failed |

Measured on 23 Dec 2026. Neo4j was running but rejected the login in `.env`, so `neo4j_memory` has no time yet.

**What it shows:** the server adds very little time. The two slow tools are the two that call the AI model.

**Limits:** one user, one call at a time, small files and one short document. It does not show how the server behaves under load.

**Test data:** the script removes its own files and Neo4j entries. Its RAG documents stay in server memory, so restart the server before demoing `rag_query`.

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
.\scripts\start_demo.ps1
```

If the tool count shows **6**, the server was started without `MCP_FS_ROOT`: press Ctrl+C and run `.\scripts\start_demo.ps1`.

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
# 12. Cold, warm, then a cache hit on a reworded prompt
python scripts/demo_llm_timing.py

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
python scripts/demo_fence.py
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
- **Ollama unreachable:** WSL has probably stopped. Open a WSL window and keep it open. Then `curl http://localhost:11434/api/tags` should list `qwen3.5:4b`.
- **`neo4j_memory` fails in topic 7:** check that Neo4j is running and that `NEO4J_USERNAME` and `NEO4J_PASSWORD` in `.env` are correct, then restart the server.
- **401 on login:** default credentials are `admin` / `changeme`.
- **Call 3 shows `Cache: miss`:** the reworded prompt scored below `SEMANTIC_CACHE_THRESHOLD`. Pass a closer `--reworded` prompt, or check that `SEMANTIC_CACHE_ENABLED` is not `false`.
- **Call 1 is fast and shows no loading time:** the model was still in memory. Unload it first (see topic 2, step 1).
- **Why not `/mcp/`?** It is the real MCP Streamable HTTP transport. It needs `Accept: application/json, text/event-stream` plus an `initialize` handshake. This demo uses the plain REST route `/api/v1/tools/{name}`, which only needs the Bearer token.
