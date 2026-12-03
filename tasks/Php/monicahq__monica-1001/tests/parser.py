#!/usr/bin/env python3
"""Turn this task's PHPUnit output into Harbor's per-test pass/fail list.

    python3 parser.py <stdout.log> <stderr.log> <output.json>

NEWLY AUTHORED for the Harbor conversion: the source task package shipped no parser.py,
and the conversion kit's templates do not include one. Nothing here is "preserved
parser behaviour" -- there was no parser to preserve. The identifier format it emits is
not invented either: it is read back from the frozen fail_to_pass.json /
pass_to_pass.json, which were themselves produced from PHPUnit JUnit logs.

Emits {"tests": [{"name": "<Class>::<name>", "status": "PASSED"|"FAILED"|"SKIPPED"}]}.

Why JUnit XML rather than the console log
-----------------------------------------
The graded identifiers are exactly PHPUnit's JUnit `class` attribute joined to its `name`
attribute by "::", including the ` with data set "..."` suffix. Most of this repository's
integration tests are data-set rows of that kind, and PHPUnit's console output does not
print them for passing tests at all -- only failures are named. Scraping stdout could
therefore never confirm a passing data-set row, and every one of them would read as
missing, which grade.py's regression gate scores 0.0.

run_script.sh writes the log to /tmp/junit.xml. The stdout/stderr paths Harbor passes are
still read, but only to explain an empty result: if the suite never ran, saying so is more
useful than emitting an empty list that looks like a total wipeout.
"""

from __future__ import annotations

import json
import os
import sys
import xml.etree.ElementTree as ET

# Only the report this run wrote. run_script.sh deletes it before running the suite, so a
# report left behind by an earlier run can never be read as the current result.
JUNIT_CANDIDATES = (
    "/tmp/junit.xml",
)


def find_junit() -> str | None:
    for path in JUNIT_CANDIDATES:
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path

    return None


def parse_junit(path: str) -> list[dict]:
    """One record per <testcase>, named exactly as the frozen identifier lists are."""
    tests: list[dict] = []
    seen: set[str] = set()

    root = ET.parse(path).getroot()
    for case in root.iter("testcase"):
        # PHPUnit writes `class`; some versions write `classname`. Accept both so a
        # PHPUnit upgrade inside the image cannot silently empty the result.
        class_name = case.get("class") or case.get("classname") or ""
        name = case.get("name") or ""
        if not name:
            continue

        identifier = f"{class_name}::{name}" if class_name else name

        # A duplicate id would let one outcome overwrite another. PHPUnit does not
        # normally emit duplicates, but if it ever does, the worse outcome must win:
        # a test that both passed and failed has not passed.
        if case.find("failure") is not None or case.find("error") is not None:
            status = "FAILED"
        elif case.find("skipped") is not None:
            status = "SKIPPED"
        else:
            status = "PASSED"

        if identifier in seen:
            for record in tests:
                if record["name"] == identifier and record["status"] == "PASSED":
                    record["status"] = status
            continue

        seen.add(identifier)
        tests.append({"name": identifier, "status": status})

    return tests


def main() -> int:
    stdout_log = sys.argv[1] if len(sys.argv) > 1 else ""
    stderr_log = sys.argv[2] if len(sys.argv) > 2 else ""
    out_path = sys.argv[3] if len(sys.argv) > 3 else "output.json"

    junit = find_junit()
    tests: list[dict] = []
    note = ""

    if junit is None:
        tail = ""
        for log in (stderr_log, stdout_log):
            if log and os.path.isfile(log):
                with open(log, encoding="utf-8", errors="replace") as handle:
                    tail = handle.read()[-2000:]
                if tail.strip():
                    break
        note = (
            "no JUnit log found at any of " + ", ".join(JUNIT_CANDIDATES)
            + "; the suite probably never ran. Last output:\n" + tail
        )
        print(note, file=sys.stderr)
    else:
        tests = parse_junit(junit)
        note = f"parsed {len(tests)} testcase(s) from {junit}"
        print(note, file=sys.stderr)

    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump({"tests": tests, "note": note}, handle, indent=1)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
