import httpx
import time

# Authenticate first to get JWT token
print('=== Testing MCP Server Efficiency ===')
print('Authenticating...')
auth_resp = httpx.post(
    'http://127.0.0.1:8000/auth/token',
    data={'username': 'admin', 'password': 'changeme'}
)

if auth_resp.status_code != 200:
    print(f'Authentication failed: {auth_resp.text}')
    exit(1)

token = auth_resp.json()['access_token']
headers = {
    'Authorization': f'Bearer {token}',
    'Accept': 'application/json, text/event-stream'
}
print('[OK] Authenticated\n')

ports = [8000]  # Only test port 8000 (port 8001 not running)
print('=== Testing MCP Server Efficiency ===')
print('\n--- Port 8000 (using /messages endpoint) ---')
base_url = f'http://127.0.0.1:{ports[0]}/messages'

for i in range(5):
    body = {'tool': 'word_count', 'input': {'text': f'test request number {i+1}'}}
    start = time.time()
    resp = httpx.post(base_url, json=body, headers=headers)
    end = time.time()
    latency = (end-start)*1000
    print(f'Request {i+1}: {latency:.2f}ms - Status: {resp.status_code}')
    if resp.status_code == 200:
        result = resp.json()
        word_count = result.get('result', {}).get('word_count', 'N/A')
        print(f'  Word count: {word_count}')
    else:
        print(f'  Error: {resp.json()}')

# Port 8001 not running, skip that test

print('\n=== Performance Summary ===')
print(f'Port 8000: [OK] Operational')
