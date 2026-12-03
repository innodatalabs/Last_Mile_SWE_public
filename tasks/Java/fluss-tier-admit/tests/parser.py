#!/usr/bin/env python3
"""Reads the run script's output and writes {"tests": [{"name", "status"}]}.

Usage: parser.py <stdout.log> <stderr.log> <output.json>

Only the TESTCASE lines matter; they come from surefire's XML reports, not from console output,
because surefire prints nothing per test for a passing run. A name seen more than once is FAILED if
any occurrence failed.
"""
import json
import re
import sys


def main():
    stdout_path, stderr_path, out_path = sys.argv[1:4]
    text = ""
    for p in (stdout_path, stderr_path):
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                text += fh.read() + "\n"
        except OSError:
            pass
    status = {}
    for name, verdict in re.findall(r"^TESTCASE (\S+) (PASSED|FAILED)\s*$", text, re.M):
        if status.get(name) != "FAILED":
            status[name] = verdict
    tests = [{"name": n, "status": status[n]} for n in sorted(status)]
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"tests": tests}, fh, indent=1)
    failed = sum(1 for t in tests if t["status"] == "FAILED")
    print("parsed %d tests, %d failed" % (len(tests), failed))


if __name__ == "__main__":
    main()
