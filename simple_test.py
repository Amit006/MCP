import httpx
import time

time.sleep(2)  # Wait for server to start

# Get token
print('Getting token...')
auth_resp = httpx.post(
    'http://127.0.0.1:8000/auth/token',
    data={'username': 'admin', 'password': 'changeme'}
)
if auth_resp.status_code != 200:
    print(f'Auth failed: {auth_resp.text}')
    exit(1)

token = auth_resp.json()['access_token']
print(f'✓ Got token')

# Test the simpler deprecated /sse endpoint
print('\nTesting /sse endpoint (deprecated custom transport)...')
headers = {'Authorization': f'Bearer {token}'}
resp = httpx.get('http://127.0.0.1:8000/sse', headers=headers, timeout=5)
print(f'Status: {resp.status_code}')

if resp.status_code == 200:
    lines = resp.text.split('\n')[:10]
    print('Response:')
    for line in lines[:5]:
        if line.strip():
            print(f'  {line[:100]}')
else:
    print(f'Error: {resp.text[:200]}')

# Try listing tools via POST to /messages (deprecated)
print('\nTesting deprecated /messages endpoint...')
# First we need to know what tools are available
# Let's just try calling word_count
test_body = {'tool': 'word_count', 'input': {'text': 'hello world'}}
resp = httpx.post('http://127.0.0.1:8000/messages', json=test_body, headers=headers)
print(f'Status: {resp.status_code}')
print(f'Response: {resp.json()}')
