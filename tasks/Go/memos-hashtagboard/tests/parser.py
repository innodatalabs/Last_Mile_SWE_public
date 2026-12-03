#!/usr/bin/env python3
"""Turn `go test -v` output into {"tests":[{"name":..., "status":"PASSED"|"FAILED"}]}.
Called as: parser.py <stdout.log> <stderr.log> <output.json>

Test name convention for this dataset: the bare Go test function name, e.g.
TestARestartUnderFewerTries. Subtest lines (name contains "/") are ignored so
that only top-level results are reported, which is what fail_to_pass.json and
pass_to_pass.json list. Names are unique across the graded scopes of this task.
"""
import json
import re
import sys

so, se, out = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(so, errors="replace").read() + "\n" + open(se, errors="replace").read()

tests = []
seen = set()
for m in re.finditer(r"^\s*--- (PASS|FAIL|SKIP): (\S+)", text, re.M):
    status, name = m.group(1), m.group(2)
    if "/" in name:          # a subtest, not a top-level test function
        continue
    if name in seen:
        continue
    seen.add(name)
    tests.append({"name": name, "status": "PASSED" if status == "PASS" else "FAILED"})

json.dump({"tests": tests}, open(out, "w"), indent=1)
print("parsed %d tests" % len(tests))
