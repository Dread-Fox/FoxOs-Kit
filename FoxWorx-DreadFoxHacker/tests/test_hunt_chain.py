"""Hunt evidence chains: each tool's output becomes numbered leads, later tools follow them, branches run in parallel,
and leads about the same host from different steps are connected, on the run and on the Treasure Map."""
import json

import pytest

from foxworx import leads
from foxworx.models import RabbitSpec
from foxworx.operation_graph import InvestigationGraph
from foxworx.rabbit import _decision
from foxworx.scope import WHOLE_SCOPE
from tests.test_autonomous_cli import OWNER, action, settle, setup_cli  # noqa: F401  (fixture)

INC, EXC = ['*.acme.test', 'api.acme.test'], ['pay.acme.test']


def test_leads_from_common_tool_output_stay_in_scope():
    found, ignored = leads.extract('subfinder', 'a.acme.test\nb.acme.test\npay.acme.test\nevil.org\nconfig.yaml\n', ['-d', 'acme.test'], INC, EXC)
    assert [f['value'] for f in found] == ['a.acme.test', 'b.acme.test'] and ignored == 2     # excluded + outside
    found, _ = leads.extract('nmap', 'Nmap scan report for b.acme.test\n80/tcp open http\n443/tcp open https\n', [], INC, EXC)
    assert {f['label'] for f in found} >= {'80/tcp open on b.acme.test', '443/tcp open on b.acme.test'}
    found, _ = leads.extract('httpx', 'https://a.acme.test [200] [Admin Login] [nginx]\n', [], INC, EXC)
    assert found[0]['kind'] == 'url' and 'Admin Login' in found[0]['label']
    found, _ = leads.extract('nuclei', '[git-config] [http] [medium] https://a.acme.test/.git/config\n', [], INC, EXC)
    assert found[0]['kind'] == 'template-match' and 'unverified' in found[0]['label'] and found[0]['host'] == 'a.acme.test'
    found, _ = leads.extract('ffuf', 'admin   [Status: 200, Size: 1234, Words: 10, Lines: 5]\n', ['-u', 'https://a.acme.test/FUZZ'], INC, EXC)
    assert found[0]['kind'] == 'path' and found[0]['label'].startswith('/admin → HTTP 200')
    found, _ = leads.extract('curl', 'HTTP/1.1 200 OK\n', ['https://api.acme.test/'], INC, EXC)
    assert found[0]['label'] == 'HTTP 200 reported on api.acme.test'


def test_chain_fields_are_checked():
    call = lambda **a: {'calls': [{'name': 'run_tool', 'arguments': json.dumps({'name': 'curl', 'args': [], 'reason': 'r', **a})}]}
    assert _decision(call(follows=['F1', 'F1', 'F2'], branch='  admin  panel ', background=True))[1] == {
        'name': 'curl', 'args': [], 'reason': 'r', 'follows': ['F1', 'F2'], 'branch': 'admin panel', 'background': True}
    for bad in ({'follows': ['rm -rf']}, {'follows': 'F1'}, {'background': 'yes'}, {'extra': 1}):
        with pytest.raises(ValueError):
            _decision(call(**bad))
    assert _decision({'calls': [{'name': 'wait_for_results', 'arguments': '{}'}]}) == ('wait_for_results', {})


def fixtures(runner, tmp_path, **scripts):
    for name, body in scripts.items():
        path = tmp_path / 'bin' / name
        path.write_text('#!/bin/sh\n' + body + '\n'); path.chmod(0o700)
    runner.jobs.registry.scan()


def acme(store):
    return store.put('engagement', OWNER, {'name': 'Acme', 'include': INC, 'exclude': EXC, 'notes': ''})


def board_of(request):
    return json.loads(request[0][1]['content'].split('\n', 1)[1])['evidence_board']


@pytest.mark.asyncio
async def test_a_lead_feeds_the_next_tool_and_shows_what_was_found(setup_cli, store, tmp_path, cfg):
    runner, _, gateway, _, spec = setup_cli
    fixtures(runner, tmp_path, **{'fixture-subs': 'printf "a.acme.test\\nb.acme.test\\nevil.org\\n"',
                                  'fixture-ports': 'echo "a.acme.test:443"'})
    eng = acme(store)
    gateway.replies = [action('run_tool', name='fixture-subs', args=[], reason='Enumerate subdomains', branch='subdomains'),
                       action('run_tool', name='fixture-ports', args=['a.acme.test'], reason='Probe the new host', follows=['F1']),
                       action('finish_run', status='solved', summary='Mapped a.acme.test', next_steps='Fingerprint 443')]
    run = await settle(runner, runner.start(OWNER, RabbitSpec(**{**spec, 'engagement_id': eng['id'], 'target': WHOLE_SCOPE}))['id'])
    assert run['status'] == 'solved', run
    first, second = run['steps']
    assert first['result'].startswith('found 2 new leads: F1 host a.acme.test, F2 host b.acme.test') and 'ignored 1 out-of-scope' in first['result']
    assert second['follows'] == ['F1'] and second['branch'] == 'subdomains'          # inherits the lead's branch
    assert 'F3 port 443 open on a.acme.test' in second['result']
    f1 = run['findings'][0]
    assert f1['led_to'] == [2] and f1['branch'] == 'subdomains'
    assert 'F1' in board_of(gateway.requests[1])['open_leads']
    later = board_of(gateway.requests[2])
    assert 'F1' not in later['open_leads'] and 'F2' in later['open_leads']
    assert later['connected_evidence'][0]['host'] == 'a.acme.test' and later['connected_evidence'][0]['steps'] == [1, 2]
    graph = InvestigationGraph(store, cfg.state).get(OWNER, eng['id'])
    fid = f"finding:{run['id']}:"
    edges = {(e['source'], e['target'], e['kind']) for e in graph['edges']}
    assert (fid + 'F1', 'job:' + second['job_id'], 'led-to') in edges
    assert ('job:' + first['job_id'], fid + 'F1', 'found') in edges
    assert (fid + 'F1', fid + 'F3', 'connects') in edges
    job2 = next(n for n in graph['nodes'] if n['id'] == 'job:' + second['job_id'])
    assert job2['result'] == second['result'] and job2['follows'] == ['F1']
    assert not any(n['kind'] == 'observation' for n in graph['nodes'])           # leads replace re-parsed observations


@pytest.mark.asyncio
async def test_background_branches_run_at_the_same_time(setup_cli, store, tmp_path):
    runner, _, gateway, _, spec = setup_cli
    fixtures(runner, tmp_path, **{'fixture-slow-a': 'sleep 0.6; echo "a.acme.test:8080"',
                                  'fixture-slow-b': 'sleep 0.6; echo "b.acme.test:8443"'})
    eng = acme(store)
    gateway.replies = [action('run_tool', name='fixture-slow-a', args=[], reason='Branch A', branch='a', background=True),
                       action('run_tool', name='fixture-slow-b', args=[], reason='Branch B', branch='b', background=True),
                       action('wait_for_results'),
                       action('finish_run', status='solved', summary='Both', next_steps='-')]
    run = await settle(runner, runner.start(OWNER, RabbitSpec(**{**spec, 'engagement_id': eng['id'], 'target': WHOLE_SCOPE,
                                                                 'max_minutes': 1}))['id'])
    a, b = run['steps']
    assert a['status'] == b['status'] == 'succeeded' and a['background'] and b['branch'] == 'b'
    ja, jb = store.get('job', a['job_id'], OWNER), store.get('job', b['job_id'], OWNER)
    assert jb['started'] <= ja['ended']                      # (1 s resolution) branch B began before A finished
    assert board_of(gateway.requests[1])['running_branches'][0]['step'] == 1
    assert {f['label'] for f in run['findings']} == {'port 8080 open on a.acme.test', 'port 8443 open on b.acme.test'}
    assert run['status'] == 'solved' and not runner.branch_jobs


def test_dig_status_and_empty_output():
    found, _ = leads.extract('dig', ';; ->>HEADER<<- opcode: QUERY, status: NXDOMAIN, id: 1\n;old.acme.test.\t\tIN\tCNAME\n'
                                    'a.acme.test.\t300\tIN\tCNAME\tthirdparty.example.net.\n', ['old.acme.test'], INC, EXC)
    assert [f['label'] for f in found] == ['old.acme.test CNAME → NXDOMAIN', 'a.acme.test CNAME thirdparty.example.net']
    assert found[1]['host'] == 'a.acme.test'                     # credited to the name it answers for
    assert 'printed nothing' in leads.describe({'status': 'succeeded'}, [], [], 0, '', '')


def test_runs_recorded_before_leads_are_backfilled_from_saved_logs(setup_cli, store, cfg):
    runner, *_ = setup_cli
    eng = acme(store)
    logs = {'subs': 'a.acme.test\nb.acme.test\n', 'probe': 'https://a.acme.test/login [200] [Login]\n'}
    jobs = {}
    for name, text in logs.items():
        job = store.put('job', OWNER, {'engagement_id': eng['id'], 'tool': 'fixture-' + name, 'status': 'succeeded', 'returncode': 0,
                                       'argv': ['/x/fixture-' + name, *(['https://a.acme.test'] if name == 'probe' else ['acme.test'])],
                                       'output_bytes': len(text)})
        folder = cfg.state / 'jobs' / job['id']; folder.mkdir(parents=True, exist_ok=True)
        (folder / 'combined.log').write_text(text)
        jobs[name] = job
    old = store.put('rabbit', OWNER, {'engagement_id': eng['id'], 'objective': 'old run', 'target': '*', 'status': 'blocked',
                                      'steps': [{'number': 1, 'profile': 'advanced', 'tool': 'fixture-subs', 'status': 'succeeded', 'job_id': jobs['subs']['id']},
                                                {'number': 2, 'profile': 'advanced', 'tool': 'fixture-probe', 'status': 'succeeded', 'job_id': jobs['probe']['id']}]})
    (run,) = runner.list(OWNER, eng['id'])
    one, two = run['steps']
    assert one['result'].startswith('found 2 new leads: F1 host a.acme.test') and one['branch'] == 'acme.test'
    assert two['follows'] == ['F1'] and two['inferred_chain'] and 'F3 https://a.acme.test/login' in two['result']
    assert store.get('rabbit', old['id'], OWNER)['leads_version'] == 1          # saved once
    graph = InvestigationGraph(store, cfg.state).get(OWNER, eng['id'])
    assert any(e['kind'] == 'led-to' and e['target'] == 'job:' + jobs['probe']['id'] for e in graph['edges'])


@pytest.mark.asyncio
async def test_continue_a_hunt_carries_its_leads_and_conclusion(setup_cli, store, tmp_path, cfg):
    runner, _, gateway, _, spec = setup_cli
    fixtures(runner, tmp_path, **{'fixture-subs': 'printf "a.acme.test\\nb.acme.test\\n"', 'fixture-ports': 'echo "b.acme.test:443"'})
    eng = acme(store)
    base = {**spec, 'engagement_id': eng['id'], 'target': WHOLE_SCOPE}
    gateway.replies = [action('run_tool', name='fixture-subs', args=[], reason='Enumerate'),
                       action('finish_run', status='blocked', summary='Found two hosts', next_steps='Probe b.acme.test')]
    first = await settle(runner, runner.start(OWNER, RabbitSpec(**base))['id'])
    gateway.replies = [action('run_tool', name='fixture-ports', args=['b.acme.test'], reason='Probe the carried lead', follows=['F2']),
                       action('finish_run', status='solved', summary='443 open', next_steps='-')]
    second = await settle(runner, runner.start(OWNER, RabbitSpec(**base, continue_from=first['id']))['id'])
    state = json.loads(gateway.requests[2][0][1]['content'].split('\n', 1)[1])
    assert state['previous_hunt']['next_steps'] == 'Probe b.acme.test' and 'F2' in state['evidence_board']['open_leads']
    assert second['steps'][0]['follows'] == ['F2'] and 'F3 port 443 open on b.acme.test' in second['steps'][0]['result']
    graph = InvestigationGraph(store, cfg.state).get(OWNER, eng['id'])
    assert any(e['kind'] == 'carried' and e['source'] == f"finding:{first['id']}:F2" for e in graph['edges'])
    other = store.put('engagement', OWNER, {'name': 'Other', 'include': INC, 'exclude': [], 'notes': ''})
    with pytest.raises(Exception):
        runner.start(OWNER, RabbitSpec(**{**base, 'engagement_id': other['id']}, continue_from=first['id']))
