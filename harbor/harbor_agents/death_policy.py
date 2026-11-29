"""Shared task death policy and privileged container commands; no daemon required.

The same watch ends a run when the map's own failure condition fires (stop_reason map_failed): units reached after
the failure would not count anyway (settings v1: score = points at the failure tick); and when every unit is passed
(report done, stop_reason completed): the score cannot change any more.
"""
import inspect

def resolve_limit(report, baseline, override=None, mainline_limit=200):
    if override is not None:
        return override
    task_limit = baseline.get("mainline", {}).get("death_limit")
    if task_limit is not None:
        if type(task_limit) is not int or task_limit < 0:
            raise ValueError("Task death_limit must be a nonnegative integer")
        return task_limit
    setting = baseline.get("mainline", {}).get("setting", report.get("setting"))
    is_mainline = str(report.get("spec", "")).startswith("mc-mainline-")
    return mainline_limit if is_mainline and setting == "long_horizon" else 50


# Execute inside the game service. Authentication never leaves that container.
CHECK = inspect.getsource(resolve_limit) + r'''
import json,sys,urllib.request
from pathlib import Path
private=Path('/run/livecraft-host')
override=json.loads(sys.argv[1]);mainline_limit=int(sys.argv[2])
def request(path,body=None):
    req=urllib.request.Request('http://127.0.0.1:8766'+path,data=body,headers={'Authorization':'Bearer '+(private/'token').read_text().strip(),'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=120) as response:return json.load(response)
report=request('/evaluation')
baseline=json.loads((private/'baseline.json').read_text())
limit=resolve_limit(report,baseline,override,mainline_limit)
marker=private/'termination.json'
if marker.exists():
    print(marker.read_text())
elif report.get('final') or (report.get('failed_tick') is None and not report.get('done') and (limit==0 or report.get('deaths',0)<limit)):
    print(json.dumps({'triggered':False,'deaths':report.get('deaths',0),'death_limit':limit}))
else:
    baseline=json.loads((private/'baseline.json').read_text())
    if 'code_tools' in baseline.get('runtime',{}):
        report=request('/finish',b'{}')
    else:
        request('/pause',b'{}')
        report=request('/evaluation/finish',b'{}')
    (private/'termination-evaluation.json').write_text(json.dumps(report,indent=2))
    data={'triggered':True,'stop_reason':'map_failed' if report.get('failed_tick') is not None else 'completed' if report.get('done') else 'death_limit','death_limit':limit,'deaths':report['deaths'],'ticks':report['ticks'],'score':report['score'],'passed':report['passed'],'total':report['total']}
    marker.write_text(json.dumps(data,indent=2))
    print(json.dumps(data))
'''
STOP = r'''
import os,signal,json,sys
from pathlib import Path
stopped=[]
for p in Path('/proc').iterdir():
    if not p.name.isdigit() or int(p.name)==os.getpid():continue
    try:
        argv=(p/'cmdline').read_bytes().split(b'\0')
        if Path(os.fsdecode(argv[0])).name not in ('claude','codex'):continue
        os.kill(int(p.name),int(sys.argv[1]));stopped.append(int(p.name))
    except (FileNotFoundError,ProcessLookupError,PermissionError):pass
print(json.dumps({'signalled_pids':stopped}))
'''
