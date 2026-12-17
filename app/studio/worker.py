"""Run one pipeline stage inside the network-isolated sandbox.

Reads one JSON request line on stdin: {"job": ..., "run": RUN_DIR, ...}. Prints at most one JSON
line on stdout (the series table for "list"). Never prints file contents or DICOM identifiers;
errors are reported as a fixed class name only, because messages can echo paths or values.
"""
import errno
import json
import os
from pathlib import Path
import socket
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def check_network():
    """Refuse to run unless this process cannot reach any network.

    Linux: a fresh network namespace has only the loopback interface. macOS: the sandbox profile
    denies every socket connect, so even loopback fails with a permission error.
    """
    if sys.platform.startswith('linux'):
        names = {name for _, name in socket.if_nameindex()}
        if names - {'lo'}:
            raise RuntimeError('isolation')
        return
    for kind, target in ((socket.AF_INET, ('127.0.0.1', 1)), (socket.AF_INET6, ('::1', 1))):
        try:
            with socket.socket(kind, socket.SOCK_STREAM) as s:
                s.settimeout(1)
                code = s.connect_ex(target)
        except OSError as exc:
            code = exc.errno
        if code not in (errno.EACCES, errno.EPERM):
            raise RuntimeError('isolation')


def emit(**fields):
    print(json.dumps(fields), flush=True)


def stage(request):
    import intake
    import anatomy_run
    job = request['job']
    run = Path(request['run'])
    if job == 'list':
        rows = [r[0] for r in intake.catalog(Path(request['folder']), request.get('allow_minor', False))]
        emit(rows=rows)
    elif job == 'fixture':
        import fixture
        fixture.make(run / '00-source')
    elif job == 'import':
        out = intake.ingest(Path(request['folder']), run, request['token'], request.get('allow_minor', False))
        emit(notes=out['notes'], slices=out['slices'])
    elif job == 'segment':
        engine = request.get('engine', 'totalseg')
        if engine == 'totalseg':
            import assets
            if not assets.check_models(Path(os.environ['TOTALSEG_WEIGHTS_PATH'])):
                raise RuntimeError('models')
        emit(**anatomy_run.stage_segment(run, engine, request.get('device', 'cpu')))
    elif job in ('refine', 'meshes', 'interior', 'atlas'):
        out = getattr(anatomy_run, 'stage_' + job)(run)
        emit(**{k: v for k, v in out.items() if isinstance(v, (int, float))})
    elif job == 'viewer':
        import anatomy_web
        anatomy_web.main(run)
    else:
        raise ValueError('job')


if __name__ == '__main__':
    os.umask(0o077)
    try:
        if os.environ.get('STUDIO_UNISOLATED') != '1':
            check_network()
        stage(json.loads(sys.stdin.readline()))
    except Exception as exc:  # class name only: messages can carry paths or header values
        print('stage failed: ' + type(exc).__name__ + (': ' + str(exc) if type(exc).__name__ == 'Held' else ''),
              file=sys.stderr)
        sys.exit(2)
