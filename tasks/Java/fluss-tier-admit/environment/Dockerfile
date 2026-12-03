# Evaluation environment for fluss-tier-admit (apache/fluss at the base commit below).
#
# The repository arrives as a source archive of the base commit, so building this image never
# clones from GitHub. The Maven repository is warmed while the build still has network, and then
# proved complete by repeating the regression run offline: the graded run has no network.
FROM maven:3.9-eclipse-temurin-11

# python3 runs the verifier (tests/grade.py, tests/parser.py). The rest is what Harbor's
# claude-code agent looks for when it sets itself up; with them present it needs no apt-get.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 curl bash procps ca-certificates git unzip xz-utils \
 && rm -rf /var/lib/apt/lists/*

# Node 22 from the official tarball (Debian's packaged nodejs is too old for the agent CLI).
RUN set -eu; \
    case "$(dpkg --print-architecture)" in \
      amd64) arch=x64 ;; arm64) arch=arm64 ;; *) echo "unsupported architecture" >&2; exit 1 ;; \
    esac; \
    curl -fsSL "https://nodejs.org/dist/v22.12.0/node-v22.12.0-linux-${arch}.tar.xz" -o /tmp/node.tar.xz; \
    mkdir -p /opt/node; \
    tar -xJf /tmp/node.tar.xz -C /opt/node --strip-components=1; \
    rm -f /tmp/node.tar.xz
ENV PATH=/opt/node/bin:$PATH
RUN node --version && npm --version && npm install -g @anthropic-ai/claude-code && claude --version

RUN git config --global user.email "task@example.com" \
 && git config --global user.name "task" \
 && git config --global --add safe.directory "*"

# Upstream commit of the base state. Read it back with:
#   docker history --no-trunc <image> | grep -oE 'BASE_COMMIT=[0-9a-f]{40}'
ENV BASE_COMMIT=4c553b786e2e67e83a56bc78d881abfbdccb1cad

COPY fluss-base.tar.gz /tmp/fluss-base.tar.gz
RUN mkdir -p /app && tar -xzf /tmp/fluss-base.tar.gz -C /app && rm -f /tmp/fluss-base.tar.gz
WORKDIR /app

# The archive has no history. A synthetic commit gives the agent a clean tree for git diff/apply.
RUN git init -q -b taskbase . && git add -A && git commit -q -m "apache/fluss ${BASE_COMMIT} base state"

# Static analysis (spotless, checkstyle, rat) is bound to the validate phase in this repository.
# It is switched off for every build here and in the graded run, so formatting is never graded.
ENV FLUSS_MVN_FLAGS="-B -ntp -Dspotless.check.skip=true -Dcheckstyle.skip=true -Drat.skip=true -DfailIfNoTests=false -Dsurefire.failIfNoSpecifiedTests=false"

# Install fluss-server and every module it is built on, so later -pl builds resolve offline.
RUN mvn ${FLUSS_MVN_FLAGS} -DskipTests -pl fluss-server -am install

# Run the regression classes online once (surefire fetches its providers only when tests run),
# then again offline to prove the local repository is complete.
ENV FLUSS_P2P="org.apache.fluss.server.coordinator.ClusterHealthTest,org.apache.fluss.server.coordinator.CoordinatorContextTest,org.apache.fluss.server.coordinator.CoordinatorRequestBatchTest,org.apache.fluss.server.coordinator.LakeTableTieringManagerTest,org.apache.fluss.server.coordinator.ReplicaCapacityControllerTest,org.apache.fluss.server.coordinator.TableLifecycleThrottlerTest,org.apache.fluss.server.coordinator.event.CoordinatorEventManagerTest,org.apache.fluss.server.coordinator.lease.KvSnapshotLeaseHandlerTest,org.apache.fluss.server.coordinator.rebalance.goal.GoalCombinationTest,org.apache.fluss.server.coordinator.rebalance.goal.GoalOptimizerTest,org.apache.fluss.server.coordinator.rebalance.goal.GoalOptimizerUtilsTest,org.apache.fluss.server.coordinator.rebalance.goal.LeaderReplicaDistributionGoalTest,org.apache.fluss.server.coordinator.rebalance.goal.RackAwareGoalTest,org.apache.fluss.server.coordinator.rebalance.goal.ReplicaDistributionGoalTest,org.apache.fluss.server.coordinator.rebalance.goal.TableLeaderReplicaDistributionGoalTest,org.apache.fluss.server.coordinator.rebalance.goal.TableReplicaDistributionGoalTest,org.apache.fluss.server.coordinator.rebalance.model.BucketModelTest,org.apache.fluss.server.coordinator.rebalance.model.ClusterModelStatsTest,org.apache.fluss.server.coordinator.rebalance.model.ClusterModelTest,org.apache.fluss.server.coordinator.rebalance.model.RackModelTest,org.apache.fluss.server.coordinator.rebalance.model.ReplicaModelTest,org.apache.fluss.server.coordinator.rebalance.model.ServerModelTest,org.apache.fluss.server.coordinator.remote.RemoteDirDynamicLoaderTest,org.apache.fluss.server.coordinator.remote.RoundRobinRemoteDirSelectorTest,org.apache.fluss.server.coordinator.remote.WeightedRoundRobinRemoteDirSelectorTest,org.apache.fluss.server.metrics.group.TableMetricGroupTest,org.apache.fluss.server.utils.timer.DefaultTimerTest,org.apache.fluss.server.utils.timer.TimerTaskEntryTest,org.apache.fluss.server.utils.timer.TimerTaskListTest,org.apache.fluss.config.ConfigOptionTest,org.apache.fluss.config.ConfigurationTest,org.apache.fluss.config.FlussConfigUtilsTest,org.apache.fluss.config.TableConfigTest"
RUN mvn ${FLUSS_MVN_FLAGS} -pl fluss-server -am test -Dtest="${FLUSS_P2P}"
RUN mvn -o ${FLUSS_MVN_FLAGS} -pl fluss-server -am test -Dtest="${FLUSS_P2P}"

RUN find /app -type d -name surefire-reports -prune -exec rm -rf {} + 2>/dev/null || true
RUN test -z "$(git -C /app status --porcelain --untracked-files=no)"

CMD ["/bin/bash"]
