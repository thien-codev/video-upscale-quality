#!/usr/bin/env bash
# One-time server setup for Ubuntu 24.04. Run as root: sudo bash setup-ubuntu.sh
# Installs Docker if missing, opens ports 22/80/443, creates /opt/upscale.
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "Run as root (sudo bash $0)"; exit 1; }

if ! command -v docker >/dev/null 2>&1; then
  echo "Installing Docker from the official apt repository..."
  apt-get update
  apt-get install -y ca-certificates curl git
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
else
  echo "Docker already installed: $(docker --version)"
fi
systemctl enable --now docker

apt-get install -y ufw git
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
if ! ufw status | grep -q "Status: active"; then
  read -r -p "Enable the firewall now? SSH (22) stays open. [y/N] " ans
  if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then ufw --force enable; fi
fi
# Note: Docker-published ports bypass ufw. That is fine here: only Caddy publishes ports.

read -r -p "Install fail2ban (blocks SSH password guessing)? [y/N] " ans
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then apt-get install -y fail2ban; systemctl enable --now fail2ban; fi

mkdir -p /opt/upscale /opt/upscale/backups
echo "Done. Next: git clone <repo-url> /opt/upscale/app, then see docs/vps-deploy.md"
