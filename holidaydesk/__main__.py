import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import webbrowser
from collections import Counter
from importlib.resources import files

from . import __version__
from .engine import inspect_feed
from .reporting import dossier, export, FORMATS
from .server import make_server


def read_bounded(path, limit):
    with Path(path).open("rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"Input exceeds {limit // (1024*1024)} MiB: {path}")
    return data


def fresh(path, blob):
    """Publish a complete new artifact without ever replacing an existing file."""
    p = Path(path)
    if p.exists() or p.is_symlink():
        raise ValueError(f"Output already exists: {p}. Choose a new path; nothing was replaced.")
    with tempfile.NamedTemporaryFile(dir=p.parent, prefix=".holiday-", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(blob)
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.link(tmp, p)  # atomic create-if-absent, including against overlapping inputs
    except FileExistsError as e:
        raise ValueError(f"Output already exists: {p}") from e
    finally:
        tmp.unlink(missing_ok=True)


def cli(argv=None):
    p = argparse.ArgumentParser(prog="holidaydesk", description="Compare operator notices with a local GTFS Schedule. No realtime or rider advice.")
    p.add_argument("--version", action="version", version=__version__)
    cmd = p.add_subparsers(dest="cmd")
    s = cmd.add_parser("serve",help="open the offline, loopback-only review desk")
    s.add_argument("--port",type=int,default=8765,help="0 chooses a free local port")
    s.add_argument("--open",action="store_true",help="open in your default browser")
    d = cmd.add_parser("demo",help="extract the original demonstration inputs into a new directory")
    d.add_argument("directory", type=Path)
    i = cmd.add_parser("inspect",help="list routes and coverage as JSON")
    i.add_argument("feed",type=Path)
    a = cmd.add_parser("audit",help="compute an evidence packet for manually entered notices")
    a.add_argument("feed",type=Path)
    a.add_argument("notices",type=Path,help="JSON array of notice objects")
    a.add_argument("--format",choices=FORMATS,default="json")
    a.add_argument("--out",type=Path,help="new file; otherwise writes to stdout")
    a.add_argument("--decisions",type=Path,help="JSON object keyed by row ID (from a matching session)")
    a.add_argument("--fail-on-findings",action="store_true",help="exit 3 when any row does not match")
    a.add_argument("--summary",action="store_true",help="print row and status counts to stderr after a successful export")
    args = p.parse_args(argv)
    try:
        if args.cmd in (None, "serve"):
            port = getattr(args,"port",8765)
            if not 0 <= port <= 65535:
                raise ValueError("Port must be 0–65535.")
            with make_server(port) as server:
                url = f"http://127.0.0.1:{server.server_port}/"
                print(f"Holiday Service Desk: {url}\nCtrl+C to close. No files are uploaded to a remote service.",flush=True)
                if getattr(args, "open", False):
                    webbrowser.open(url)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
            return 0
        if args.cmd == "demo":
            src = files("holidaydesk").joinpath("data")
            names = ["demo.zip","demo-notices.json"]
            blobs = [(name,src.joinpath(name).read_bytes()) for name in names]
            args.directory.mkdir(parents=False,exist_ok=False)
            for name,blob in blobs:
                fresh(args.directory/name,blob)
                print(f"{hashlib.sha256(blob).hexdigest()}  {name}")
            return 0
        feed = read_bounded(args.feed, 48 * 1024 * 1024)
        if args.cmd == "inspect":
            print(json.dumps(inspect_feed(feed),ensure_ascii=True,indent=2))
            return 0
        result = dossier(feed, json.loads(read_bounded(args.notices, 8 * 1024 * 1024)))
        decisions = json.loads(read_bounded(args.decisions, 50 * 1024 * 1024)) if args.decisions else {}
        blob = export(result,decisions,args.format)
        if args.out:
            fresh(args.out,blob)
            print(f"{len(result['rows'])} rows -> {args.out}",file=sys.stderr)
        else:
            sys.stdout.buffer.write(blob)
        if args.summary:
            counts = Counter(row["status"] for row in result["rows"])
            totals = "; ".join(f"{status}={counts[status]}" for status in
                               ("match", "mismatch", "insufficient", "outside"))
            print(f"Summary: {len(result['rows'])} rows; {totals}", file=sys.stderr)
        return 3 if args.fail_on_findings and any(r["status"]!="match" for r in result["rows"]) else 0
    except (OSError, ValueError, TypeError) as e:
        print(f"holidaydesk: {e}",file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(cli())
