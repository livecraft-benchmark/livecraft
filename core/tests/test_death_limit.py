"""The death / map-failure / completion policy (harbor_agents/death_policy.py) that the agents' death watch runs."""
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'harbor'))
from harbor_agents import death_policy as guard


def test_default_and_override_limits():
    assert guard.resolve_limit({'spec':'scene'}, {}) == 50
    assert guard.resolve_limit({'spec':'mc-mainline-v3'}, {}) == 50
    assert guard.resolve_limit({'spec':'mc-mainline-v3'}, {'mainline':{'setting':'stage','stage':'H'}}) == 50
    assert guard.resolve_limit({'spec':'mc-mainline-v3'}, {'mainline':{'setting':'long_horizon'}}) == 200
    assert guard.resolve_limit({'spec':'mc-mainline-v3','setting':'long_horizon'}, {}) == 200
    assert guard.resolve_limit({'spec':'mc-mainline-v3'}, {'mainline':{'death_limit':75}}) == 75
    assert guard.resolve_limit({'spec':'mc-mainline-v3'}, {}, 0) == 0
    assert guard.resolve_limit({'spec':'mc-mainline-v3'}, {'mainline':{'death_limit':75}}, 50) == 50

@pytest.mark.parametrize("spec,setting,deaths,triggered",[("scene","stage",49,False),("scene","stage",50,True),("mc-mainline-v3","stage",49,False),("mc-mainline-v3","stage",50,True),("mc-mainline-v3","long_horizon",199,False),("mc-mainline-v3","long_horizon",200,True)])
@pytest.mark.parametrize("code",[False,True])
def test_live_control_thresholds_and_visual_pause_order(tmp_path,capsys,spec,setting,deaths,triggered,code):
    (tmp_path/'token').write_text('test-token')
    (tmp_path/'baseline.json').write_text(json.dumps({'runtime':{'code_tools':'limited'} if code else {},'mainline':{'setting':setting}}))
    paths=[]
    report={'spec':spec,'deaths':deaths,'ticks':100,'score':0.5,'passed':1,'total':2}
    def open_request(req,**kwargs):
        paths.append(req.full_url.removeprefix('http://127.0.0.1:8766'))
        return io.BytesIO(json.dumps(report).encode())
    with patch('sys.argv',['check','null','200']),patch('urllib.request.urlopen',open_request):
        exec(guard.CHECK.replace('/run/livecraft-host',str(tmp_path)),{})
    result=json.loads(capsys.readouterr().out)
    assert result['triggered']==triggered
    assert paths==(['/evaluation','/finish'] if code else ['/evaluation','/pause','/evaluation/finish']) if triggered else paths==['/evaluation']
    assert (tmp_path/'termination.json').exists()==triggered


@pytest.mark.parametrize("failed_tick,final,triggered",[(None,False,False),(240,False,True),(240,True,False)])
def test_map_failure_ends_the_run(tmp_path,capsys,failed_tick,final,triggered):
    (tmp_path/'token').write_text('test-token')
    (tmp_path/'baseline.json').write_text(json.dumps({'runtime':{},'mainline':{'setting':'stage'}}))
    report={'spec':'scene','deaths':1,'ticks':300,'score':0.2,'passed':1,'total':5,'failed_tick':failed_tick,'final':final}
    def open_request(req,**kwargs):
        return io.BytesIO(json.dumps(report).encode())
    with patch('sys.argv',['check','null','200']),patch('urllib.request.urlopen',open_request):
        exec(guard.CHECK.replace('/run/livecraft-host',str(tmp_path)),{})
    result=json.loads(capsys.readouterr().out)
    assert result['triggered']==triggered
    if triggered:
        assert result['stop_reason']=='map_failed'


@pytest.mark.parametrize("done,final,triggered",[(False,False,False),(True,False,True),(True,True,False)])
def test_completed_run_ends(tmp_path,capsys,done,final,triggered):
    (tmp_path/'token').write_text('test-token')
    (tmp_path/'baseline.json').write_text(json.dumps({'runtime':{},'mainline':{'setting':'stage'}}))
    report={'spec':'mc-mainline-v3','deaths':0,'ticks':300,'score':1.0,'passed':5,'total':5,'failed_tick':None,'done':done,'final':final}
    def open_request(req,**kwargs):
        return io.BytesIO(json.dumps(report).encode())
    with patch('sys.argv',['check','null','200']),patch('urllib.request.urlopen',open_request):
        exec(guard.CHECK.replace('/run/livecraft-host',str(tmp_path)),{})
    result=json.loads(capsys.readouterr().out)
    assert result['triggered']==triggered
    if triggered:
        assert result['stop_reason']=='completed'
