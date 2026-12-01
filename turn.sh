#!/usr/bin/env bash
# TURN-сервер (coturn) на том же сервере. Ubuntu 22.04/24.04.
# Запуск:  curl -fsSL https://raw.githubusercontent.com/Wladman280/supabase-proxy/main/turn.sh | sudo bash
set -euo pipefail

TURN_USER="dsstudio"
TURN_PASS="Nl2LdL3nTKkjkSl8A7akNo8P"
MIN_PORT=49160
MAX_PORT=49400

if [ "$(id -u)" -ne 0 ]; then echo "Запустите через sudo"; exit 1; fi

IP="$(curl -4 -fsS --max-time 10 https://api.ipify.org || true)"
[ -z "$IP" ] && IP="$(hostname -I | awk '{print $1}')"
LOCAL="$(hostname -I | awk '{print $1}')"
echo ">> Публичный IP: $IP (локальный: $LOCAL)"

export DEBIAN_FRONTEND=noninteractive
apt-get -o DPkg::Lock::Timeout=600 update -y
apt-get -o DPkg::Lock::Timeout=600 install -y coturn

EXT="$IP"
[ "$LOCAL" != "$IP" ] && EXT="$IP/$LOCAL"

cat > /etc/turnserver.conf <<CONF
listening-port=3478
listening-ip=0.0.0.0
external-ip=$EXT
min-port=$MIN_PORT
max-port=$MAX_PORT
realm=dsstudio
fingerprint
lt-cred-mech
user=$TURN_USER:$TURN_PASS
# ограничения, чтобы сервером не пользовались посторонние
user-quota=6
total-quota=60
max-bps=3000000
bps-capacity=40000000
stale-nonce=600
no-multicast-peers
no-cli
no-tlsv1
no-tlsv1_1
denied-peer-ip=0.0.0.0-0.255.255.255
denied-peer-ip=10.0.0.0-10.255.255.255
denied-peer-ip=100.64.0.0-100.127.255.255
denied-peer-ip=127.0.0.0-127.255.255.255
denied-peer-ip=169.254.0.0-169.254.255.255
denied-peer-ip=172.16.0.0-172.31.255.255
denied-peer-ip=192.168.0.0-192.168.255.255
simple-log
log-file=/var/log/turnserver.log
CONF

if [ -f /etc/default/coturn ]; then
  sed -i 's/^#\?TURNSERVER_ENABLED=.*/TURNSERVER_ENABLED=1/' /etc/default/coturn
fi

if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow 3478/tcp; ufw allow 3478/udp; ufw allow $MIN_PORT:$MAX_PORT/udp
fi

systemctl enable coturn
systemctl restart coturn
sleep 2
systemctl is-active coturn && echo "TURN: запущен на $IP:3478"
echo "ГОТОВО"
