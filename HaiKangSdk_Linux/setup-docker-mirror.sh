#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  echo "请使用 root 权限运行: sudo bash setup-docker-mirror.sh"
  exit 1
fi

mkdir -p /etc/docker

cat > /etc/docker/daemon.json <<'EOF'
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.1ms.run"
  ]
}
EOF

systemctl daemon-reload
systemctl restart docker

echo "Docker 镜像加速已配置，当前 mirrors:"
docker info 2>/dev/null | grep -A5 "Registry Mirrors" || true

echo
echo "测试拉取 python:3.11-slim ..."
docker pull python:3.11-slim
