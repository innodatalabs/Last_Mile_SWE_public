#!/usr/bin/env python3
"""Turn pytest -rA output into {"tests":[{"name":..., "status":"PASSED"|"FAILED"}]}.
Called as: parser.py <stdout.log> <stderr.log> <output.json>
Test name convention for this dataset: the pytest node id, e.g.
taskflow/tests/unit/salvage/test_pick_up.py::test_a_series_with_nothing_left_is_closed_on_pick_up
"""
import json, re, sys

so, se, out = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(so, errors="replace").read() + "\n" + open(se, errors="replace").read()

tests = []
seen = set()
# pytest -rA short summary lines: "PASSED tests/test_x.py::test_y"
for m in re.finditer(r'^(PASSED|FAILED|ERROR|SKIPPED)\s+(\S+)', text, re.M):
    status, name = m.group(1), m.group(2)
    if name in seen:
        continue
    seen.add(name)
    tests.append({"name": name, "status": "PASSED" if status == "PASSED" else "FAILED"})

json.dump({"tests": tests}, open(out, "w"), indent=1)
print(f"parsed {len(tests)} tests")
