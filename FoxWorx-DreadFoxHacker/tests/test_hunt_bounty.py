"""Hunt (Rabbit Hole) on a bounty quest: whole-scope grants, the program's policy in context, and its
research header and rate limit enforced on common web tools."""
import json

import pytest
from fastapi import HTTPException

from foxworx.models import RabbitSpec
from foxworx.rabbit_guard import bounty_rule_problems
from foxworx.scope import WHOLE_SCOPE, grant_target_ok
from tests.test_autonomous_cli import OWNER, action, finish, settle, setup_cli  # noqa: F401  (fixture)

RULES = {'handle': 'acme', 'header': ['X-Bug-Bounty', 'HackerOne-tester'], 'rps': 2.0}
HEADER = 'X-Bug-Bounty: HackerOne-tester'


def test_bounty_rules_for_web_tools():
    assert bounty_rule_problems('nuclei', ['-u', 'https://a.acme.test'], {}) == []
    missing = bounty_rule_problems('nuclei', ['-u', 'https://a.acme.test'], RULES)
    assert any('-H "X-Bug-Bounty: HackerOne-tester"' in p for p in missing) and any('-rl 2' in p for p in missing)
    assert bounty_rule_problems('/usr/bin/nuclei', ['-u', 'https://a.acme.test', '-H', HEADER, '-rl', '2'], RULES) == []
    assert bounty_rule_problems('ffuf', ['-u', 'https://a.acme.test/FUZZ', '-H', HEADER, '-rate=5'], RULES)
    assert bounty_rule_problems('ffuf', ['-u', 'https://a.acme.test/FUZZ', '-H', HEADER, '-rate', '0'], RULES)
    assert bounty_rule_problems('curl', ['-H', HEADER, 'https://a.acme.test'], RULES) == []
    assert 'cannot send' in bounty_rule_problems('nikto', ['-h', 'a.acme.test'], RULES)[0]
    assert bounty_rule_problems('nmap', ['-sT', 'a.acme.test'], RULES) == []          # not an HTTP tool
    assert 'single requests' in bounty_rule_problems('httpx', ['-H', HEADER, '-rl', '1'], {**RULES, 'rps': 0.5})[0]


def test_whole_scope_target():
    assert grant_target_ok(WHOLE_SCOPE, ['*.acme.test'], [])
    assert not grant_target_ok(WHOLE_SCOPE, [], [])
    assert grant_target_ok('api.acme.test', ['*.acme.test'], []) and not grant_target_ok('acme.org', ['*.acme.test'], [])


class FakeQuests:
    available = True

    async def detail(self, owner, handle):
        return {'program': {'handle': handle, 'policy': 'Do not test the payments flow. Use your own test accounts.'},
                'rules': {'notes': ['Policy note: no DoS']},
                'scopes': [{'identifier': 'api.acme.test', 'instruction': 'Staging data only', 'submission': 1}],
                'borders': {'no_bounty': ['docs.acme.test']}}


def quest_engagement(store, **quest):
    return store.put('engagement', OWNER, {'name': 'Quest · Acme', 'include': ['*.acme.test', 'api.acme.test'],
                                          'exclude': ['pay.acme.test'], 'notes': '',
                                          'quest': {'handle': 'acme', 'automation': 'allowed',
                                                    'header': RULES['header'], 'rps': 2.0, **quest}})


def install_fake_nuclei(runner, tmp_path):
    """A stand-in named nuclei. The registry prefers system folders (no shadowing), so resolve it explicitly:
    the test must never launch a real scanner."""
    path = tmp_path / 'bin' / 'nuclei'
    path.write_text('#!/bin/sh\necho "fixture nuclei $*"\n'); path.chmod(0o700)
    registry = runner.jobs.registry
    registry.scan()
    original = registry.resolve

    def resolve(name):
        if name == 'nuclei':
            return {**original('fixture-good'), 'name': 'nuclei', 'path': str(path)}
        return original(name)
    registry.resolve = resolve


@pytest.mark.asyncio
async def test_whole_scope_run_reads_policy_and_enforces_header_and_rate(setup_cli, store, tmp_path):
    runner, _, gateway, _, spec = setup_cli
    install_fake_nuclei(runner, tmp_path)
    runner.quests = FakeQuests()
    eng = quest_engagement(store)
    bare = ['-u', 'https://api.acme.test']
    good = [*bare, '-H', HEADER, '-rl', '2']
    gateway.replies = [action('run_tool', name='nuclei', args=bare, reason='Quick template check'),
                       action('run_tool', name='nuclei', args=good, reason='Retry with the program rules'), finish()]
    started = runner.start(OWNER, RabbitSpec(**{**spec, 'engagement_id': eng['id'], 'target': WHOLE_SCOPE}))
    assert started['bounty_rules'] == RULES
    result = await settle(runner, started['id'])
    assert result['status'] == 'solved', result
    blocked, ran = result['steps'][0], result['steps'][1]
    assert blocked['status'] == 'blocked' and 'research header' in blocked['detail'] and '-rl 2' in blocked['detail']
    assert ran['status'] == 'succeeded' and ran['tool'] == 'nuclei'
    state = json.loads(gateway.requests[0][0][1]['content'].split('\n', 1)[1])
    assert state['fixed_target'].startswith('the whole contract scope')
    assert state['in_scope_assets'] == ['*.acme.test', 'api.acme.test'] and state['exclusions'] == ['pay.acme.test']
    bp = state['bounty_program']
    assert 'payments flow' in bp['policy_untrusted_text'] and bp['asset_instructions'] == {'api.acme.test': 'Staging data only'}
    assert bp['max_requests_per_second'] == 2.0 and bp['not_bounty_eligible'] == ['docs.acme.test']


@pytest.mark.asyncio
async def test_whole_scope_still_blocks_out_of_scope_and_excluded_hosts(setup_cli, store, tmp_path):
    runner, _, gateway, _, spec = setup_cli
    install_fake_nuclei(runner, tmp_path)
    eng = quest_engagement(store)
    rules = ['-H', HEADER, '-rl', '2']
    gateway.replies = [action('run_tool', name='nuclei', args=['-u', 'https://pay.acme.test', *rules], reason='excluded'),
                       action('run_tool', name='nuclei', args=['-u', 'https://evil.test', *rules], reason='outside'),
                       action('finish_run', status='blocked', summary='Nothing allowed', next_steps='Pick in-scope assets')]
    started = runner.start(OWNER, RabbitSpec(**{**spec, 'engagement_id': eng['id'], 'target': WHOLE_SCOPE}))
    result = await settle(runner, started['id'])
    assert [s['status'] for s in result['steps']] == ['blocked', 'blocked']
    assert all('outside the engagement scope' in s['detail'] for s in result['steps'])


def test_whole_scope_needs_installed_tools_and_respects_scheme_only(setup_cli, store):
    runner, _, _, _, spec = setup_cli
    eng = quest_engagement(store)
    with pytest.raises(HTTPException) as e:
        runner.start(OWNER, RabbitSpec(**{**spec, 'engagement_id': eng['id'], 'target': WHOLE_SCOPE,
                                          'execution_mode': 'workflows', 'profiles': ['dns-a']}))
    assert e.value.status_code == 400
    locked = quest_engagement(store, automation='restricted')
    with pytest.raises(HTTPException) as e:
        runner.start(OWNER, RabbitSpec(**{**spec, 'engagement_id': locked['id'], 'target': WHOLE_SCOPE}))
    assert e.value.status_code == 403 and 'restricts automation' in e.value.detail
