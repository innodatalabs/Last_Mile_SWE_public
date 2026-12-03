#!/usr/bin/env python3
"""Parse JUnit XML reports (surefire/phpunit/pytest-junit) -> {tests:[{name,status}]}."""
import glob, json, os, sys, xml.etree.ElementTree as ET
_, so, se, out = sys.argv[:4]
APP = "/app"
tests = []
seen = {}
xmls = []
for pat in ("/logs/verifier/reports/*.xml",
            APP + "/**/target/surefire-reports/TEST-*.xml",
            APP + "/**/target/failsafe-reports/TEST-*.xml"):
    xmls += sorted(glob.glob(pat, recursive=True))
for xp in xmls:
    try: root = ET.parse(xp).getroot()
    except Exception: continue
    for tc in root.iter("testcase"):
        cls = tc.get("classname") or tc.get("class") or ""
        nm = tc.get("name") or ""
        key = (cls, nm)
        status = "PASSED"
        for ch in tc:
            tag = ch.tag.lower()
            if tag in ("failure","error"): status = "FAILED"; break
            if tag == "skipped": status = "SKIPPED"; break
        if key in seen:
            # A test reported more than once is FAILED if any report failed.
            if status == "FAILED": seen[key]["status"] = "FAILED"
            continue
        seen[key] = {"name": (cls + "::" + nm) if cls else nm, "status": status}
        tests.append(seen[key])
json.dump({"tests": tests}, open(out,"w"), indent=2)
