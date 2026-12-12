#!/usr/bin/env bash
# Serverda: domen uchun nginx sayti va Let's Encrypt sertifikati (sudo parolini so'raydi).
#   bash deploy/nginx.sh api.cosmetics.memortech.uz
# Har domen — alohida sayt fayli (nomi = domen), boshqa saytlarga tegmaydi. API konteyneri
# 127.0.0.1:$API_PORT da (standart 8200). Qayta ishga tushirish xavfsiz.
set -Eeuo pipefail

DOMAIN="${1:?Domen kerak: bash deploy/nginx.sh <domen>}"
PORT="${API_PORT:-8200}"
SITE="$DOMAIN"

conf="$(mktemp)"
cat > "$conf" <<'EOF'
server {
    listen 80;
    server_name __DOMAIN__;
    client_max_body_size 600m;
    access_log /var/log/nginx/korea-cosmetics.access.log;

    location / {
        proxy_pass http://127.0.0.1:__PORT__;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_request_buffering off;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }
}
EOF
sed -i "s/__DOMAIN__/${DOMAIN}/; s/__PORT__/${PORT}/" "$conf"

sudo -v
sudo install -m 0644 "$conf" "/etc/nginx/sites-available/$SITE"
rm -f "$conf"
sudo ln -sf "/etc/nginx/sites-available/$SITE" "/etc/nginx/sites-enabled/$SITE"
sudo nginx -t
sudo systemctl reload nginx
sudo certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --redirect \
    --keep-until-expiring --register-unsafely-without-email
echo "TAYYOR: https://${DOMAIN}"
