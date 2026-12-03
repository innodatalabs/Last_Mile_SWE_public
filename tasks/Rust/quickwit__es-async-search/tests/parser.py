#!/usr/bin/env python3
"""Turn cargo test output into Harbor's per-test pass/fail list.

Usage: parser.py <stdout.log> <stderr.log> <out.json>
Emits {"tests": [{"name": "<suite>::<test>", "status": "PASSED"|"FAILED"|"SKIPPED"}, ...]}.

Names are qualified with the suite that produced them, because cargo prints bare names per
test binary and different suites reuse names.

The server these tests spawn writes a banner to the same stream, so cargo's
"test NAME ... ok" can be split by unrelated output. The outcome is therefore looked for after a
test's header and before the next test's header, which is unambiguous because the suites run
with --test-threads=1. Only cargo's own result record counts: the token must be
the whole of what follows the header's "... " on that line, or stand on a line of its own. A
word such as "ok" at the start of, or inside, interleaved log output is not a result.
"""
import json
import re
import sys

SUITE = re.compile(r"^===HARBOR_SUITE===\s+(\S+)\s*$", re.M)
HEADER = re.compile(r"^test\s+(?P<name>.+?)\s+\.\.\.[ \t]*", re.M)
# "ok" and "FAILED" must be the whole record. Only "ignored" may carry a reason after a comma,
# which is how cargo prints `#[ignore = "..."]`.
OUTCOME = re.compile(r"(?:\A|^[ \t]*)(?:(ok|FAILED)|(ignored)(?:,[^\n]*)?)[ \t]*$", re.M)
STATUS = {"ok": "PASSED", "FAILED": "FAILED", "ignored": "SKIPPED"}


def read(path):
    try:
        with open(path, "r", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def main():
    stdout_path, stderr_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    text = read(stdout_path) + "\n" + read(stderr_path)

    # Split the stream into (suite, body) regions.
    marks = [(m.start(), m.group(1)) for m in SUITE.finditer(text)]
    regions = []
    for i, (pos, suite) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        regions.append((suite, text[pos:end]))
    if not regions:
        regions = [("unknown", text)]

    tests, seen = [], set()
    for suite, body in regions:
        headers = list(HEADER.finditer(body))
        for i, h in enumerate(headers):
            stop = headers[i + 1].start() if i + 1 < len(headers) else len(body)
            window = body[h.end():stop]
            m = OUTCOME.search(window)
            if not m:
                continue
            name = f"{suite}::{h.group('name').strip()}"
            if name in seen:
                continue
            seen.add(name)
            tests.append({"name": name, "status": STATUS[m.group(1) or m.group(2)]})

    payload = {"tests": tests}
    if "HARBOR_ENVIRONMENT_ERROR" in text:
        payload["environment_error"] = (
            "io_uring blocked by the container seccomp profile; the server could not start"
        )
    with open(out_path, "w") as fh:
        json.dump(payload, fh, indent=1)


if __name__ == "__main__":
    main()
