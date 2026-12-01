"""Create two byte-reproducible, offline Python distributions with no build dependencies."""
import argparse
import base64
import csv
import hashlib
import io
from pathlib import Path
import zipfile
import re

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT/"holidaydesk"/"__init__.py").read_text(encoding="utf-8")).group(1)
NAME = "holiday_service_desk"
DIST = f"{NAME}-{VERSION}.dist-info"


def archive(path, entries):
    with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_STORED) as z:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo(name, date_time=(2020,1,1,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info,data)


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    pkg = {}
    members = ['holidaydesk/__init__.py', 'holidaydesk/__main__.py', 'holidaydesk/data/DATA-NOTICES.md', 'holidaydesk/data/LICENSE-Apache-2.0.txt', 'holidaydesk/data/build_fixtures.py', 'holidaydesk/data/dates-only-notices.json', 'holidaydesk/data/dates-only.zip', 'holidaydesk/data/demo-notices.json', 'holidaydesk/data/demo.zip', 'holidaydesk/data/exercise-bulletins.md', 'holidaydesk/data/standard-notices.json', 'holidaydesk/data/standard-sample.zip', 'holidaydesk/engine.py', 'holidaydesk/reporting.py', 'holidaydesk/server.py', 'holidaydesk/static/app.css', 'holidaydesk/static/app.js', 'holidaydesk/static/index.html', 'holidaydesk/static/mark.svg']
    for name in members:
        f = ROOT/name
        blob = f.read_bytes()
        pkg[name] = blob if f.suffix == '.zip' else blob.replace(b'\r\n', b'\n')
    license = (ROOT/"LICENSE").read_bytes().replace(b"\r\n", b"\n")
    pyz = out/f"holiday-service-desk-{VERSION}.pyz"
    archive(pyz,{**pkg,"LICENSE":license,"__main__.py":b"from holidaydesk.__main__ import cli\nraise SystemExit(cli())\n"})
    whl = out/f"{NAME}-{VERSION}-py3-none-any.whl"
    wheel = {**pkg,f"{DIST}/LICENSE":license,
        f"{DIST}/METADATA":(f"Metadata-Version: 2.1\nName: holiday-service-desk\nVersion: {VERSION}\nSummary: Offline operator review of holiday notices against GTFS schedules\nLicense: MIT\nRequires-Python: >=3.10\n").encode(),
        f"{DIST}/WHEEL":b"Wheel-Version: 1.0\nGenerator: holidaydesk deterministic build\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        f"{DIST}/entry_points.txt":b"[console_scripts]\nholidaydesk = holidaydesk.__main__:cli\n"}
    rec = io.StringIO(newline="")
    wr = csv.writer(rec,lineterminator="\n")
    for name,b in sorted(wheel.items()):
        wr.writerow((name,"sha256="+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).decode().rstrip("="),len(b)))
    wr.writerow((f"{DIST}/RECORD","",""))
    archive(whl,{**wheel,f"{DIST}/RECORD":rec.getvalue().encode()})
    checks = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in (pyz,whl))
    (out/"SHA256SUMS.txt").write_bytes(checks.encode())
    print(checks,end="")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=ROOT/"dist")
    build(p.parse_args().out)
