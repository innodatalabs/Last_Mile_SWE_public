#!/bin/bash
# Harbor verifier entry point for gitblit-mirror-fetch.
#
# 1. restore the image's Maven build file (the agent may have edited it);
# 2. reset every test source to the base commit, so only the held-out tests are added;
# 3. add the held-out tests (test_patch.diff);
# 4. run the graded classes offline (run_script.sh), parse the surefire reports, and grade.
set -u
export JAVA_TOOL_OPTIONS="-Dfile.encoding=UTF-8"
LOGS=/logs/verifier
mkdir -p "$LOGS"
cd /app

cp /opt/gitblit-build/pom.xml /app/pom.xml
git checkout -q HEAD -- src/test
git clean -fdq -- src/test

if [ -s /tests/test_patch.diff ]; then
    if ! git apply --whitespace=nowarn /tests/test_patch.diff; then
        echo "test.sh: test_patch.diff does not apply" | tee "$LOGS/test_patch_error.txt"
        echo '{"reward": 0.0}' > "$LOGS/reward.json"
        exit 0
    fi
fi

bash /tests/run_script.sh > "$LOGS/run_script.log" 2>&1
tail -n 40 "$LOGS/run_script.log"

python3 /tests/parser.py /app/target/surefire-reports "$LOGS/results.json"
python3 /tests/grade.py "$LOGS/results.json" /tests/fail_to_pass.json /tests/pass_to_pass.json "$LOGS"
exit 0
