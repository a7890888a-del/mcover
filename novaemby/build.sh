#!/usr/bin/env sh
# 编译并打包 NovaEmby 插件 zip（用 Docker 的 golang 镜像，本机不需要装 Go）。
#
#   sh build.sh            # 默认 golang:1.25-bookworm
#   GO_IMAGE=golang:1.25-alpine sh build.sh
set -eu
cd "$(dirname "$0")"

GO_IMAGE="${GO_IMAGE:-golang:1.25-bookworm}"
docker run --rm -v "$PWD":/src -w /src \
  -e CGO_ENABLED=0 -e GOCACHE=/tmp/gocache -e GOPATH=/tmp/gopath \
  "$GO_IMAGE" sh -c '
    set -e
    gofmt -l .
    mkdir -p dist/bin
    go build -trimpath -ldflags="-s -w" -o dist/bin/mcover-linux-amd64 ./plugin
    GOARCH=arm64 go build -trimpath -ldflags="-s -w" -o dist/bin/mcover-linux-arm64 ./plugin
  '

python3 pack.py
