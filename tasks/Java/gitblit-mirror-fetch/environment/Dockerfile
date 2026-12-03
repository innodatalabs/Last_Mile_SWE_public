# Eval image for gitblit-mirror-fetch. Built from public sources: gitblit at BASE_COMMIT, plus a Maven
# build (pom.xml, gen_keys.py) standing in for the repository's Moxie/Ant build, which cannot run
# offline. Network is used only while this image builds; every graded command runs `mvn -o`.
FROM maven:3.9-eclipse-temurin-11
ENV BASE_COMMIT=569d430f299b51b203bce88bc4c8e866a8bd009b
ENV JAVA_TOOL_OPTIONS="-Dfile.encoding=UTF-8"
RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates procps nodejs npm python3 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git init -q . && git remote add origin https://github.com/gitblit-org/gitblit.git \
    && git fetch -q --depth 1 origin ${BASE_COMMIT} && git checkout -q FETCH_HEAD \
    && git config user.email base@example.com && git config user.name base \
    && git config --global --add safe.directory '*' \
    && echo 'target/' >> .git/info/exclude
# The Maven build. gitblit's .gitignore already lists /pom.xml, and target/ is excluded above, so
# neither shows up in a diff. A pristine copy of the pom stays in /opt/gitblit-build for grading.
COPY gen_keys.py pom.xml /opt/gitblit-build/
RUN cp /opt/gitblit-build/pom.xml /app/pom.xml
ENV MVN_RETRY="-Dmaven.wagon.http.retryHandler.count=5 -Daether.connector.http.retryHandler.count=5"
# Resolve every dependency and plugin online (retrying interrupted downloads) by running two small
# test classes, then prove the whole tree, tests included, compiles offline and leaves git clean.
RUN for i in 1 2 3 4 5 6; do mvn -B -q $MVN_RETRY test -Dtest=StringUtilsTest,ArrayUtilsTest && break; \
        [ $i = 6 ] && exit 1; sleep 5; done \
    && mvn -B -q -o test-compile \
    && rm -rf /app/target/surefire-reports \
    && test -z "$(git status --porcelain)"
CMD ["/bin/bash"]
