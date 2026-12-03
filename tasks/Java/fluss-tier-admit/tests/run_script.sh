#!/bin/bash
# Runs the graded tests in /app and prints one line per test method:
#   TESTCASE <fully.qualified.Class#method> PASSED|FAILED
# Called by grade.py after test_patch.diff has been applied.
cd /app || exit 1

# Offline (the verifier has no network). -am because the change spans fluss-common and
# fluss-server. Spotless, checkstyle and rat are bound to the validate phase in this repository and
# are switched off: formatting is not what is graded.
MVN="mvn -o -B -ntp -pl fluss-server -am -Dspotless.check.skip=true -Dcheckstyle.skip=true -Drat.skip=true -DfailIfNoTests=false -Dsurefire.failIfNoSpecifiedTests=false"

P2P_CLASSES="org.apache.fluss.server.coordinator.ClusterHealthTest,org.apache.fluss.server.coordinator.CoordinatorContextTest,org.apache.fluss.server.coordinator.CoordinatorRequestBatchTest,org.apache.fluss.server.coordinator.LakeTableTieringManagerTest,org.apache.fluss.server.coordinator.ReplicaCapacityControllerTest,org.apache.fluss.server.coordinator.TableLifecycleThrottlerTest,org.apache.fluss.server.coordinator.event.CoordinatorEventManagerTest,org.apache.fluss.server.coordinator.lease.KvSnapshotLeaseHandlerTest,org.apache.fluss.server.coordinator.rebalance.goal.GoalCombinationTest,org.apache.fluss.server.coordinator.rebalance.goal.GoalOptimizerTest,org.apache.fluss.server.coordinator.rebalance.goal.GoalOptimizerUtilsTest,org.apache.fluss.server.coordinator.rebalance.goal.LeaderReplicaDistributionGoalTest,org.apache.fluss.server.coordinator.rebalance.goal.RackAwareGoalTest,org.apache.fluss.server.coordinator.rebalance.goal.ReplicaDistributionGoalTest,org.apache.fluss.server.coordinator.rebalance.goal.TableLeaderReplicaDistributionGoalTest,org.apache.fluss.server.coordinator.rebalance.goal.TableReplicaDistributionGoalTest,org.apache.fluss.server.coordinator.rebalance.model.BucketModelTest,org.apache.fluss.server.coordinator.rebalance.model.ClusterModelStatsTest,org.apache.fluss.server.coordinator.rebalance.model.ClusterModelTest,org.apache.fluss.server.coordinator.rebalance.model.RackModelTest,org.apache.fluss.server.coordinator.rebalance.model.ReplicaModelTest,org.apache.fluss.server.coordinator.rebalance.model.ServerModelTest,org.apache.fluss.server.coordinator.remote.RemoteDirDynamicLoaderTest,org.apache.fluss.server.coordinator.remote.RoundRobinRemoteDirSelectorTest,org.apache.fluss.server.coordinator.remote.WeightedRoundRobinRemoteDirSelectorTest,org.apache.fluss.server.metrics.group.TableMetricGroupTest,org.apache.fluss.server.utils.timer.DefaultTimerTest,org.apache.fluss.server.utils.timer.TimerTaskEntryTest,org.apache.fluss.server.utils.timer.TimerTaskListTest,org.apache.fluss.config.ConfigOptionTest,org.apache.fluss.config.ConfigurationTest,org.apache.fluss.config.FlussConfigUtilsTest,org.apache.fluss.config.TableConfigTest"

F2P_CLASSES="org.apache.fluss.server.coordinator.tiering.spec.TieringPolicySpecTest,org.apache.fluss.server.coordinator.tiering.spec.TieringAdmissionSpecTest,org.apache.fluss.server.coordinator.tiering.spec.TieringRestoreSpecTest,org.apache.fluss.server.coordinator.tiering.spec.TieringManagerWiringSpecTest"

SPEC_DIR="fluss-server/src/test/java/org/apache/fluss/server/coordinator/tiering/spec"
PARKED="/tmp/fluss-tier-admit-parked-spec"
RESULTS="/tmp/fluss-tier-admit-results.txt"
: > "$RESULTS"

emit() {
  python3 - "$RESULTS" <<'PY'
import glob, sys
import xml.etree.ElementTree as ET
with open(sys.argv[1], "a") as out:
    for path in sorted(glob.glob("/app/**/surefire-reports/TEST-*.xml", recursive=True)):
        try:
            root = ET.parse(path).getroot()
        except Exception:
            continue
        for case in root.iter("testcase"):
            if case.find("skipped") is not None:
                continue
            name = (case.get("name") or "").split("(")[0].strip()
            cls = (case.get("classname") or "").strip()
            if not name or not cls:
                continue
            bad = case.find("failure") is not None or case.find("error") is not None
            out.write("TESTCASE %s#%s %s\n" % (cls, name, "FAILED" if bad else "PASSED"))
PY
}

clear_reports() {
  find /app -type d -name surefire-reports -prune -exec rm -rf {} + 2>/dev/null
}

# All test sources of a module compile together. The held-out tests do not compile until the
# feature exists, so they are parked while the regression classes run; otherwise a missing feature
# would also be scored as a regression.
rm -rf "$PARKED"
if [ -d "$SPEC_DIR" ]; then
  mkdir -p "$PARKED"
  mv "$SPEC_DIR" "$PARKED/spec"
fi

clear_reports
echo "=== PASS_TO_PASS ==="
$MVN test -Dtest="$P2P_CLASSES" 2>&1
emit

if [ -d "$PARKED/spec" ]; then
  mkdir -p "$(dirname "$SPEC_DIR")"
  mv "$PARKED/spec" "$SPEC_DIR"
fi
rm -rf "$PARKED"

clear_reports
echo "=== FAIL_TO_PASS ==="
$MVN test -Dtest="$F2P_CLASSES" 2>&1
emit

clear_reports
echo "=== RESULTS ==="
cat "$RESULTS"
