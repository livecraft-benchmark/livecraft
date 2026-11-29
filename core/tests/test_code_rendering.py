import importlib.util
from pathlib import Path
from unittest.mock import patch
import pytest

p=Path(__file__).resolve().parents[1]/'livecraft/code_rendering.py'
spec=importlib.util.spec_from_file_location('code_rendering',p)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

@pytest.mark.parametrize('mode,available,expected,fallback',[('software',False,'software',None),('auto',False,'software',None),('auto',True,'egl','software'),('egl',True,'egl',None)])
def test_choice(mode,available,expected,fallback):
 with patch.dict(m.os.environ,{'LIVECRAFT_CODE_VIDEO_GL':mode,'LIVECRAFT_CODE_VIDEO_GPU':'2'}),patch.object(m.subprocess,'run',side_effect=None if available else FileNotFoundError) as call:
  assert m.code_rendering_settings()=={'gl':expected,'gpu':2,'fallback':fallback}
  if mode=='software':call.assert_not_called()
  else:assert call.call_args.args[0][2]=='2'

def test_explicit_gpu_failure_is_visible():
 with patch.dict(m.os.environ,{'LIVECRAFT_CODE_VIDEO_GL':'egl','LIVECRAFT_CODE_VIDEO_GPU':'0'}),patch.object(m.subprocess,'run',side_effect=FileNotFoundError):
  with pytest.raises(RuntimeError,match='unavailable'):m.code_rendering_settings()

@pytest.mark.parametrize('env',[{'LIVECRAFT_CODE_VIDEO_GL':'invalid'},{'LIVECRAFT_CODE_VIDEO_GPU':'-1'},{'LIVECRAFT_CODE_VIDEO_GPU':'x'}])
def test_invalid_configuration(env):
 with patch.dict(m.os.environ,env,clear=True),pytest.raises(ValueError):m.code_rendering_settings()

def test_default_uses_gpu_zero():
 with patch.dict(m.os.environ,{},clear=True),patch.object(m.subprocess,'run') as call:
  assert m.code_rendering_settings()=={'gl':'egl','gpu':0,'fallback':'software'}
  call.assert_called_once()

def test_default_falls_back_to_cpu_without_gpu():
 with patch.dict(m.os.environ,{},clear=True),patch.object(m.subprocess,'run',side_effect=FileNotFoundError):
  assert m.code_rendering_settings()=={'gl':'software','gpu':0,'fallback':None}
