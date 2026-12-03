#!/usr/bin/env python3
"""Turn `cargo test` output into Harbor's per-test pass/fail list.

    parser.py <stdout.log> <stderr.log> <out.json>

run_script.sh merges cargo's stderr into stdout so each `Running <target>`
banner stays adjacent to the results it introduces; this reads the stdout log
and only falls back to the stderr log if the stdout log yielded nothing.

A test's name is `<crate>/<target>::<test path>`:
  * crate  — from the `===CRATE:<name>===` markers run_script.sh emits;
  * target — `lib` for a unit-test binary, else the integration test's file stem.
This keeps names unique across the crate's two test binaries, and stable
regardless of the order cargo happens to run them in.

A suite that fails to compile prints no banner and no test lines, so it yields
no names at all — the grader then scores its tests as not passed, which is the
intended outcome rather than an error.
"""
import io
import json
import os
import re
import sys

CRATE_MARKER = re.compile(r'^===CRATE:(\S+)===\s*$', re.M)
RUNNING = re.compile(r'^\s*Running (unittests )?(\S+?)(?:\.rs)? \(', re.M)
# libtest decorates the name of a `#[should_panic]` test with ` - should panic`
# and an ignored test with `, <reason>`; `--list` prints neither, so both are
# stripped here and the bare name is the canonical one.
TEST_LINE = re.compile(
    r'^test (\S+)(?: - should panic)? \.\.\. (ok|FAILED|ignored)(?:,[^\n]*)?\s*$', re.M)
STATUS = {'ok': 'PASSED', 'FAILED': 'FAILED', 'ignored': 'SKIPPED'}


def read(path):
    try:
        return io.open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return ''


def sections(text, pattern, first_label=None):
    """Split `text` on `pattern`, yielding (label, body) including a leading
    body before the first match when `first_label` is given."""
    matches = list(pattern.finditer(text))
    if first_label is not None and (not matches or matches[0].start() > 0):
        end = matches[0].start() if matches else len(text)
        yield first_label, text[:end]
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        yield match, text[match.end():end]


def target_of(match):
    """`lib` for a unit-test binary, else the integration test's file stem."""
    if match.group(1):
        return 'lib'
    return os.path.basename(match.group(2))


def parse(text):
    tests = {}
    for crate_match, crate_body in sections(text, CRATE_MARKER, first_label='unknown'):
        crate = crate_match if isinstance(crate_match, str) else crate_match.group(1)
        for run_match, run_body in sections(crate_body, RUNNING):
            target = target_of(run_match)
            for name, status in TEST_LINE.findall(run_body):
                tests[f'{crate}/{target}::{name}'] = STATUS[status]
    return tests


def main():
    stdout_log, stderr_log, out = sys.argv[1], sys.argv[2], sys.argv[3]
    # Interleave is not needed: markers and banners are matched independently of
    # which stream they came from, and test lines follow their own banner.
    tests = parse(read(stdout_log) + '\n' + read(stderr_log))
    payload = {'tests': [{'name': n, 'status': s} for n, s in sorted(tests.items())]}
    io.open(out, 'w', encoding='utf-8', newline='\n').write(json.dumps(payload, indent=1) + '\n')
    passed = sum(1 for t in payload['tests'] if t['status'] == 'PASSED')
    print(f'parsed {len(payload["tests"])} tests, {passed} passed')


if __name__ == '__main__':
    main()
