#!/usr/bin/env bash
# Обратный прокси Supabase: nginx + HTTPS (Let's Encrypt). Ubuntu 22.04/24.04.
# Запуск:  curl -fsSL https://raw.githubusercontent.com/Wladman280/supabase-proxy/main/setup.sh | sudo bash
# Со своим доменом:  ... | sudo bash -s -- api.example.ru
# (домен должен уже указывать A-записью на IP сервера)
set -euo pipefail

UPSTREAM="omkwugadkrgeojxppcwl.supabase.co"
HOST="${1:-}"

if [ "$(id -u)" -ne 0 ]; then echo "Запустите через sudo"; exit 1; fi

IP="$(curl -4 -fsS --max-time 10 https://api.ipify.org || true)"
[ -z "$IP" ] && IP="$(hostname -I | awk '{print $1}')"
SSLIP="${IP//./-}.sslip.io"
if [ -z "$HOST" ]; then
  HOST="$SSLIP"
fi
# при своём домене сохраняем и адрес sslip.io (чтобы старые ссылки работали)
NAMES="$HOST"
CERT_ARGS=(-d "$HOST")
if [ "$HOST" != "$SSLIP" ]; then
  NAMES="$HOST $SSLIP"
  CERT_ARGS=(-d "$HOST" -d "$SSLIP")
fi
echo ">> IP: $IP"
echo ">> Адрес прокси: https://$HOST"

export DEBIAN_FRONTEND=noninteractive
apt-get -o DPkg::Lock::Timeout=600 update -y
apt-get -o DPkg::Lock::Timeout=600 install -y nginx certbot python3-certbot-nginx curl

cat > /etc/nginx/conf.d/00-ws-map.conf <<'CONF'
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}
limit_req_zone $binary_remote_addr zone=sbproxy:10m rate=30r/s;
CONF

cat > /etc/nginx/sites-available/supabase-proxy <<CONF
server {
    listen 80;
    listen [::]:80;
    server_name $NAMES;

    client_max_body_size 60m;

    # динамический DNS: адреса Supabase могут меняться
    resolver 1.1.1.1 8.8.8.8 valid=300s ipv6=off;
    resolver_timeout 5s;

    location = /healthz { return 200 "ok\n"; add_header Content-Type text/plain; }

    # Только нужные части Supabase
    location ~ ^/(auth|rest|storage|functions|graphql|realtime)/v1/ {
        limit_req zone=sbproxy burst=60 nodelay;
        set \$up $UPSTREAM;
        proxy_pass https://\$up;
        proxy_http_version 1.1;
        proxy_ssl_server_name on;
        proxy_ssl_name $UPSTREAM;
        proxy_set_header Host $UPSTREAM;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection \$connection_upgrade;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
        proxy_request_buffering off;
    }

    location / { return 404; }
}
CONF

ln -sf /etc/nginx/sites-available/supabase-proxy /etc/nginx/sites-enabled/supabase-proxy
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable --now nginx
systemctl reload nginx

if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow 80/tcp; ufw allow 443/tcp
fi

certbot --nginx "${CERT_ARGS[@]}" --non-interactive --agree-tos --expand \
  --register-unsafely-without-email --redirect

echo
echo "=== Проверка ==="
curl -fsS "https://$HOST/healthz" && echo "HTTPS: OK"
CODE=$(curl -s -o /dev/null -w '%{http_code}' "https://$HOST/auth/v1/health" -H "apikey: sb_publishable_GW4HzjgvIdtI_r1LZKk1cw_b7AoHL15" || true)
echo "Supabase через прокси (ожидается 200): $CODE"
echo
echo "ГОТОВО. Пришлите мне этот адрес: https://$HOST"
