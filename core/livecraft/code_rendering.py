"""Code spectator rendering configuration, independent of game simulation timing."""
import os
import subprocess


def code_rendering_settings():
    """auto (default): EGL on the GPU when nvidia-smi sees it, else software (CPU); egl: GPU or fail; software: CPU."""
    gl = os.environ.get('LIVECRAFT_CODE_VIDEO_GL', 'auto')
    if gl not in ('auto', 'egl', 'software'):
        raise ValueError('LIVECRAFT_CODE_VIDEO_GL must be auto, egl or software')
    gpu = int(os.environ.get('LIVECRAFT_CODE_VIDEO_GPU', '0'))
    if gpu < 0:
        raise ValueError('LIVECRAFT_CODE_VIDEO_GPU must be nonnegative')
    if gl != 'software':
        try:
            subprocess.run(['nvidia-smi', '-i', str(gpu), '--query-gpu=index', '--format=csv,noheader'],
                           check=True, capture_output=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            if gl == 'egl':
                raise RuntimeError(f'GPU {gpu} unavailable for explicitly requested EGL rendering')
            return {'gl': 'software', 'gpu': gpu, 'fallback': None}
        # auto: the GPU is visible, but EGL can still fail in the client; the recorder then switches to software
        return {'gl': 'egl', 'gpu': gpu, 'fallback': 'software' if gl == 'auto' else None}
    return {'gl': 'software', 'gpu': gpu, 'fallback': None}
