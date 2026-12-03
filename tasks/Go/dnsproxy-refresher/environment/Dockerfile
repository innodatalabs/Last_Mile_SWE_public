# Prebuilt eval image for dnsproxy-refresher.
#
# The repository is cloned from the row's own git bundle, so the build needs no
# network access to GitHub. The Go module cache and build cache are warmed at
# build time because the graded run is executed with no network.
FROM golang:1.27

RUN apt-get update  && apt-get install -y --no-install-recommends       python3 curl bash nodejs npm procps ca-certificates  && rm -rf /var/lib/apt/lists/*

ENV CGO_ENABLED=0 GOTOOLCHAIN=local GOFLAGS=-mod=mod GOWORK=off

# The Gold Smoke and the Harbor verifier both invoke `bash -lc`, and a login
# shell re-sources /etc/profile, which discards the PATH and GOPATH this image
# sets via ENV.
RUN { echo 'export PATH=/usr/local/go/bin:/go/bin:$PATH';       echo 'export GOPATH=/go';       echo 'export GOTOOLCHAIN=local';       echo 'export GOFLAGS=-mod=mod';       echo 'export GOWORK=off';       echo 'export CGO_ENABLED=0'; } > /etc/profile.d/go.sh

RUN git config --global user.email "task@example.com"  && git config --global user.name "task"  && git config --global --add safe.directory "*"  && git config --global core.autocrlf false

COPY dnsproxy-base.bundle /tmp/base.bundle
RUN git clone -q /tmp/base.bundle /app  && git -C /app checkout -q --detach 2cee26e061b92126c0a349c87c8fde9b4ddabec4  && rm -f /tmp/base.bundle

WORKDIR /app
RUN go mod download all
RUN go test -count=1 -run XXX_WARM_CACHE_ONLY ./upstream/... || true
RUN go build ./... || true

RUN npm install -g @anthropic-ai/claude-code && claude --version

CMD ["/bin/bash"]
