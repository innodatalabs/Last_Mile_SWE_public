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


def _patch_paths(tp):
    """Files the patch touches, as repo-relative paths."""
    paths = []
    for line in open(tp, encoding="utf-8", errors="replace"):
        if line.startswith("+++ "):
            p = line[4:].strip()
            if p != "/dev/null":
                paths.append(p[2:] if p[:2] in ("a/", "b/") else p)
    return paths


def _added_lines_for(tp, target):
    """The '+' lines the patch adds to `target` (without the leading '+')."""
    out, cur = [], None
    for line in open(tp, encoding="utf-8", errors="replace"):
        if line.startswith("+++ "):
            p = line[4:].strip()
            cur = None if p == "/dev/null" else (p[2:] if p[:2] in ("a/", "b/") else p)
        elif line.startswith("+") and not line.startswith("+++") and cur == target:
            out.append(line[1:].rstrip("\n"))
    return out


def _git(*args):
    return subprocess.run(["git", "-C", APP, *args],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode



def _merge_manifest_lines(tp, manifest):
    """Add the patch's manifest lines without ever creating a duplicate key.

    The solver may already declare the same dependency with different text (a different
    feature list, say). Comparing whole lines would miss that and append a second entry,
    which makes Cargo.toml invalid -- `error: duplicate key` -- and fails the whole build.
    So entries are matched on their KEY: an existing key is replaced, a new one inserted
    under the section the patch put it in.
    """
    full = os.path.join(APP, manifest)
    try:
        lines = open(full, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return
    section, wanted, cur = None, [], None
    for raw in open(tp, encoding="utf-8", errors="replace"):
        if raw.startswith("+++ "):
            q = raw[4:].strip()
            cur = None if q == "/dev/null" else (q[2:] if q[:2] in ("a/", "b/") else q)
            section = None
            continue
        if cur != manifest:
            continue
        body = raw[1:].rstrip("\n") if raw[:1] in "+- " else raw.rstrip("\n")
        if body.strip().startswith("[") and body.strip().endswith("]"):
            section = body.strip()
        if raw.startswith("+") and not raw.startswith("+++") and "=" in body:
            wanted.append((section, body))

    original = list(lines)
    for sec, entry in wanted:
        key = entry.split("=", 1)[0].strip()
        lo, hi = 0, len(lines)
        if sec:
            for i, l in enumerate(lines):
                if l.strip() == sec:
                    lo = i + 1
                    hi = next((j for j in range(i + 1, len(lines))
                               if lines[j].strip().startswith("[")
                               and lines[j].strip().endswith("]")), len(lines))
                    break
        existing = next((i for i in range(lo, hi)
                         if lines[i].split("=", 1)[0].strip() == key
                         and "=" in lines[i] and not lines[i].strip().startswith("#")), None)
        if existing is not None:
            lines[existing] = entry
        else:
            lines.insert(lo, entry)
    # Never leave a manifest with a duplicate key: that makes the whole crate unbuildable,
    # which would score a correct solution 0 for a grader-side mistake.
    seen, dup = set(), False
    sec = None
    for l in lines:
        t = l.strip()
        if t.startswith("[") and t.endswith("]"):
            sec = t
        elif "=" in t and not t.startswith("#"):
            k = (sec, t.split("=", 1)[0].strip())
            if k in seen:
                dup = True
                break
            seen.add(k)
    if dup:
        lines = original
    open(full, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def _verify_applied(tp):
    """Every file the patch creates must now exist. Returns the list that does not."""
    missing, cur, creates = [], None, set()
    for line in open(tp, encoding="utf-8", errors="replace"):
        if line.startswith("--- "):
            cur = line[4:].strip()
        elif line.startswith("+++ "):
            q = line[4:].strip()
            if cur == "/dev/null" and q != "/dev/null":
                creates.add(q[2:] if q[:2] in ("a/", "b/") else q)
    for p in sorted(creates):
        if not os.path.exists(os.path.join(APP, p)):
            missing.append(p)
    return missing


def apply_test_patch(tp):
    """Put the held-out tests in place, whatever the solver did to the tree.

    The held-out tests are not negotiable: a solution cannot be graded if they are missing.
    A plain `git apply` fails as soon as the solver has edited any file the patch also
    touches -- a manifest such as Cargo.toml is the usual case, because adding a dependency
    is a perfectly reasonable thing for a solution to do. Skipping the patch in that case
    silently scores every such solution 0, which measures tidiness rather than correctness.

    Strategies, in order, stopping at the first that works:
      1. plain apply                -- the normal case, solver touched nothing in the patch
      2. three-way merge            -- solver edited a file, but not the patched lines
      3. apply excluding manifests, then re-add the manifest lines idempotently
                                    -- keeps the solver's own dependency edits intact
      4. restore the patched paths to their committed state, then apply
                                    -- last resort; the tests land no matter what
    """
    if _git("apply", "--check", tp) == 0 and _git("apply", tp) == 0:
        return "clean"
    if _git("apply", "--3way", tp) == 0:
        return "3way"

    paths = _patch_paths(tp)
    manifests = [p for p in paths if os.path.basename(p) in
                 ("Cargo.toml", "package.json", "pyproject.toml", "setup.py",
                  "pom.xml", "build.gradle", "go.mod")]
    if manifests:
        excludes = [f"--exclude={m}" for m in manifests]
        if _git("apply", *excludes, tp) == 0:
            for m in manifests:
                _merge_manifest_lines(tp, m)
            return "excluded-manifests"

    # `git checkout HEAD -- <paths>` is atomic: naming even one path that does not exist at
    # HEAD -- which is exactly what a patch that ADDS a test file does -- fails the whole
    # command and restores nothing. Split the two cases.
    at_head, created = [], []
    for p in paths:
        (at_head if _git("cat-file", "-e", f"HEAD:{p}") == 0 else created).append(p)
    if at_head:
        _git("checkout", "HEAD", "--", *at_head)
    for p in created:
        try:
            os.remove(os.path.join(APP, p))
        except OSError:
            pass
    _git("apply", tp)
    return "restored"


def main():
    os.makedirs(REWARD_DIR, exist_ok=True)
    tp = os.path.join(D, "test_patch.diff")
    if os.path.exists(tp) and os.path.getsize(tp) > 0:
        strategy = apply_test_patch(tp)
        missing = _verify_applied(tp)
        if missing:
            # The held-out tests are the entire basis of the grade. If they are not on disk the
            # run measures nothing, and reporting 0.0 would blame the solution for a grader
            # fault. Say so loudly instead: parser.py turns this into an environment error.
            print("HARBOR_ENVIRONMENT_ERROR: held-out test files missing after "
                  f"apply ({strategy}): {', '.join(missing)}", flush=True)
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
