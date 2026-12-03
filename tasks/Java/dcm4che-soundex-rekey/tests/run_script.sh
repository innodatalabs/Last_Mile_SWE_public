#!/bin/bash
cd /app
export MAVEN_OPTS="-Xmx1g"

# One offline Maven invocation for the whole graded scope. The held-out tests and the
# module's own regression tests live in dcm4che-soundex together: if the feature does not
# compile, the module's test sources do not compile either and no test runs at all.
rm -rf dcm4che-soundex/target/surefire-reports
mvn -B -o -pl dcm4che-soundex test -Dmaven.test.failure.ignore=true 2>&1
