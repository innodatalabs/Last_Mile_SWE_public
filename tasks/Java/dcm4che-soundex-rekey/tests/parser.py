#!/usr/bin/env python3
"""Turn the surefire reports of dcm4che-soundex into {"tests":[{"name":..., "status":...}]}.
Called as: parser.py <stdout.log> <stderr.log> <output.json>

Test name convention for this task: <fully qualified class>.<method>, for example
org.dcm4che3.soundex.FuzzyRekeyJobTest.claimTakesEarliestReadyFirstThenId.
The reports are read from /app/dcm4che-soundex/target/surefire-reports; when the module did
not compile there are none, and the result is an empty list.
"""
import glob
import json
import sys
import xml.etree.ElementTree as ET

out = sys.argv[3]
tests, seen = [], set()
for path in sorted(glob.glob("/app/dcm4che-soundex/target/surefire-reports/TEST-*.xml")):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        continue
    for case in root.iter("testcase"):
        name = "%s.%s" % (case.get("classname"), case.get("name"))
        if name in seen:
            continue
        seen.add(name)
        bad = any(case.find(tag) is not None for tag in ("failure", "error", "skipped"))
        tests.append({"name": name, "status": "FAILED" if bad else "PASSED"})

json.dump({"tests": tests}, open(out, "w"), indent=1)
print("parsed %d tests" % len(tests))
