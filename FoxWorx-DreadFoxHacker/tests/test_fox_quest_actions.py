"""The Fox's quest functions in chat: find quests, prepare a quest acceptance card, open a report draft.

None of them may change state: accepting stays the operator's click, drafts open unsaved, nothing is submitted.
"""
import json

import pytest

from foxworx.ai import Copilot
from foxworx.jobs import JobManager
from foxworx.model_gateway import ModelGateway
from foxworx.models import ChatSpec
from foxworx.quests import Quests
from foxworx.registry import Registry
from tests.test_quests import fake_h1

OWNER = 'local-operator'


@pytest.fixture
def copilot(cfg, store):
    cfg.api_key = 'test-only-not-a-real-key'; cfg.model = 'test-model'
    registry = Registry(cfg); manager = JobManager(cfg, store, registry)
    return Copilot(cfg, store, registry, manager)


def calls_once(name, args, seen=None):
    """A model that asks for one function, then answers in plain text."""
    state = {'n': 0}

    async def fake(**kw):
        if seen is not None:
            seen.append(kw)
        state['n'] += 1
        if state['n'] == 1:
            return {'choices': [{'message': {'content': '', 'tool_calls': [
                {'type': 'function', 'id': 'c1', 'function': {'name': name, 'arguments': json.dumps(args)}}]}}]}
        return {'choices': [{'message': {'content': 'Done.', 'tool_calls': []}}]}
    return ModelGateway(completion=fake)


class FakeQuests:
    available = True

    async def board(self, owner, show_all=False, closed=False, query=''):
        return {'programs': [{'handle': 'acme', 'name': 'Acme', 'score': 81.2, 'automation': 'restricted', 'max_sev': 'critical'}],
                'accepted': {}}

    @staticmethod
    def handle(h):
        return h


async def test_propose_accept_quest_prepares_a_card_and_accepts_nothing(copilot, engagement, cfg, store, tmp_path):
    cfg.h1_cli = str(fake_h1(tmp_path, automation='restricted'))
    copilot.quests = Quests(cfg, store, copilot.jobs)
    copilot.gateway = calls_once('propose_accept_quest', {'handle': 'example', 'reason': 'You asked for Example Corp'})
    before = store.list('engagement', OWNER)
    r = await copilot.chat(OWNER, ChatSpec(engagement_id=engagement['id'], message='accept the example program'))
    (a,) = r['actions']
    assert a['kind'] == 'accept_quest' and a['handle'] == 'example' and a['automation'] == 'restricted'
    assert '*.example.com' in a['include'] and 'status.example.com' in a['exclude']
    assert 'Nothing is accepted until you press Accept' in r['answer']
    assert store.list('engagement', OWNER) == before            # still only the operator's click accepts


async def test_quest_actions_need_scheme_mode_but_lore_can_search(copilot, engagement):
    copilot.quests = FakeQuests()
    seen = []
    copilot.gateway = calls_once('find_quests', {'query': 'acme'}, seen)
    r = await copilot.chat(OWNER, ChatSpec(engagement_id=engagement['id'], message='find acme', mode='tutor'))
    names = {t['function']['name'] for t in seen[0]['tools']}
    assert 'find_quests' in names and 'propose_accept_quest' not in names and 'propose_quest_report' not in names
    tool_reply = json.loads(seen[1]['messages'][-1]['content'])
    assert tool_reply['programs'][0]['handle'] == 'acme' and tool_reply['programs'][0]['automation'] == 'restricted'
    assert r['actions'] == []
    copilot.gateway = calls_once('propose_accept_quest', {'handle': 'acme', 'reason': 'x'})
    r = await copilot.chat(OWNER, ChatSpec(engagement_id=engagement['id'], message='accept acme', mode='tutor'))
    assert r['actions'] == [] and 'explanation-only' in r['answer']


async def test_report_draft_opens_unsaved_with_this_quests_battles_only(copilot, store):
    copilot.quests = FakeQuests()
    eng = store.put('engagement', OWNER, {'name': 'Quest · Acme', 'include': ['*.acme.test'], 'exclude': [], 'notes': '',
                                          'quest': {'handle': 'acme', 'automation': 'allowed'}})
    other = store.put('engagement', OWNER, {'name': 'Lab', 'include': ['127.0.0.1'], 'exclude': [], 'notes': ''})
    mine = store.put('job', OWNER, {'engagement_id': eng['id'], 'tool': 'curl', 'command': 'curl https://api.acme.test', 'status': 'succeeded'})
    theirs = store.put('job', OWNER, {'engagement_id': other['id'], 'tool': 'curl', 'command': 'curl http://127.0.0.1', 'status': 'succeeded'})
    spec = {'title': 'IDOR in /v2/orders', 'asset': 'api.acme.test', 'severity': 'high',
            'notes': 'Order 1002 readable from account B', 'job_ids': [mine['id']]}
    seen = []
    copilot.gateway = calls_once('propose_quest_report', spec, seen)
    r = await copilot.chat(OWNER, ChatSpec(engagement_id=eng['id'], message='write up the IDOR'))
    (a,) = r['actions']
    assert a['kind'] == 'draft_report' and a['handle'] == 'acme' and a['job_ids'] == [mine['id']]
    assert 'Nothing is saved or submitted' in r['answer']
    ctx = seen[0]['messages'][1]['content']
    assert mine['id'] in ctx and theirs['id'] not in ctx and '"handle": "acme"' in ctx   # recent_battles + quest context
    copilot.gateway = calls_once('propose_quest_report', {**spec, 'job_ids': [theirs['id']]})
    r = await copilot.chat(OWNER, ChatSpec(engagement_id=eng['id'], message='use the lab battle'))
    assert r['actions'] == [] and 'is not part of this quest' in r['answer']


async def test_report_draft_needs_a_quest_contract(copilot, engagement):
    copilot.quests = FakeQuests()
    copilot.gateway = calls_once('propose_quest_report', {'title': 't', 'asset': 'a', 'severity': 'low', 'notes': 'n', 'job_ids': []})
    r = await copilot.chat(OWNER, ChatSpec(engagement_id=engagement['id'], message='write a report'))
    assert r['actions'] == [] and 'not a bounty quest' in r['answer']


async def test_quest_functions_fail_closed_without_the_toolkit(copilot, engagement):
    copilot.gateway = calls_once('find_quests', {'query': 'acme'})
    r = await copilot.chat(OWNER, ChatSpec(engagement_id=engagement['id'], message='find acme'))
    assert r['actions'] == [] and 'Quest Board' in r['answer']
