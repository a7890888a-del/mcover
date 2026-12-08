#!/usr/bin/env bash
# mcover 一键安装：拉代码 → docker compose 构建 → 启动
set -euo pipefail

REPO="${MCOVER_REPO:-https://github.com/a7890888a-del/mcover.git}"
DIR="${MCOVER_DIR:-$HOME/mcover}"
PORT="${MCOVER_PORT:-8031}"
NAME="${MCOVER_NAME:-mcover}"

if ! command -v docker >/dev/null 2>&1; then
  echo "未找到 docker，请先安装 Docker。" >&2
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "当前用户没有 Docker 权限：请用 sudo 运行，或把用户加入 docker 组。" >&2
  exit 1
fi

COMPOSE=""
if docker compose version >/dev/null 2>&1; then
  COMPOSE="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE="docker-compose"
else
  echo "未找到 docker compose / docker-compose，请先安装。" >&2
  exit 1
fi

if [ -d "$DIR/.git" ]; then
  echo "==> 更新已有目录 $DIR"
  git -C "$DIR" pull --ff-only || true
elif [ -f "$DIR/Dockerfile" ]; then
  echo "==> 使用已有目录 $DIR"
else
  echo "==> 下载 $REPO 到 $DIR"
  mkdir -p "$DIR"
  if command -v git >/dev/null 2>&1; then
    git clone --depth 1 "$REPO" "$DIR"
  else
    curl -fsSL "https://github.com/a7890888a-del/mcover/archive/refs/heads/main.tar.gz" \
      | tar xz --strip-components=1 -C "$DIR"
  fi
fi

cd "$DIR"
export MCOVER_PORT="$PORT"
export MCOVER_NAME="$NAME"
echo "==> 构建并启动（首次需要下载依赖和构建镜像，几分钟）"
$COMPOSE up -d --build

HOST_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
[ -n "${HOST_IP:-}" ] || HOST_IP="<本机IP>"
echo
echo "mcover 已启动： http://${HOST_IP}:${PORT}"
echo "查看日志： docker logs -f ${NAME}"
echo "停止： cd $DIR && $COMPOSE down"
