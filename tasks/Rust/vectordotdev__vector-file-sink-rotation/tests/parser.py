#!/usr/bin/env python3
"""Turn run_script.sh output into {"tests":[{"name":..., "status":"PASSED"|"FAILED"}]}.

Called by the kit's tests/grade.py as: parser.py <stdout.log> <stderr.log> <output.json>

Test names are libtest's own names as printed by `cargo test --lib`, e.g.
    sinks::file::rotation_tests::reaching_max_bytes_exactly_does_not_rotate
which is exactly how they are spelled in fail_to_pass.json / pass_to_pass.json.

The status rule is the task 6 verifier's (bundles/verifier_tests/grade.py, the rule used for tasks 4 and 5):
  * main run: a test reported more than once keeps the worst status (FAILED wins);
  * retry runs (run_script.sh re-runs listed tests that FAILED, isolated and serially, up to 2 rounds):
    a test that FAILED in the main run counts as PASSED if it passed in any retry;
  * a test never reported as `ok` (missing: compile failure, ignored, run cut short) is not PASSED.
run_script.sh separates the runs with `### RUN main` / `### RUN retry N` marker lines.
"""
import json
import re
import sys

LINE = re.compile(r'^test (\S+) \.\.\. (ok|FAILED|ignored)\b', re.M)
MARK = re.compile(r'^### RUN (main|retry \d+)', re.M)

so, se, out = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(so, errors='replace').read()

# split stdout into (label, chunk) sections; text before the first marker is setup output
sections, last, label = [], 0, None
for m in MARK.finditer(text):
    if label is not None:
        sections.append((label, text[last:m.start()]))
    label, last = m.group(1), m.end()
if label is not None:
    sections.append((label, text[last:]))

main, retry_ok = {}, set()
for label, chunk in sections:
    for name, st in LINE.findall(chunk):
        if label == 'main':
            if main.get(name) != 'FAILED':
                main[name] = st
        elif st == 'ok':
            retry_ok.add(name)

tests, on_retry = [], []
for name, st in main.items():
    passed = st == 'ok' or (st == 'FAILED' and name in retry_ok)
    if st == 'FAILED' and name in retry_ok:
        on_retry.append(name)
    tests.append({'name': name, 'status': 'PASSED' if passed else 'FAILED'})

json.dump({'tests': tests, 'passed_on_retry': sorted(on_retry)}, open(out, 'w'), indent=1)
print(f"parsed {len(tests)} tests ({sum(t['status'] == 'PASSED' for t in tests)} passed, "
      f"{len(on_retry)} passed on retry)")
