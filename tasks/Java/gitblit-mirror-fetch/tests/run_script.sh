#!/bin/bash
# Runs the graded test classes offline and leaves surefire XML reports in /app/target/surefire-reports.
#
# The held-out classes (com.gitblit.service.fetchplan.spec) and the pass-to-pass classes run in one Maven
# invocation. When the held-out classes do not compile (the feature is missing or has a different
# surface), they are set aside and the pass-to-pass classes run on their own, so a missing feature
# costs the held-out tests only.
set -u
cd /app

SPEC_DIR=src/test/java/com/gitblit/service/fetchplan/spec
F2P_CLASSES="com.gitblit.service.fetchplan.spec.DamagedPlanTest,com.gitblit.service.fetchplan.spec.EnrollTest,com.gitblit.service.fetchplan.spec.PickUpTest,com.gitblit.service.fetchplan.spec.PolicyTest,com.gitblit.service.fetchplan.spec.ResumeWithdrawTest,com.gitblit.service.fetchplan.spec.SeriesTest,com.gitblit.service.fetchplan.spec.SettleTest,com.gitblit.service.fetchplan.spec.StartingTest"
P2P_CLASSES="com.gitblit.StoredUserConfigTest,com.gitblit.instance.GitblitInstanceIdTest,com.gitblit.instance.GitblitInstanceStatTest,com.gitblit.service.LuceneRepoIndexStoreTest,com.gitblit.tests.ArrayUtilsTest,com.gitblit.tests.Base64Test,com.gitblit.tests.ByteFormatTest,com.gitblit.tests.FileUtilsTest,com.gitblit.tests.JsonUtilsTest,com.gitblit.tests.MarkdownUtilsTest,com.gitblit.tests.ModelUtilsTest,com.gitblit.tests.ObjectCacheTest,com.gitblit.tests.PathUtilsTest,com.gitblit.tests.PermissionsTest,com.gitblit.tests.StringUtilsTest,com.gitblit.tests.UserChoiceTest,com.gitblit.tests.UserModelTest,com.gitblit.tests.UserServiceTest,com.gitblit.utils.LuceneIndexStoreTest,com.gitblit.utils.PasswordHashTest,com.gitblit.utils.SecureRandomTest,com.gitblit.utils.TimeUtilsTest,com.gitblit.wicket.GitBlitWebAppResourceBundleTest,com.gitblit.wicket.MarkupProcessorTest,com.gitblit.wicket.panels.TreeNodeModelTest"
MVN_ARGS="-B -o -Dsurefire.failIfNoSpecifiedTests=false -Dmaven.test.failure.ignore=true"

rm -rf target/surefire-reports

if [ -d "$SPEC_DIR" ]; then
    if mvn $MVN_ARGS -q test-compile; then
        mvn $MVN_ARGS test -Dtest="$F2P_CLASSES,$P2P_CLASSES"
        exit 0
    fi
    echo "run_script: held-out tests do not compile; running pass-to-pass classes without them"
    mkdir -p /tmp/held-out-aside
    rm -rf /tmp/held-out-aside/spec
    mv "$SPEC_DIR" /tmp/held-out-aside/spec
fi

mvn $MVN_ARGS test -Dtest="$P2P_CLASSES"
exit 0
