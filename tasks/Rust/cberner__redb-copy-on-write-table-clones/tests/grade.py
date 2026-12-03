#!/usr/bin/env python3
"""Deterministic SWE-style verifier (Harbor contract). No LLM judge.

Copied verbatim into every generated task's tests/. Reads the sibling
test_patch.diff, run_script.sh, parser.py, fail_to_pass.json, pass_to_pass.json.
Writes /logs/verifier/{reward.json, reward.txt, grading_details.json}.

Reward contract:
  1.0  iff every FAIL_TO_PASS passes AND every PASS_TO_PASS passes
  0.0  if any PASS_TO_PASS regresses (regression gate)
  else fraction of FAIL_TO_PASS passed
"""
import json, os, subprocess
D = os.path.dirname(os.path.abspath(__file__))
APP = "/app"
REWARD_DIR = "/logs/verifier"
f2p_set = set(json.load(open(os.path.join(D, "fail_to_pass.json"))))
p2p_set = set(json.load(open(os.path.join(D, "pass_to_pass.json"))))

def main():
    os.makedirs(REWARD_DIR, exist_ok=True)
    tp = os.path.join(D, "test_patch.diff")
    if os.path.exists(tp) and os.path.getsize(tp) > 0:
        if subprocess.run(["git", "-C", APP, "apply", "--check", tp]).returncode == 0:
            subprocess.run(["git", "-C", APP, "apply", tp])
    so = os.path.join(REWARD_DIR, "stdout.log"); se = os.path.join(REWARD_DIR, "stderr.log")
    out = os.path.join(REWARD_DIR, "output.json")
    with open(so, "w") as o, open(se, "w") as e:
        subprocess.run(["bash", os.path.join(D, "run_script.sh")], cwd=APP, stdout=o, stderr=e)
    subprocess.run(["python3", os.path.join(D, "parser.py"), so, se, out])
    tests = json.load(open(out)).get("tests", []) if os.path.exists(out) else []
    st = {t["name"]: t["status"] for t in tests}
    # Rust doctests are named by SOURCE LINE ("doc::src/db.rs - db::Database (line 733)"). A solution that adds
    # lines above one moves it to "(line 734)": the test still passes but under a new name, and an exact-name
    # match would count it missing and zero the reward through the regression gate. So an expected id that
    # carries a line number may also be satisfied by a PASSED test with the same name at a different line
    # (each such test is used at most once, and never one that is itself an expected id).
    import re, collections
    _strip = lambda n: re.sub(r" \(line \d+\)", "", n)
    _expected = f2p_set | p2p_set
    _pool = collections.Counter(_strip(n) for n, s in st.items() if s == "PASSED" and n not in _expected and _strip(n) != n)
    def _passed(n):
        if st.get(n) == "PASSED": return True
        k = _strip(n)
        if k != n and _pool[k] > 0:
            _pool[k] -= 1; return True
        return False
    f2p_pass = sum(1 for n in sorted(f2p_set) if _passed(n))
    p2p_pass = sum(1 for n in sorted(p2p_set) if _passed(n))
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
