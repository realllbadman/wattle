#!/usr/bin/env bash
# Saves orders and uploaded photos to backups/. Keeps the newest 30 of each.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups; chmod 700 backups; d=$(date +%F-%H%M)
python3 - "backups/wattle-$d.db" <<'P'
import sqlite3, sys
src, dst = sqlite3.connect("file:wattle.db?mode=ro", uri=True), sqlite3.connect(sys.argv[1])
src.backup(dst)
P
tar czf "backups/uploads-$d.tgz" static/uploads
for p in wattle uploads; do ls -1t backups/$p-* | tail -n +31 | xargs -r rm --; done
echo "Saved backups/wattle-$d.db"
