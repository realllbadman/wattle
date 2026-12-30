#!/usr/bin/env bash
# Installs the shop on the server. Safe to run again.
#   sudo DOMAIN=yourdomain.com bash deploy/deploy.sh
# Only touches this shop: /opt/wattle, the "wattle" service and its own nginx file.
set -euo pipefail
DOMAIN="${DOMAIN:?Run it like this: sudo DOMAIN=yourdomain.com bash deploy/deploy.sh}"
APP=/opt/wattle; PORT="${PORT:-8014}"; SVC=wattle
stop() { echo "STOPPED: $*"; exit 1; }
cd "$APP"

if ss -ltnH "sport = :$PORT" | grep -q . && ! systemctl is-active --quiet "$SVC"; then
  stop "port $PORT is used by another program. Pick a free one and add PORT=8015 to the command."
fi
[ -f .env ] || stop ".env is missing. Copy it from your computer first (see DEPLOY.md)."
val() { grep -E "^$1=" .env | tail -1 | cut -d= -f2-; }
for k in SMTP_USER SMTP_PASSWORD OWNER_EMAIL BUSINESS_EMAIL PAYMENT_METHODS SHIP_STANDARD; do
  [ -n "$(val $k)" ] || stop "$k is empty in .env."
done
case "$(val ADMIN_PASSWORD)" in ""|change-me) stop "set ADMIN_PASSWORD in .env." ;; esac
if grep -qiE '^(SALE_NAME|SHIP_[A-Z]+_TIME)=.*sample' .env; then stop ".env still has sample values."; fi
for f in terms privacy; do ! grep -q "TO DO" "content/$f.md" || stop "content/$f.md still needs your text."; done

[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -r requirements.txt
.venv/bin/python scripts/check_catalog.py --live || stop "the product list isn't ready."

sed "s#--port [0-9]*#--port $PORT#" deploy/wattle.service > "/etc/systemd/system/$SVC.service"
chown -R www-data:www-data "$APP"; chmod 640 .env
systemctl daemon-reload; systemctl enable -q "$SVC"; systemctl restart "$SVC"
for _ in $(seq 20); do curl -sf -o /dev/null "http://127.0.0.1:$PORT/" && up=1 && break; sleep 1; done
[ "${up:-}" ] || { journalctl -u "$SVC" -n 30 --no-pager; stop "the shop didn't start."; }

conf=nginx.conf; [ -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ] && conf=nginx-ssl.conf
site="/etc/nginx/sites-available/$SVC"; [ -f "$site" ] && cp "$site" "/root/$SVC-nginx.bak"
sed -e "s/DOMAIN/$DOMAIN/g" -e "s#127.0.0.1:8014#127.0.0.1:$PORT#" "deploy/$conf" > "$site"
ln -sfn "$site" "/etc/nginx/sites-enabled/$SVC"
if ! nginx -t; then rm "/etc/nginx/sites-enabled/$SVC"; stop "nginx didn't accept the settings, so this site was left off. Other sites weren't changed."; fi
systemctl reload nginx
echo "DONE: the shop is running for $DOMAIN ($conf)."
[ "$conf" = nginx-ssl.conf ] || echo "Next: get the HTTPS certificate (DEPLOY.md, step 5), then run this again."
