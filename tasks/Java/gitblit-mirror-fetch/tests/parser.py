#!/usr/bin/env python3
"""Turn surefire XML reports into a test-id -> status map.

Test ids are `fully.qualified.Class#method`. Status is PASSED, FAILED (failure or error) or SKIPPED.

usage: parser.py <surefire-reports dir> <out.json>
"""
import glob
import json
import os
import sys
import xml.etree.ElementTree as ET


def parse(report_dir):
    results = {}
    for path in sorted(glob.glob(os.path.join(report_dir, "TEST-*.xml"))):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        for case in root.iter("testcase"):
            cls = case.get("classname") or root.get("name") or "?"
            name = case.get("name") or "?"
            test_id = "%s#%s" % (cls, name)
            if case.find("failure") is not None or case.find("error") is not None:
                status = "FAILED"
            elif case.find("skipped") is not None:
                status = "SKIPPED"
            else:
                status = "PASSED"
            # a test reported twice counts as failed if either run failed
            if results.get(test_id) != "FAILED":
                results[test_id] = status
    return results


def main():
    report_dir, out = sys.argv[1], sys.argv[2]
    results = parse(report_dir)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=1, sort_keys=True)
    print("parser: %d test results from %s" % (len(results), report_dir))


if __name__ == "__main__":
    main()
