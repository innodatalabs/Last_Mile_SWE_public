#!/usr/bin/env python3
"""Grade a run: fractional reward -- 0 if any pass-to-pass test regressed, 1.0 if every
fail-to-pass test passed, otherwise the fail-to-pass pass-rate.

Writes <out dir>/reward.json ({"reward": 0.0 .. 1.0}) and <out dir>/grading_details.json.
A test missing from the results (not compiled, not run) counts as not passed.

usage: grade.py <results.json> <fail_to_pass.json> <pass_to_pass.json> <out dir>
"""
import json
import os
import sys


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main():
    results = load(sys.argv[1]) if os.path.exists(sys.argv[1]) else {}
    f2p = load(sys.argv[2])
    p2p = load(sys.argv[3])
    out_dir = sys.argv[4]
    os.makedirs(out_dir, exist_ok=True)

    f2p_failed = [t for t in f2p if results.get(t) != "PASSED"]
    p2p_failed = [t for t in p2p if results.get(t) != "PASSED"]
    resolved = not f2p_failed and not p2p_failed
    # Fractional reward (same rule as the other tasks): 0 if any pass-to-pass test regressed,
    # 1.0 if every fail-to-pass test passed, otherwise the fail-to-pass pass-rate.
    if p2p_failed:
        reward = 0.0
    elif not f2p_failed:
        reward = 1.0
    else:
        reward = round((len(f2p) - len(f2p_failed)) / len(f2p), 4) if f2p else 0.0

    details = {
        "resolved": resolved,
        "reward": reward,
        "f2p_total": len(f2p),
        "f2p_passed": len(f2p) - len(f2p_failed),
        "p2p_total": len(p2p),
        "p2p_passed": len(p2p) - len(p2p_failed),
        "f2p_failed": f2p_failed,
        "p2p_failed": p2p_failed,
    }
    with open(os.path.join(out_dir, "grading_details.json"), "w", encoding="utf-8") as fh:
        json.dump(details, fh, indent=1)
    with open(os.path.join(out_dir, "reward.json"), "w", encoding="utf-8") as fh:
        json.dump({"reward": reward}, fh)
    print("grade: reward %.4f  F2P %d/%d  P2P %d/%d" % (
        reward, details["f2p_passed"], len(f2p), details["p2p_passed"], len(p2p)))
    for t in f2p_failed[:40]:
        print("  F2P not passed: " + t)
    for t in p2p_failed[:40]:
        print("  P2P not passed: " + t)


if __name__ == "__main__":
    main()
