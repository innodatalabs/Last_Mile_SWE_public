#!/usr/bin/env python3
"""Turn the two-phase `cargo test` output of run_script.sh into {"tests":[{"name":..., "status":...}]}.

Called as: parser.py <stdout.log> <stderr.log> <output.json>

Test ids are `<target>::<libtest name>`, where <target> is the test binary cargo announces with `Running ...`
(`lib` for the unit tests of src/lib.rs, the file stem for tests/*.rs) or `doc` for doc-tests. This keeps ids unique
across targets and matches fail_to_pass.json / pass_to_pass.json. Doc-test ids carry no line number. Phase P2P (`### PHASE P2P`) provides the
pre-existing tests, phase F2P (`### PHASE F2P`) the held-out ones (alert_backtest::*). A name reported more than once is
FAILED if any report failed. A test that is never reported (build failure, run cut short) is absent and scored as
not passed by grade.py.
"""
import json
import re
import sys

so, se, out = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(so, errors="replace").read()
RUNNING = re.compile(r"^\s*Running (?:unittests )?(\S+)")
DOC = re.compile(r"^\s*Doc-tests ")
RESULT = re.compile(r"^test (.+?) \.\.\. (ok|FAILED|ignored)\s*$")
LINE = re.compile(r" \(line \d+\)")

phase = None
target = None
status = {}
for line in text.splitlines():
    if line.startswith("### PHASE "):
        phase = line.split()[2]
        target = None
        continue
    m = RUNNING.match(line)
    if m:
        path = m.group(1)
        target = "lib" if path.endswith("src/lib.rs") else path.rsplit("/", 1)[-1].removesuffix(".rs")
        continue
    if DOC.match(line):
        target = "doc"
        continue
    m = RESULT.match(line)
    if not m or phase is None or target is None:
        continue
    name = f"{target}::{m.group(1)}"
    if target == "doc":
        # rustdoc names a doc-test after its line, which moves whenever lines are added above it; drop the line
        # number so the id stays stable (two doc-tests of the same item merge: FAILED if any fails)
        name = LINE.sub("", name)
    if phase == "F2P" and target != "alert_backtest":
        continue
    if phase == "P2P" and target == "alert_backtest":
        continue
    if status.get(name) != "FAILED":
        status[name] = m.group(2)

tests = [{"name": n, "status": "PASSED" if s == "ok" else "FAILED"} for n, s in sorted(status.items())]
json.dump({"tests": tests}, open(out, "w"), indent=1)
print(f"parsed {len(tests)} tests ({sum(t['status'] == 'PASSED' for t in tests)} passed)")
