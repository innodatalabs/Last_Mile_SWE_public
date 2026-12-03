# Prebuilt eval image for dcm4che-soundex-rekey.
#
# The repository is cloned from the row's own git bundle (full history up to the base
# commit, release 5.35.0), so the build needs no access to GitHub. Maven's local repository
# is warmed here because the graded run is executed offline.
FROM maven:3.9.9-eclipse-temurin-17

RUN apt-get update  && apt-get install -y --no-install-recommends python3 curl bash nodejs npm procps git ca-certificates  && rm -rf /var/lib/apt/lists/*

RUN git config --global user.email "task@example.com"  && git config --global user.name "task"  && git config --global --add safe.directory "*"  && git config --global core.autocrlf false

ENV BASE_COMMIT=f4f543fdb5192fb5e4b7c0a5b3a39149de644c7c
COPY dcm4che-base.bundle /tmp/base.bundle
RUN git clone -q /tmp/base.bundle /app  && git -C /app checkout -q --detach ${BASE_COMMIT}  && rm -f /tmp/base.bundle

WORKDIR /app
ENV MAVEN_OPTS="-Xmx1g"
# Build dcm4che-soundex and what it needs, then run the graded modules' tests once online
# (fetches the surefire JUnit 4 provider) and once offline (proves the graded run needs no
# network).
RUN mvn -B -q -pl dcm4che-soundex -am install -DskipTests  && mvn -B -q -pl dcm4che-soundex test  && mvn -B -q -o -pl dcm4che-soundex test  && rm -rf dcm4che-soundex/target/surefire-reports

RUN npm install -g @anthropic-ai/claude-code && claude --version

CMD ["/bin/bash"]
