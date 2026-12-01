import base64
import csv
import io
import json
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from holidaydesk.reporting import dossier, export
from holidaydesk.server import make_server, demo

ROOT=Path(__file__).resolve().parents[1]


class ReviewWorkflow(unittest.TestCase):
    def setUp(self):
        sample=demo()
        self.feed=base64.b64decode(sample['feed_base64'])
        self.notices=sample['notices']

    def test_export_preserves_evidence_decisions_and_source(self):
        note=self.notices[0]
        note['source']='<memo> & desk'
        a=dossier(self.feed,self.notices)
        r=a['rows'][0]
        dec={r['id']:dict(state='follow_up',reviewer='Operations',note='=call vendor',audit_id=a['audit_id'])}
        j=json.loads(export(a,dec,'json'))
        self.assertEqual(j['decisions'],dec)
        self.assertEqual(j['rows'],a['rows'])
        h=export(a,dec,'html').decode()
        self.assertIn('&lt;memo&gt; &amp; desk',h)
        self.assertNotIn('<memo>',h)
        rows=list(csv.DictReader(io.StringIO(export(a,dec,'csv').decode('utf-8-sig'))))
        self.assertEqual(rows[0]['note'],"'=call vendor")
        self.assertEqual(json.loads(rows[0]['evidence_json']),r['evidence'])
        self.assertEqual(rows[0]['status'],'mismatch')
        self.notices[-1]['source']='Reissued with a new reference'
        with self.assertRaisesRegex(ValueError,'Stale decision'):
            export(dossier(self.feed,self.notices),dec,'html')

    def test_cli_no_overwrite_and_recovery(self):
        def cli(*args):
            return subprocess.run([sys.executable,'-m','holidaydesk',*map(str,args)],capture_output=True,cwd=ROOT)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'case'
            self.assertEqual(cli('demo',p).returncode,0)
            files={f:hashlib.sha256(f.read_bytes()).hexdigest() for f in p.iterdir()}
            z,n=p/'demo.zip',p/'demo-notices.json'
            self.assertEqual(cli('demo',p).returncode,2)
            self.assertEqual(cli('audit',z,n,'--out',z).returncode,2)
            self.assertEqual(cli('audit',n,n).returncode,2)
            o=p/'receipt.json'
            self.assertEqual(cli('audit',z,n,'--out',o,'--fail-on-findings').returncode,3)
            self.assertEqual(len(json.loads(o.read_bytes())['rows']),8)
            self.assertEqual(files,{f:hashlib.sha256(f.read_bytes()).hexdigest() for f in files})
            self.assertEqual(cli('audit',z,n,'--out',o).returncode,2)

    def test_loopback_guard_and_failed_request_does_not_poison_next(self):
        with make_server(0) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            root=f'http://127.0.0.1:{server.server_port}'
            def post(path,obj,headers=None):
                rq=Request(root+path,data=json.dumps(obj).encode(),headers={'Content-Type':'application/json',**(headers or {})})
                with urlopen(rq,timeout=10) as res:
                    return res.read()
            try:
                sample=json.loads(urlopen(root+'/api/demo',timeout=10).read())
                for bad,code in [({'feed_base64':'!'},400),({'feed_base64':'YWJj'},400)]:
                    with self.assertRaises(HTTPError) as ctx:post('/api/inspect',bad)
                    self.assertEqual(ctx.exception.code,code)
                with self.assertRaises(HTTPError) as ctx:post('/api/audit',sample,{'Origin':'https://external.invalid'})
                self.assertEqual(ctx.exception.code,403)
                a=json.loads(post('/api/audit',sample))
                self.assertEqual(a['feed_sha256'],hashlib.sha256(self.feed).hexdigest())
                result=post('/api/export',{**sample,'format':'csv','decisions':{}})
                self.assertIn(b'calendar_dates_line',result)
            finally:
                server.shutdown();t.join()
