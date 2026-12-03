#!/usr/bin/env python3
"""Deterministic SWE-style verifier (Harbor contract). No LLM judge.

Reads the sibling test_patch.diff, run_script.sh, parser.py, fail_to_pass.json,
pass_to_pass.json. Writes /logs/verifier/{reward.json, reward.txt,
grading_details.json, output.json, stdout.log, stderr.log}.

Reward contract:
  1.0  iff every FAIL_TO_PASS passes AND every PASS_TO_PASS passes
  0.0  if any PASS_TO_PASS regresses (regression gate)
  else fraction of FAIL_TO_PASS passed

The held-out test patch is FORCED IN. An agent that writes its own file at the
held-out path would otherwise make `git apply --check` fail, the patch would be
skipped, and the suite would grade the agent's own tests -- which scores 0 for
reasons that have nothing to do with the model.
"""
import json, os, re, subprocess
D = os.path.dirname(os.path.abspath(__file__))
APP = "/app"
REWARD_DIR = "/logs/verifier"
f2p_set = set(json.load(open(os.path.join(D, "fail_to_pass.json"))))
p2p_set = set(json.load(open(os.path.join(D, "pass_to_pass.json"))))

TARGET = re.compile(r'^\+\+\+ b/(.+)$', re.M)


def force_test_patch(path):
    """Apply the held-out test patch, clearing whatever stands in its way."""
    if not (os.path.exists(path) and os.path.getsize(path) > 0):
        return
    if subprocess.run(["git", "-C", APP, "apply", "--check", path]).returncode == 0:
        subprocess.run(["git", "-C", APP, "apply", path])
        return
    for target in TARGET.findall(open(path, encoding="utf-8", errors="replace").read()):
        target = target.strip()
        if not target or target == "/dev/null":
            continue
        subprocess.run(["git", "-C", APP, "checkout", "--", target],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        full = os.path.join(APP, target)
        if os.path.exists(full):
            try:
                os.remove(full)
            except OSError:
                pass
    subprocess.run(["git", "-C", APP, "apply", path])


def main():
    os.makedirs(REWARD_DIR, exist_ok=True)
    force_test_patch(os.path.join(D, "test_patch.diff"))
    so = os.path.join(REWARD_DIR, "stdout.log"); se = os.path.join(REWARD_DIR, "stderr.log")
    out = os.path.join(REWARD_DIR, "output.json")
    with open(so, "w") as o, open(se, "w") as e:
        subprocess.run(["bash", os.path.join(D, "run_script.sh")], cwd=APP, stdout=o, stderr=e)
    subprocess.run(["python3", os.path.join(D, "parser.py"), so, se, out])
    tests = json.load(open(out)).get("tests", []) if os.path.exists(out) else []
    st = {t["name"]: t["status"] for t in tests}
    f2p_pass = sum(1 for n in f2p_set if st.get(n) == "PASSED")
    p2p_pass = sum(1 for n in p2p_set if st.get(n) == "PASSED")
    ft, pt = len(f2p_set), len(p2p_set)
    if pt and p2p_pass < pt:
        reward = 0.0
    elif ft and f2p_pass >= ft:
        reward = 1.0
    else:
        reward = round(f2p_pass / ft, 4) if ft else 0.0
    details = {"reward": reward, "f2p_passed": f2p_pass, "f2p_total": ft,
               "p2p_passed": p2p_pass, "p2p_total": pt, "resolved": bool(reward == 1.0)}
    json.dump({"reward": reward}, open(os.path.join(REWARD_DIR, "reward.json"), "w"), indent=1)
    open(os.path.join(REWARD_DIR, "reward.txt"), "w").write(str(reward))
    json.dump(details, open(os.path.join(REWARD_DIR, "grading_details.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
