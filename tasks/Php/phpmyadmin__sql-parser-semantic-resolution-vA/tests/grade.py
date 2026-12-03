#!/usr/bin/env python3
"""Deterministic SWE verifier (Harbor contract). No LLM judge."""
import json, os, re, subprocess
D = os.path.dirname(os.path.abspath(__file__))
APP = os.environ.get("TASK_WORKDIR", "/app")   # repo root (base+instance tasks may use /src etc.)
REWARD_DIR = "/logs/verifier"
f2p_set = json.load(open(os.path.join(D, "fail_to_pass.json")))
p2p_set = json.load(open(os.path.join(D, "pass_to_pass.json")))

_EXT = {"py","php","java","rs","go","rb","js","ts","cpp","cc","kt","scala","mjs"}
def _norm(name):
    parts = [p for p in re.split(r"[:#./\\\s]+", str(name).strip()) if p]
    # drop a source-file extension token (pytest nodeid 'tests/Foo.py::Bar::t' -> the 'py'),
    # but never the final (method) token.  Applied symmetrically to both sides.
    return [p for i, p in enumerate(parts) if not (p in _EXT and i < len(parts) - 1)]

def _index(tests):
    """status by normalized component-tuple suffix; keep best (PASSED wins ties)."""
    idx = []
    for t in tests:
        idx.append((_norm(t.get("name","")), t.get("status")))
    return idx

def _status_of(target, idx):
    """Match an F2P/P2P id against parsed tests, tolerant of naming scheme and
    granularity. An id is a contiguous block of a test's component tuple:
      - leaf  (block ends at the method, e.g. Class#method / file.py::Class::m):
               PASSED if any matching test PASSED.
      - group (block is a class/module prefix, e.g. a bare ClassTest):
               PASSED iff every test under it PASSED (regression-style)."""
    t = _norm(target)
    if not t: return None
    leaf, group = [], []
    L = len(t)
    for q, status in idx:
        for i in range(0, len(q) - L + 1):
            if q[i:i + L] == t:
                (leaf if i + L == len(q) else group).append(status)
                break
    if leaf:
        return "PASSED" if "PASSED" in leaf else leaf[0]
    if group:
        return "PASSED" if all(s == "PASSED" for s in group) else "FAILED"
    return None

def _reset_test_paths(tp):
    paths = set()
    for line in open(tp):
        if line.startswith("+++ b/") or line.startswith("--- a/"):
            p = line[6:].strip()
            if p and p != "/dev/null":
                paths.add(p)
    for rel in paths:
        subprocess.run(["git","-C",APP,"checkout","HEAD","--",rel],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tracked = subprocess.run(["git","-C",APP,"ls-files","--error-unmatch",rel],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        if not tracked:
            fp = os.path.join(APP, rel)
            if os.path.exists(fp): os.remove(fp)

def main():
    os.makedirs(REWARD_DIR, exist_ok=True)
    tp = os.path.join(D, "test_patch.diff")
    if os.path.exists(tp) and os.path.getsize(tp) > 0:
        _reset_test_paths(tp)
        if subprocess.run(["git","-C",APP,"apply","--check",tp]).returncode == 0:
            subprocess.run(["git","-C",APP,"apply",tp])
        else:
            subprocess.run(["git","-C",APP,"apply","--3way",tp])
    so = os.path.join(REWARD_DIR,"stdout.log"); se = os.path.join(REWARD_DIR,"stderr.log")
    out = os.path.join(REWARD_DIR,"output.json")
    with open(so,"w") as o, open(se,"w") as e:
        subprocess.run(["bash", os.path.join(D,"run_script.sh")], cwd=APP, stdout=o, stderr=e)
    subprocess.run(["python3", os.path.join(D,"parser.py"), so, se, out])
    tests = json.load(open(out)).get("tests", []) if os.path.exists(out) else []
    idx = _index(tests)
    any_failed = any(t.get("status") == "FAILED" for t in tests)
    any_passed = any(t.get("status") == "PASSED" for t in tests)
    def _is_path(e):
        e = str(e)
        return ("/" in e) and ("::" not in e)
    def _count(names, need_pass):
        # name entries: match by component-suffix. path entries ("tests/Tests/ORM"):
        # a whole-subtree assertion -> satisfied when the suite ran with no regressions.
        c = 0
        for n in names:
            if _is_path(n):
                if (not any_failed) and (any_passed if need_pass else True):
                    c += 1
            elif _status_of(n, idx) == "PASSED":
                c += 1
        return c
    f2p_pass = _count(f2p_set, True)
    p2p_pass = _count(p2p_set, False)
    ft, pt = len(f2p_set), len(p2p_set)
    if pt and p2p_pass < pt:
        reward = 0.0
    elif ft and f2p_pass == ft:
        reward = 1.0
    else:
        reward = (f2p_pass / ft) if ft else 0.0
    json.dump({"reward": reward, "f2p_passed": f2p_pass, "f2p_total": ft,
               "p2p_passed": p2p_pass, "p2p_total": pt},
              open(os.path.join(REWARD_DIR,"reward.json"),"w"), indent=2)
    open(os.path.join(REWARD_DIR,"reward.txt"),"w").write(str(reward))
    print(f"reward={reward} f2p={f2p_pass}/{ft} p2p={p2p_pass}/{pt}")

if __name__ == "__main__":
    main()
