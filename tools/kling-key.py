#!/usr/bin/env python3
"""Enter a Kling API key (hidden input), test it for free, and save it for tools/kling.py.

  python3 tools/kling-key.py            asks for the key, tests it, saves it to .env in this folder if it works
  python3 tools/kling-key.py --test     only tests the key you already have (shell environment or .env)

The key is never printed. .env is gitignored and written readable by you only; if you would rather not have a file,
export the variable KLING_API_KEY in your shell instead. Create keys at https://kling.ai/dev/api-key.
Tests (both free): GET /tasks decides: any answer but an auth error means the key reaches the task API omni-video
uses; GET /account/costs shows the unit balance if this key may read it (info only).
"""
import os, sys, json, time, getpass, urllib.request, urllib.error

BASE = os.environ.get('KLING_BASE', 'https://api-singapore.klingai.com')

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
ENV = os.path.join(ROOT, '.env')   # this repository's own .env: gitignored, never committed

def read_env():
    """Kling keys: the shell environment first, then the .env in this folder. Never printed."""
    env = {}
    if os.path.exists(ENV):
        for l in open(ENV):
            if '=' in l and not l.lstrip().startswith('#'):
                k, v = l.strip().split('=', 1); env[k.strip()] = v.strip().strip('"\'')
    for k in ('KLING_API_KEY', 'KLING_ACCESS_KEY', 'KLING_SECRET_KEY'):
        if os.environ.get(k): env[k] = os.environ[k]
    return env

def get(path, key):
    r = urllib.request.Request(BASE + path, headers={'Authorization': 'Bearer ' + key})
    try: return 200, json.loads(urllib.request.urlopen(r, timeout=30).read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try: return e.code, json.loads(body)
        except ValueError: return e.code, {'message': body[:200]}

def test(key):
    now = int(time.time()); ok = True
    code, d = get(f'/account/costs?start_time={(now - 90 * 86400) * 1000}&end_time={now * 1000}', key)
    if code == 200 and d.get('code') == 0:
        for p in d['data'].get('resource_pack_subscribe_infos', []):
            print(f"  balance OK: {p['resource_pack_name']}: {p['remaining_quantity']:g} of {p['total_quantity']:g} units left ({p['status']})")
    else: print(f"  balance not readable with this key (info only, the balance endpoint wants the old JWT): {d.get('message')}")
    code, d = get('/tasks?task_ids=0', key)   # dummy id: any answer except an auth error means the key is accepted
    if d.get('code') in (1000, 1001, 1002, 1003, 1004) or code == 401:
        ok = False; print(f"  task API FAILED (auth): HTTP {code}, code {d.get('code')}: {d.get('message')}")
    else: print(f"  task API OK: key accepted (HTTP {code}, code {d.get('code')})")
    return ok

def save(key):
    name = 'KLING_API_KEY'; lines = open(ENV).read().splitlines() if os.path.exists(ENV) else []
    lines = [l for l in lines if l.split('=', 1)[0].strip() != name] + [name + '=' + key]
    fd = os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: f.write('\n'.join(lines) + '\n')
    os.chmod(ENV, 0o600); print('  saved to .env in this folder (gitignored, readable by you only)')

def main():
    if '--test' in sys.argv:
        key = read_env().get('KLING_API_KEY', '')
        if not key: sys.exit('no KLING_API_KEY in the environment or in .env')
        sys.exit(0 if test(key) else 1)
    key = getpass.getpass('Kling API key (input hidden): ').strip()
    if not key: sys.exit('no key entered')
    print('testing ...')
    if test(key): save(key); print('done: tools/kling.py will use it')
    else: sys.exit('not saved: the key did not pass the test')

if __name__ == '__main__': main()
