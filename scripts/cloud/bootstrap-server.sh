#!/bin/sh
# One-time preparation of a fresh Ubuntu 24.04 cloud server, run with sudo (docs/CLOUD.md).
# Firewall allows SSH only, password logins off, automatic security updates, 2 GB swap,
# Docker Engine and Tailscale from their official apt repositories; the login user joins
# the docker group (log in again afterwards).
# Oracle Cloud images ship their own iptables firewall (only SSH open) and Oracle warns
# against ufw there, so on Oracle the script keeps that firewall and skips ufw.
set -eu
export DEBIAN_FRONTEND=noninteractive
test "$(id -u)" -eq 0 || { echo "run with sudo" >&2; exit 1; }
login_user="${SUDO_USER:-root}"
keys="$(getent passwd "$login_user" | cut -d: -f6)/.ssh/authorized_keys"
test -s "$keys" || { echo "add your SSH key for $login_user first" >&2; exit 1; }
oracle=0
if [ "$(cat /run/cloud-init/cloud-id 2>/dev/null)" = "oracle" ] || [ -f /etc/iptables/rules.v4 ]; then
  oracle=1
fi
apt-get update
apt-get -y upgrade
apt-get -y install ca-certificates curl git unattended-upgrades
dpkg-reconfigure -f noninteractive unattended-upgrades

# SSH: keys only.
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' \
  > /etc/ssh/sshd_config.d/10-geoklimat.conf
systemctl reload ssh

# Firewall: only SSH in. Docker publishes nothing outside 127.0.0.1 (compose.cloud.yaml).
if [ "$oracle" -eq 1 ]; then
  echo "Oracle image: keeping its iptables firewall (/etc/iptables/rules.v4), no ufw."
else
  apt-get -y install ufw
  ufw default deny incoming
  ufw default allow outgoing
  ufw allow OpenSSH
  ufw --force enable
fi

# Swap for peaks of the worker on a 4 GB machine.
if [ ! -e /swapfile ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# Docker Engine (https://docs.docker.com/engine/install/ubuntu/).
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
. /etc/os-release
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
printf '{"log-driver":"local","log-opts":{"max-size":"20m","max-file":"3"}}\n' > /etc/docker/daemon.json
systemctl restart docker

# Tailscale (https://tailscale.com/kb/1031/install-linux); login is a separate step.
curl -fsSL "https://pkgs.tailscale.com/stable/ubuntu/$VERSION_CODENAME.noarmor.gpg" \
  -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL "https://pkgs.tailscale.com/stable/ubuntu/$VERSION_CODENAME.tailscale-keyring.list" \
  -o /etc/apt/sources.list.d/tailscale.list
apt-get update
apt-get -y install tailscale

[ "$login_user" = root ] || usermod -aG docker "$login_user"
echo "Server ready. Log out and in again, then docs/CLOUD.md, step 2."
