# Maintenance change set

## Bugs fixed

- CSV export raised `KeyError` for accepted notice IDs such as `" ID "`: preserve exact IDs in the notice lookup so distinct IDs retain the correct source and evidence.
- A trip ID containing `first-stop` incorrectly made an origin-window check insufficient when only interior stop timings were missing: inspect structured departure evidence instead of matching diagnostic text.
- A corrupt BZIP2-compressed GTFS member leaked `OSError` from `inspect_feed()` and `audit()`: normalize the decompression failure to the documented `ValueError` input error.

Each bug has a regression test. Additional cases retain insufficient results for genuinely missing origin departures and incomplete reference-day evidence.

## Small feature

`audit --summary` prints one line to stderr after a successful report export:

```text
Summary: 8 rows; match=3; mismatch=2; insufficient=1; outside=2
```

The option works with JSON, CSV and HTML, stdout or `--out`, and `--fail-on-findings`. It includes zero counts and preserves report bytes and existing exit codes. Failed validation or output creation does not produce a success summary. Four CLI tests cover these behaviors.

## Documentation and contributor checks

- Refreshed the English README, added its Chinese summary, and synchronized the Chinese README. Existing image and link targets remain present.
- Added pinned contributor-only Ruff and pytest requirements, Python 3.10-targeted correctness linting, and pytest configuration that also supports bare `pytest` from the repository root.
- Added Ruff and pytest to the existing CI matrix while retaining unittest, packaging, build and installed-entry-point checks, both jobs, action references, and push/pull-request triggers.
- Added `npm test` as an alias for the existing browser workbench check. Node dependencies and the lockfile are unchanged.
- Removed two unused imports from the packaging smoke script for lint compliance.

No runtime dependencies, report schema changes, source-file deletions, or binary edits are included.

## Local verification

Contributor setup (pre-stage these dependencies for an offline machine):

```sh
python -m pip install -r requirements-dev.txt
npm ci --ignore-scripts
```

Checks from the repository root:

```sh
python -m ruff check .
python -m pytest
python -m unittest discover -s tests -v
npm test
python tools/package_smoke.py
python tools/build.py
```

The browser check requires Chrome; set `CHROME_PATH` to an existing browser executable if necessary. The opt-in external-feed test reads a local hash-pinned file only when `HOLIDAYDESK_UP_EXPRESS_ZIP` is set.

### Validation receipt

- Python 3.12: unittest discovered 40 tests; 39 passed and the existing opt-in external-feed test was skipped.
- Package smoke: byte-identical repeated builds and out-of-tree zipapp CLI/static assets passed.
- Wheel build, offline installation and installed CLI outside the checkout passed, including the new summary option.
- All JSON, CSV and HTML reports for the three bundled example feeds are byte-identical to the supplied baseline when `--summary` is omitted.
- Python compilation, JavaScript syntax checks and `npm ci --ignore-scripts` passed.
- Ruff and pytest were not run: installing the pinned development tools was blocked by automatic approval review under the offline constraint.
- The browser workbench check could not launch: this environment has a Chromium wrapper but no browser executable. The existing CI Chrome configuration is retained.
