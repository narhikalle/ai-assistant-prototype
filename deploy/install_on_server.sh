#!/usr/bin/env bash
set -euo pipefail

APP_DIR=/opt/adaptive-assistant
SRC_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SERVICE=adaptive-assistant

[ -d "$SRC_DIR/frontend/dist" ] || { echo "frontend/dist missing: run npm run build first"; exit 1; }

apt-get update -y
apt-get install -y python3 python3-venv nginx rsync

id -u assistant >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin assistant
mkdir -p "$APP_DIR"
# Keep the existing database and .env on updates
rsync -a --delete --exclude 'backend/prototype.db' --exclude 'backend/.env' --exclude '.venv' \
  "$SRC_DIR/" "$APP_DIR/"
[ -f "$APP_DIR/backend/.env" ] || cp "$APP_DIR/backend/.env.example" "$APP_DIR/backend/.env"

python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --quiet --upgrade pip
"$APP_DIR/.venv/bin/pip" install --quiet -r "$APP_DIR/backend/requirements.txt"
chown -R assistant:assistant "$APP_DIR"

cat > /etc/systemd/system/$SERVICE.service <<UNIT
[Unit]
Description=Adaptive AI assistant prototype (student project)
After=network.target

[Service]
User=assistant
WorkingDirectory=$APP_DIR/backend
ExecStart=$APP_DIR/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/nginx/sites-available/$SERVICE <<'NGINX'
server {
    listen 80 default_server;
    server_name _;
    client_max_body_size 2m;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 120s;
    }
}
NGINX
ln -sf /etc/nginx/sites-available/$SERVICE /etc/nginx/sites-enabled/$SERVICE
rm -f /etc/nginx/sites-enabled/default

systemctl daemon-reload
systemctl enable --now $SERVICE
systemctl restart $SERVICE
nginx -t && systemctl reload nginx
sleep 2
curl -fsS http://127.0.0.1:8000/api/health && echo && echo "Deployed. Open http://<instance public IP>/"
