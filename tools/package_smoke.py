"""Run the built zipapp OUTSIDE the checkout; verify demos, resources and byte repeatability."""
import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
from threading import Thread
from urllib.request import urlopen
ROOT=Path(__file__).resolve().parents[1]

def run(*a,cwd):
    return subprocess.run([sys.executable,*map(str,a)],cwd=cwd,check=True,capture_output=True).stdout

with tempfile.TemporaryDirectory() as t:
    t=Path(t)
    for name in ('a','b'):run(ROOT/'tools/build.py','--out',t/name,cwd=t)
    assert {f.name:f.read_bytes() for f in (t/'a').iterdir()}=={f.name:f.read_bytes() for f in (t/'b').iterdir()}
    app=next((t/'a').glob('*.pyz'))
    run(app,'demo','case',cwd=t)
    result=json.loads(run(app,'audit','case/demo.zip','case/demo-notices.json',cwd=t))
    assert len(result['rows'])==8
    p=subprocess.Popen([sys.executable,str(app),'serve','--port','0'],cwd=t,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    try:
        url=p.stdout.readline().decode().split('http://')[-1].strip()
        base='http://'+url
        for path,needle in [('',b'Holiday Service Desk'),('static/app.js',b'/api/'),('static/app.css',b'{'),('static/mark.svg',b'<svg'),('api/demo',b'feed_base64')]:
            assert needle in urlopen(base+path,timeout=8).read(),path
    finally:
        p.terminate();p.wait(timeout=10)
    print('Byte-identical rebuild and out-of-tree zipapp CLI + static assets OK')
