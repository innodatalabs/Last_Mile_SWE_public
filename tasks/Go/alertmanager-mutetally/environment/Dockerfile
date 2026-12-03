# Prebuilt eval image for alertmanager-mutetally.
#
# The repository is cloned from the row's own git bundle, so the build needs no
# network access to GitHub. The Go module cache and build cache are warmed at
# build time because the graded run is executed with no network.
FROM golang:1.26

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 curl bash nodejs npm procps ca-certificates \
 && rm -rf /var/lib/apt/lists/*

ENV CGO_ENABLED=0 GOTOOLCHAIN=local GOFLAGS=-mod=mod GOWORK=off

# The Gold Smoke and the Harbor verifier both invoke `bash -lc`, and a login
# shell re-sources /etc/profile, which discards the PATH and GOPATH this image
# sets via ENV.
RUN { echo 'export PATH=/usr/local/go/bin:/go/bin:$PATH'; \
      echo 'export GOPATH=/go'; \
      echo 'export GOTOOLCHAIN=local'; \
      echo 'export GOFLAGS=-mod=mod'; \
      echo 'export GOWORK=off'; \
      echo 'export CGO_ENABLED=0'; } > /etc/profile.d/go.sh

RUN git config --global user.email "task@example.com" \
 && git config --global user.name "task" \
 && git config --global --add safe.directory "*"

COPY am-base.bundle /tmp/base.bundle
RUN git clone -q /tmp/base.bundle /app \
 && git -C /app checkout -q --detach c2b235d8b40ef1756d8e68ccd770629cb9232f22 \
 && rm -f /tmp/base.bundle

WORKDIR /app
RUN go mod download all
RUN go test -count=1 -run XXX_WARM_CACHE_ONLY ./marker/... ./dispatch/... || true
RUN go build ./... || true

RUN npm install -g @anthropic-ai/claude-code && claude --version

CMD ["/bin/bash"]
