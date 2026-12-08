"""Claude subscription provider: same accounts and isolation as the DreadFox trading app, no real CLI calls."""
import asyncio
import json
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from foxworx.app import create_app
from foxworx.claude_agent import ClaudeAgent, ISOLATION_ENV
from foxworx.model_gateway import make_tools


class Events:
    def __init__(self):
        self.items = []

    def event(self, *args):
        self.items.append(args)


def agent(cfg, tmp_path, monkeypatch, replies, signed_in=('main', 'backup')):
    monkeypatch.setenv('FOXWORX_CLAUDE_BACKUP_DIR', str(tmp_path / 'claude-backup'))
    a = ClaudeAgent(cfg, Events(), None)
    a.installed = lambda: '/usr/bin/claude-fake'
    calls = []

    async def fake_run(args, env, *, stdin=b'', timeout=20, cwd=None, owner=None):
        account = 'backup' if 'CLAUDE_CONFIG_DIR' in env else 'main'
        calls.append({'args': args, 'env': env, 'stdin': stdin, 'account': account})
        if args[1:3] == ['auth', 'status']:
            on = account in signed_in
            return 0, json.dumps({'loggedIn': on, 'authMethod': 'claude.ai' if on else 'none',
                                  'subscriptionType': 'pro' if on else None}).encode()
        reply = replies.pop(0)
        return 0, json.dumps(reply(account) if callable(reply) else reply).encode()
    a._run = fake_run
    return a, calls


def ok(content='hi', calls=()):
    return {'type': 'result', 'is_error': False, 'structured_output': {'content': content, 'calls': list(calls)}}


def test_requests_use_main_login_with_no_tools_and_isolation(cfg, tmp_path, monkeypatch):
    a, calls = agent(cfg, tmp_path, monkeypatch, [ok('answer')])
    r = asyncio.run(a.complete('op', 'opus', [{'role': 'system', 'content': 'rules'},
                                              {'role': 'user', 'content': 'hello'}], make_tools()))
    assert r['content'] == 'answer' and r['calls'] == []
    run = [c for c in calls if c['args'][1] == '-p'][0]
    args, env = run['args'], run['env']
    assert run['account'] == 'main' and 'CLAUDE_CONFIG_DIR' not in env           # main = ~/.claude
    assert args[args.index('--tools') + 1] == '' and '--strict-mcp-config' in args
    assert args[args.index('--setting-sources') + 1] == '' and '--disable-slash-commands' in args
    assert '--no-session-persistence' in args and args[args.index('--model') + 1] == 'opus'
    assert all(env[k] == v for k, v in ISOLATION_ENV.items())
    assert not any(k in env for k in ('ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN', 'ANTHROPIC_BASE_URL'))
    assert b'hello' in run['stdin'] and b'rules' not in run['stdin']             # system text goes to the prompt file


def test_function_requests_are_validated(cfg, tmp_path, monkeypatch):
    good = ok('plan', [{'name': 'propose_job', 'arguments': json.dumps({'tool': 'nmap'})}])
    bad = ok('plan', [{'name': 'run_shell', 'arguments': '{}'}])
    a, _ = agent(cfg, tmp_path, monkeypatch, [good, bad])
    r = asyncio.run(a.complete('op', 'default', [{'role': 'user', 'content': 'scan'}], make_tools()))
    assert r['calls'][0]['name'] == 'propose_job' and r['calls'][0]['id'].startswith('claude_')
    with pytest.raises(HTTPException) as exc:
        asyncio.run(a.complete('op', 'default', [{'role': 'user', 'content': 'scan'}], make_tools()))
    assert exc.value.status_code == 502 and 'No command was executed' in exc.value.detail


def test_out_of_usage_switches_to_the_other_signed_in_account(cfg, tmp_path, monkeypatch):
    limited = {'type': 'result', 'is_error': True, 'result': "You've hit your usage limit · resets at 5pm"}
    a, calls = agent(cfg, tmp_path, monkeypatch, [limited, ok('from backup')])
    r = asyncio.run(a.complete('op', 'default', [{'role': 'user', 'content': 'x'}], []))
    assert r['content'] == 'from backup' and a.active() == 'backup'
    assert [c['account'] for c in calls if c['args'][1] == '-p'] == ['main', 'backup']


def test_out_of_usage_without_a_backup_is_a_clear_429(cfg, tmp_path, monkeypatch):
    limited = {'type': 'result', 'is_error': True, 'result': 'usage limit reached'}
    a, _ = agent(cfg, tmp_path, monkeypatch, [limited], signed_in=('main',))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(a.complete('op', 'default', [{'role': 'user', 'content': 'x'}], []))
    assert exc.value.status_code == 429 and a.active() == 'main'


def test_api_lists_claude_without_keys_and_validates_accounts(cfg):
    app = create_app(cfg, _allow_root_for_tests=True)
    with TestClient(app, base_url=cfg.origin, client=('127.0.0.1', 49999)) as c:
        assert c.post('/api/login', json={'token': cfg.local_token}, headers={'Origin': cfg.origin}).status_code == 200
        c.headers.update({'Origin': cfg.origin, 'X-Foxworx-CSRF': c.get('/api/session').json()['csrf']})
        row = {p['id']: p for p in c.get('/api/ai/settings').json()['providers']}['claude']
        assert row['auth_method'] == 'claude_subscription' and not row['requires_key']
        assert c.put('/api/ai/keys/claude', json={'api_key': 'sk-x'}).status_code == 400
        assert 'opus' in c.get('/api/ai/models?provider=claude').json()['models']
        assert c.post('/api/claude/account', json={'account': 'someone-else'}).status_code == 422
        assert c.post('/api/claude/login/code', json={'account': 'main', 'code': 'abc'}).status_code in (409, 503)
