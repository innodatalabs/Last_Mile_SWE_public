# Prebuilt eval image for dcm4che-net-conformance-survey.
#
# The repository is cloned from the row's own git bundle (full history up to the base
# commit, release 5.33.0), so the build needs no access to GitHub. Maven's local repository
# is warmed here because the graded run is executed offline.
FROM maven:3.9.9-eclipse-temurin-17

RUN apt-get update  && apt-get install -y --no-install-recommends python3 curl bash nodejs npm procps git ca-certificates  && rm -rf /var/lib/apt/lists/*

RUN git config --global user.email "task@example.com"  && git config --global user.name "task"  && git config --global --add safe.directory "*"  && git config --global core.autocrlf false

ENV BASE_COMMIT=197b92a3eddbb0a07b0fad6fd84207fe63166ace
COPY dcm4che-base.bundle /tmp/base.bundle
RUN git clone -q /tmp/base.bundle /app  && git -C /app checkout -q --detach ${BASE_COMMIT}  && rm -f /tmp/base.bundle

WORKDIR /app
ENV MAVEN_OPTS="-Xmx1g"
# Build dcm4che-net and what it needs, then run the graded modules' tests once online
# (fetches the surefire JUnit 4 provider) and once offline (proves the graded run needs no
# network).
RUN mvn -B -q -pl dcm4che-net -am install -DskipTests  && mvn -B -q -pl dcm4che-net test  && mvn -B -q -o -pl dcm4che-net test  && rm -rf dcm4che-net/target/surefire-reports

RUN npm install -g @anthropic-ai/claude-code && claude --version

CMD ["/bin/bash"]
