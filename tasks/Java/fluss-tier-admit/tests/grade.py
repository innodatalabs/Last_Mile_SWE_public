#!/usr/bin/env python3
"""Deterministic verifier for fluss-tier-admit. No model is involved in grading.

1. Removes whatever sits at the paths test_patch.diff writes, then applies it. The held-out tests
   are authoritative: a solver's file at one of those paths must not block or replace them.
2. Runs run_script.sh in /app and parses its TESTCASE lines with parser.py.
3. Writes /logs/verifier/reward.json, reward.txt and grading_details.json.

Reward: 0.0 if any PASS_TO_PASS test does not pass; otherwise 1.0 if every FAIL_TO_PASS test
passes; otherwise the fraction of FAIL_TO_PASS tests that pass.
"""
import json
import os
import re
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
APP = "/app"
OUT = "/logs/verifier"


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as fh:
        return json.load(fh)


def written_paths(diff_text):
    paths = set()
    for line in diff_text.splitlines():
        m = re.match(r"^\+\+\+ b/(.+)$", line)
        if m:
            paths.add(m.group(1).strip())
    return sorted(paths)


def apply_test_patch():
    patch = os.path.join(HERE, "test_patch.diff")
    with open(patch, encoding="utf-8") as fh:
        text = fh.read()
    cleared = []
    for rel in written_paths(text):
        full = os.path.join(APP, rel)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full)
            cleared.append(rel)
        elif os.path.lexists(full):
            os.remove(full)
            cleared.append(rel)
    ok = subprocess.run(["git", "-C", APP, "apply", "--whitespace=nowarn", patch]).returncode == 0
    return {"applied": ok, "cleared": cleared}


def main():
    os.makedirs(OUT, exist_ok=True)
    f2p, p2p = load("fail_to_pass.json"), load("pass_to_pass.json")
    patch_status = apply_test_patch()
    stdout_log = os.path.join(OUT, "stdout.log")
    stderr_log = os.path.join(OUT, "stderr.log")
    parsed = os.path.join(OUT, "output.json")
    with open(stdout_log, "w") as so, open(stderr_log, "w") as se:
        subprocess.run(["bash", os.path.join(HERE, "run_script.sh")], cwd=APP, stdout=so, stderr=se)
    subprocess.run(["python3", os.path.join(HERE, "parser.py"), stdout_log, stderr_log, parsed])
    status = {}
    if os.path.exists(parsed):
        with open(parsed, encoding="utf-8") as fh:
            status = {t["name"]: t["status"] for t in json.load(fh).get("tests", [])}
    f2p_failed = sorted(n for n in f2p if status.get(n) != "PASSED")
    p2p_failed = sorted(n for n in p2p if status.get(n) != "PASSED")
    f2p_passed, p2p_passed = len(f2p) - len(f2p_failed), len(p2p) - len(p2p_failed)
    if p2p_failed:
        reward = 0.0
    elif not f2p_failed:
        reward = 1.0
    else:
        reward = round(f2p_passed / len(f2p), 4) if f2p else 0.0
    details = {
        "reward": reward,
        "resolved": reward == 1.0,
        "f2p_passed": f2p_passed,
        "f2p_total": len(f2p),
        "p2p_passed": p2p_passed,
        "p2p_total": len(p2p),
        "f2p_failed": f2p_failed,
        "p2p_failed": p2p_failed,
        "test_patch": patch_status,
    }
    with open(os.path.join(OUT, "reward.json"), "w") as fh:
        json.dump({"reward": reward}, fh)
    with open(os.path.join(OUT, "reward.txt"), "w") as fh:
        fh.write(str(reward))
    with open(os.path.join(OUT, "grading_details.json"), "w") as fh:
        json.dump(details, fh, indent=1)
    print(json.dumps({k: details[k] for k in ("reward", "f2p_passed", "f2p_total",
                                               "p2p_passed", "p2p_total")}))


if __name__ == "__main__":
    main()
