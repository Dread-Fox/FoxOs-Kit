"""Bounty Quests: HackerOne scope -> FoxWorx borders, quest accept/refresh, and the h1 bridge."""
import stat

import pytest
from fastapi import HTTPException

from foxworx.quests import BLOCK_END, BLOCK_START, Quests, borders

SCOPES = [
    {'asset_type': 'WILDCARD', 'identifier': '*.example.com', 'bounty': 1, 'submission': 1},
    {'asset_type': 'URL', 'identifier': 'api.example.com, https://app.example.com/v2', 'bounty': 1, 'submission': 1},
    {'asset_type': 'CIDR', 'identifier': '192.0.2.0/24', 'bounty': 1, 'submission': 1},
    {'asset_type': 'URL', 'identifier': 'docs.example.com', 'bounty': 0, 'submission': 1},
    {'asset_type': 'URL', 'identifier': 'status.example.com', 'bounty': 0, 'submission': 0},
    {'asset_type': 'GOOGLE_PLAY_APP_ID', 'identifier': 'com.example.app', 'bounty': 1, 'submission': 1},
    {'asset_type': 'WILDCARD', 'identifier': 'www.example-*.com', 'bounty': 1, 'submission': 1},
]


def test_borders_only_widen_to_bounty_eligible_network_assets():
    b = borders(SCOPES)
    assert b['include'] == ['*.example.com', 'api.example.com', 'https://app.example.com/v2', '192.0.2.0/24']
    assert b['exclude'] == ['status.example.com']
    assert b['no_bounty'] == ['docs.example.com']
    assert b['other'] == ['GOOGLE_PLAY_APP_ID: com.example.app']
    assert b['skipped'] == ['www.example-*.com']


def fake_h1(tmp_path, automation='allowed'):
    """A stand-in h1.py that answers `quest show` with canned JSON."""
    payload = {'program': {'handle': 'example', 'name': 'Example Corp', 'score': 80, 'max_sev': 'critical'},
               'rules': {'automation': automation, 'rps': 2.0, 'header': ['X-Bug-Bounty', 'HackerOne-tester'], 'notes': []},
               'scopes': SCOPES, 'payouts': [], 'hunt': None, 'recon': None, 'last_sync': '2026-12-01T00:00:00Z'}
    script = tmp_path / 'h1.py'
    script.write_text('import json,sys\nprint(json.dumps(%r))\n' % (payload,))
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return script


class Jobs:
    def engagement(self, owner, id):
        raise HTTPException(404, 'nope')


@pytest.mark.asyncio
async def test_accept_creates_quest_engagement_with_rules(cfg, store, tmp_path):
    cfg.h1_cli = str(fake_h1(tmp_path, automation='restricted'))
    q = Quests(cfg, store, Jobs())
    result = await q.accept('local-operator', 'example')
    eng = result['engagement']
    assert eng['name'] == 'Quest · Example Corp'
    assert eng['include'][0] == '*.example.com' and 'status.example.com' in eng['exclude']
    assert eng['quest']['automation'] == 'restricted'
    assert eng['program_url'] == 'https://hackerone.com/example'
    assert 'AUTOMATION: RESTRICTED' in eng['notes'] and 'X-Bug-Bounty: HackerOne-tester' in eng['notes']
    assert eng['notes'].startswith(BLOCK_START)


@pytest.mark.asyncio
async def test_refresh_keeps_operator_notes_and_reuses_engagement(cfg, store, tmp_path):
    cfg.h1_cli = str(fake_h1(tmp_path))
    q = Quests(cfg, store, Jobs())
    first = (await q.accept('local-operator', 'example'))['engagement']
    first['notes'] += '\nmy own lead: check /v2/orders'
    store.put('engagement', 'local-operator', first)
    again = await q.accept('local-operator', 'example')
    assert again['refreshed'] and again['engagement']['id'] == first['id']
    assert again['engagement']['notes'].split(BLOCK_END, 1)[1].strip() == 'my own lead: check /v2/orders'
    assert len([e for e in store.list('engagement', 'local-operator') if e.get('quest')]) == 1


@pytest.mark.asyncio
async def test_missing_toolkit_and_bad_handles_fail_closed(cfg, store, tmp_path):
    cfg.h1_cli = str(tmp_path / 'absent.py')
    q = Quests(cfg, store, Jobs())
    with pytest.raises(HTTPException) as e:
        await q.detail('local-operator', 'example')
    assert e.value.status_code == 503
    with pytest.raises(HTTPException):
        Quests.handle('../etc')
