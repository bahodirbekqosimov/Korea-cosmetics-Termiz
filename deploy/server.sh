#!/usr/bin/env bash
# Test server: postgres, redis, api, bot va worker docker'da (compose'siz). Qayta ishga tushirish
# xavfsiz: baza va media volume'larda qoladi, image qayta yig'iladi, migratsiya bajariladi.
#   PUBLIC_URL=https://api.cosmetics.memortech.uz bash deploy/server.sh
# Birinchi marta .env maxfiy qiymatlar bilan serverning o'zida yaratiladi (chmod 600).
set -Eeuo pipefail
cd "$(dirname "$0")/.."

NET=kct-net
IMG=kct-api:test
PORT="${API_PORT:-8200}"
rand() { python3 -c "import secrets; print(secrets.token_urlsafe(32))"; }

if [[ ! -f .env ]]; then
    umask 077
    pg="$(rand)"
    cat > .env <<EOF
ENVIRONMENT=staging
POSTGRES_USER=kct
POSTGRES_PASSWORD=${pg}
POSTGRES_DB=kct
DATABASE_URL=postgresql+asyncpg://kct:${pg}@kct-postgres:5432/kct
REDIS_URL=redis://kct-redis:6379/0
JWT_SECRET=$(rand)$(rand)
MEDIA_ROOT=/data/media
MEDIA_BASE_URL=${PUBLIC_URL:-}/media
BOT_TOKEN=
WEBAPP_URL=
ADMIN_PANEL_URL=
ADMIN_CHAT_ID=
EOF
    echo ".env yaratildi: BOT_TOKEN va boshqa qiymatlarni to'ldiring."
fi

docker network inspect "$NET" >/dev/null 2>&1 || docker network create "$NET" >/dev/null
docker volume create kct-pgdata >/dev/null
docker volume create kct-media >/dev/null

start_once() {  # nomi, keyin docker run argumentlari
    local name="$1"
    shift
    docker ps -a --format '{{.Names}}' | grep -qx "$name" \
        || docker run -d --name "$name" --network "$NET" --restart unless-stopped "$@" >/dev/null
    docker start "$name" >/dev/null
}
start_once kct-postgres --env-file .env -v kct-pgdata:/var/lib/postgresql postgres:18
start_once kct-redis redis:7-alpine redis-server --save "" --appendonly no

echo "PostgreSQL kutilmoqda..."
for _ in $(seq 1 60); do
    docker exec kct-postgres pg_isready -U kct -d kct >/dev/null 2>&1 && break
    sleep 2
done

echo "Image yig'ilmoqda..."
docker build -q -t "$IMG" . >/dev/null
echo "Migratsiya..."
docker run --rm --network "$NET" --env-file .env "$IMG" alembic upgrade head

app=(--network "$NET" --restart unless-stopped --env-file .env -v kct-media:/data/media)
for name in kct-api kct-bot kct-worker; do docker rm -f "$name" >/dev/null 2>&1 || true; done
docker run -d --name kct-api "${app[@]}" -p "127.0.0.1:${PORT}:8000" "$IMG" >/dev/null
docker run -d --name kct-bot "${app[@]}" "$IMG" python -m app.bot >/dev/null
docker run -d --name kct-worker "${app[@]}" "$IMG" python -m app.worker >/dev/null

for _ in $(seq 1 30); do
    curl -fsS "http://127.0.0.1:${PORT}/healthz" >/dev/null 2>&1 && break
    sleep 2
done
curl -fsS "http://127.0.0.1:${PORT}/healthz" && echo
echo "TAYYOR: ${PUBLIC_URL:-http://127.0.0.1:${PORT}}/docs"
