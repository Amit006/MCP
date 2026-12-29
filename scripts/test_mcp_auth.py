import httpx
import json
import time

# Get JWT token
print('=== Authenticating ===')
auth_resp = httpx.post(
    'http://127.0.0.1:8000/auth/token',
    data={'username': 'admin', 'password': 'changeme'}
)
if auth_resp.status_code != 200:
    print(f'Auth failed: {auth_resp.text}')
    exit(1)

token = auth_resp.json()['access_token']
print(f'✓ Got token: {token[:30]}...')

# Common headers for all MCP requests
headers = {
    'Authorization': f'Bearer {token}',
    'Accept': 'application/json, text/event-stream',
    'Content-Type': 'application/json',
}

# 1. Initialize MCP session
print('\n=== Initializing MCP Session ===')
init_body = {
    'jsonrpc': '2.0',
    'id': 1,
    'method': 'initialize',
    'params': {
        'protocolVersion': '2025-06-18',
        'capabilities': {},
        'clientInfo': {'name': 'test-client', 'version': '1.0'},
    },
}
resp = httpx.post('http://127.0.0.1:8000/mcp', json=init_body, headers=headers)
print(f'Init Status: {resp.status_code}')
if resp.status_code != 200:
    print(f'Error: {resp.text}')
    exit(1)
print('✓ Session initialized')

# 2. List tools
print('\n=== Listing MCP Tools ===')
time.sleep(0.1)  # Small delay between requests
tools_body = {'jsonrpc': '2.0', 'method': 'tools/list', 'params': {}, 'id': 2}
resp = httpx.post('http://127.0.0.1:8000/mcp', json=tools_body, headers=headers)
print(f'Status: {resp.status_code}')
result = resp.json()

if 'result' in result:
    tools = result['result']
    print(f'✓ Tools found: {len(tools)} tools')
    tool_names = [t['name'] for t in tools]
    print(f'  Tool names: {tool_names}')

    # Test a tool call
    if tool_names:
        print(f'\n=== Testing Tool: {tool_names[0]} ===')
        time.sleep(0.1)
        test_body = {
            'jsonrpc': '2.0',
            'method': 'tools/call',
            'params': {'name': tool_names[0], 'arguments': {}},
            'id': 3,
        }
        resp = httpx.post('http://127.0.0.1:8000/mcp', json=test_body, headers=headers)
        print(f'Call Status: {resp.status_code}')
        print(f'Result: {json.dumps(resp.json(), indent=2)}')
else:
    print(f'Response: {json.dumps(result, indent=2)}')
