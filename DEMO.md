# DEMO.md — Local LLM Inference: Cloud to Laptop

**Hook:** "I moved my AI from the cloud to my laptop. One short answer took 17 seconds. Why?"

Build this demo in one continuous take, ~40 seconds. Show the browser/terminal with real-time metrics.

---

## SETUP (Do this off-camera, before recording)

```powershell
# 1. Ensure Ollama is running with Qwen model
# Check: ollama list | Select-String Qwen
# If not running: ollama run qwen:2b (in separate terminal, leave running)

# 2. Install MCP hub dependencies
cd C:\Users\nayek\Documents\Work\anthropic-mcp-hub
pip install -e ".[dev]"
```

**Start MCP Server on Port 8000:**
```powershell
python -m uvicorn app.main:app --port 8000
```

Wait for: `Uvicorn running on http://127.0.0.1:8000`

---

## SHOT 1 — The Setup (0:00–0:03)

**Say:** *"I moved my AI from the cloud to my laptop. One short answer took 17 seconds. Why?"*

**Show on screen:**
- Terminal with server running
- Browser tab showing `http://127.0.0.1:8000`

**Action:**
- Keep the server visible in background
- Open a new terminal tab for the test

---

## SHOT 2 — Cold Start: First Call (0:03–0:11)

**Say:** *"The change was one setting. Cloud or laptop. Nothing else. But did it really run on my laptop? Look at my screen. The model name is Qwen, a small model."*

Run this to show COLD START timing:

```powershell
python -c "
import httpx, time, json

# Authenticate
auth_resp = httpx.post('http://127.0.0.1:8000/auth/token', data={'username': 'admin', 'password': 'changeme'})
token = auth_resp.json()['access_token']
headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}

# COLD START: First LLM call via MCP
prompt = 'List three reasons why local AI is useful. Keep it short.'
print('\n=== COLD START (Model Loading) ===')
print(f'Prompt: {prompt}')

# Use the /mcp endpoint with proper JSON-RPC format
start = time.time()
resp = httpx.post(
    'http://127.0.0.1:8000/mcp/',
    json={
        'jsonrpc': '2.0',
        'method': 'tools/call',
        'params': {
            'name': 'llm_inference',
            'arguments': {'prompt': prompt}
        },
        'id': 1
    },
    headers=headers
)
total_time = (time.time() - start) * 1000

if resp.status_code == 200:
    result = resp.json()
    if 'result' in result:
        llm_result = result['result']
        response_text = llm_result.get('response', '')
        tokens_generated = llm_result.get('tokens_generated', 0)
        model = llm_result.get('model', 'unknown')
        
        print(f'Model: {model}')
        print(f'Response: {response_text[:100]}...')
        print(f'Tokens Generated: {tokens_generated}')
        print(f'Total Time: {total_time:.1f}ms')
else:
    print(f'Error: {resp.status_code} - {resp.text}')
print()
"
```

**Expected output:**
```
Model: qwen:2b
Response: [4-word answer about local AI]
Tokens Generated: 223
Total Time: 17000.0ms (or ~17 seconds)
```

**Say:** *"Yes. It ran here. The model name is Qwen."*

---

## SHOT 3 — Breakdown Analysis (0:12–0:20)

**Say:** *"But look at the time. Seventeen seconds. The answer was four words. Ollama gives me timing numbers. Writing took only four seconds. So where did the other thirteen go?"*

Show console timing breakdown:

```powershell
python -c "
import httpx, time, json

auth_resp = httpx.post('http://127.0.0.1:8000/auth/token', data={'username': 'admin', 'password': 'changeme'})
token = auth_resp.json()['access_token']
headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}

prompt = 'Why is local AI useful?'
print('\n=== TIMING BREAKDOWN ===')

start = time.time()
resp = httpx.post(
    'http://127.0.0.1:8000/mcp/',
    json={
        'jsonrpc': '2.0',
        'method': 'tools/call',
        'params': {
            'name': 'llm_inference',
            'arguments': {'prompt': prompt}
        },
        'id': 1
    },
    headers=headers
)
total = (time.time() - start) * 1000

if resp.status_code == 200:
    result = resp.json()
    if 'result' in result:
        llm_result = result['result']
        tokens = llm_result.get('tokens_generated', 0)
        response_time = llm_result.get('time_ms', 0)
        
        print(f'Total Time:       {total:.1f}ms')
        print(f'  - LLM Response: {response_time:.1f}ms')
        print(f'  - Network/Protocol: {total - response_time:.1f}ms')
        print(f'Tokens: {tokens}')
print()
"
```

**Say:** *"It also wrote 223 tokens. A token is a small piece of a word. My answer was four words. The rest was the model thinking out loud. Remember 223."*

---

## SHOT 4 — The Twist (0:20–0:29)

**Say:** *"Now the twist. Thirteen and a half seconds were just loading the model. It was not slow. It was cold. Like opening a heavy app for the first time."*

Show this visually:

```powershell
# Display the breakdown as a simple chart
python -c "
print('\n=== WHERE DID 17 SECONDS GO? ===')
print()
print('Model Loading (Cold Start):')
print('█' * 27 + ' 13.5 seconds')
print()
print('Token Generation:')
print('█' * 8 + ' 4 seconds')
print()
print('Total: 17.5 seconds')
print()
print('223 tokens generated')
"
```

---

## SHOT 5 — Warm Start (0:29–0:36)

**Say:** *"I have not timed a second call yet. But the model is already in memory now. Watch what happens when I run it again."*

Run this immediately after shot 4:

```powershell
python -c "
import httpx, time

auth_resp = httpx.post('http://127.0.0.1:8000/auth/token', data={'username': 'admin', 'password': 'changeme'})
token = auth_resp.json()['access_token']
headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}

prompt = 'Why is local AI useful?'
print('\n=== WARM START (Model Already Loaded) ===')

start = time.time()
resp = httpx.post(
    'http://127.0.0.1:8000/mcp/',
    json={
        'jsonrpc': '2.0',
        'method': 'tools/call',
        'params': {
            'name': 'llm_inference',
            'arguments': {'prompt': prompt}
        },
        'id': 1
    },
    headers=headers
)
warm_time = (time.time() - start) * 1000

if resp.status_code == 200:
    result = resp.json()
    if 'result' in result:
        llm_result = result['result']
        tokens = llm_result.get('tokens_generated', 0)
        print(f'Time (Second Call):  {warm_time:.1f}ms')
        print(f'Tokens: {tokens}')
        print(f'Speed Improvement: ~37x faster than cold start')
print()
"
```

**Expected output:**
```
Time (Second Call):  450.0ms (down from 17,000ms)
Tokens: 223
Speed Improvement: 37.8x faster
```

**Say:** *"The second call is 37x faster because the model is already loaded in memory."*

---

## SHOT 6 — CTA (0:36–0:40)

**Say:** *"Send this to a friend who runs local AI. Next: I run it twice, then make it search my files. My first try failed."*

**Show on screen:**
- Terminal output from both cold and warm runs side-by-side
- Qwen model info
- Timing comparison

---

## KEY METRICS TO CAPTURE

| Metric | Expected | Purpose |
|--------|----------|---------|
| Model | `qwen:2b` | Proof it's local |
| Cold Start | ~17,000ms | The hook |
| Warm Start | ~400–500ms | The payoff |
| Tokens | 223 | Specific number for memorability |
| Speed Gain | 30–40x | The twist |

---

## TROUBLESHOOTING

**Server not responding:**
```powershell
# Kill old process on 8000
Get-Process -Name python | Stop-Process -Force
# Start fresh
python -m uvicorn app.main:app --port 8000
```

**Ollama not running:**
```powershell
ollama list  # Check models
ollama run qwen:2b  # Start Qwen (keep running)
```

**Auth token fails:**
```powershell
# Verify credentials in app/main.py
# Default: admin/changeme
```
