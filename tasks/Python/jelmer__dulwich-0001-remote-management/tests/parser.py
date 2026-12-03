#!/usr/bin/env python3
"""Parse `python -m unittest -v` output into the evaluator's test result format.

Verbose unittest prints `test_name (package.module.Class.test_name) ... ok` when everything
goes well, but the result is not always on the same line:

* a test with a docstring prints the id on one line and `<docstring first line> ... ok` on the next;
* text a test writes to stderr (pack progress, warnings) lands between `...` and the result, so the
  result ends up at the end of a later line, sometimes glued to that text (`counting objects: 4.ok`);
* a failing sub-test prints its own `test_name (id) (param=...) ... FAIL` line.

So this parser remembers the test whose result is still pending and takes the result from the first
following line that ends with one. Output: {"tests": [{"name": <dotted id>, "status": ...}]}.
"""

import json
import re
import sys

stdout_file, stderr_file, out_file = sys.argv[1:4]
text = open(stdout_file, encoding="utf-8", errors="replace").read()
text += "\n" + open(stderr_file, encoding="utf-8", errors="replace").read()

RESULT = r"(ok|FAIL|ERROR|expected failure|unexpected success|skipped(?: '.*?'| \".*?\"| .*)?)"
# `test_x (pkg.mod.Class.test_x)`, optionally followed by a sub-test description and ` ... <rest>`.
HEADER = re.compile(
    r"^\s*(\w+) \(([A-Za-z_][\w.]*)\)(?: \((?P<sub>[^)]*)\))?(?: \.\.\.(?: (?P<rest>.*))?)?$"
)
# A result at the end of a line, either after ` ... ` or glued to whatever came before it.
ENDS_WITH_RESULT = re.compile(r"(?:\.\.\. |(?<![A-Za-z0-9_]))" + RESULT + r"$")

PRECEDENCE = {"FAILED": 2, "SKIPPED": 1, "PASSED": 0}


def status_of(result):
    if result in ("ok", "expected failure"):
        return "PASSED"
    if result.startswith("skipped"):
        return "SKIPPED"
    return "FAILED"  # FAIL, ERROR, unexpected success


results = {}  # name -> status; the worst status seen for the name wins (sub-tests)
order = []
pending = None  # (name, is_subtest)


def record(name, result, is_subtest):
    status = status_of(result)
    if name not in results:
        order.append(name)
        results[name] = status
    elif PRECEDENCE[status] > PRECEDENCE[results[name]]:
        results[name] = status
    elif is_subtest:
        pass  # a passing sub-test says nothing about the test as a whole


for raw in text.splitlines():
    line = raw.rstrip()
    header = HEADER.match(line)
    if header:
        name = header.group(2)
        is_subtest = header.group("sub") is not None
        rest = header.group("rest")
        if not is_subtest:
            pending = (name, False)
        if rest:
            match = ENDS_WITH_RESULT.search(rest)
            if re.fullmatch(RESULT, rest) or match:
                record(name, rest if re.fullmatch(RESULT, rest) else match.group(1), is_subtest)
                if not is_subtest:
                    pending = None
        continue
    if pending is not None:
        match = ENDS_WITH_RESULT.search(line)
        if match:
            record(pending[0], match.group(1), pending[1])
            pending = None

tests = [{"name": name, "status": results[name]} for name in order]
with open(out_file, "w", encoding="utf-8", newline="\n") as fp:
    json.dump({"tests": tests}, fp, indent=2)
