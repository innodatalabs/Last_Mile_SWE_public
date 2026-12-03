#!/usr/bin/env python3
"""Deterministic SWE-style verifier (Harbor contract). No LLM judge."""
import json, os, subprocess
D = os.path.dirname(os.path.abspath(__file__))
APP = "/app"
REWARD_DIR = "/logs/verifier"
f2p_set = set(json.load(open(os.path.join(D, "fail_to_pass.json"))))
p2p_set = set(json.load(open(os.path.join(D, "pass_to_pass.json"))))


def _reset_test_paths(tp):
    """The held-out tests must always win. An agent must never be able to affect grading by
    editing or creating files at the test paths, so restore every path test_patch touches to its
    committed (base) state and delete any agent-created file there before applying the patch.
    test_patch touches only test files, so the agent's source implementation is untouched."""
    paths = set()
    for line in open(tp):
        if line.startswith("+++ b/") or line.startswith("--- a/"):
            p = line[6:].strip()
            if p and p != "/dev/null":
                paths.add(p)
    for rel in paths:
        subprocess.run(["git", "-C", APP, "checkout", "HEAD", "--", rel],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tracked = subprocess.run(["git", "-C", APP, "ls-files", "--error-unmatch", rel],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        if not tracked:
            fp = os.path.join(APP, rel)
            if os.path.exists(fp):
                os.remove(fp)


def main():
    os.makedirs(REWARD_DIR, exist_ok=True)
    tp = os.path.join(D, "test_patch.diff")
    if os.path.exists(tp) and os.path.getsize(tp) > 0:
        _reset_test_paths(tp)
        if subprocess.run(["git", "-C", APP, "apply", "--check", tp]).returncode == 0:
            subprocess.run(["git", "-C", APP, "apply", tp])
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
