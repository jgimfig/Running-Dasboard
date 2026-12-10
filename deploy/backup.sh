#!/usr/bin/env bash
# Copia en este Mac los datos y la configuración del VPS. Hace como mucho una copia por semana
# (--force para hacerla ya). Cada copia es una carpeta completa; lo que no cambia no ocupa más.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
[ -f "$here/.env" ] && . "$here/.env"
: "${VPS:?Define VPS=usuario@servidor en deploy/.env}"
DEST="${BACKUP_DIR:-$HOME/Backups/running-vps}"
KEEP=8

mkdir -p "$DEST" && chmod 700 "$DEST"
if [ "${1:-}" != "--force" ] && [ -n "$(find "$DEST" -maxdepth 1 -name .ultima -mtime -7)" ]; then
  exit 0
fi
trap 'osascript -e "display notification \"Falló la copia de seguridad del VPS\" with title \"Running Dashboard\"" || true' ERR

last=$(find "$DEST" -maxdepth 1 -type d -name '20*' | sort | tail -n 1)
link=()
[ -n "$last" ] && link=(--link-dest="$last")
tmp="$DEST/.partial"
rm -rf "$tmp"

rsync -a ${link[@]+"${link[@]}"} -e "ssh -o BatchMode=yes -o ConnectTimeout=20" \
  --include='/running/' --include='/running/fit_raw/***' --include='/running/docker-compose.override.yml' \
  --include='/proxy/***' --exclude='*' "$VPS:apps/" "$tmp/"

new="$DEST/$(date +%Y-%m-%d_%H%M%S)"
mv "$tmp" "$new"
touch "$DEST/.ultima"
find "$DEST" -maxdepth 1 -type d -name '20*' | sort -r | tail -n +$((KEEP + 1)) | while read -r old; do
  rm -rf "$old"
done
echo "$(date '+%F %T') copia en $new: $(find "$new" -type f | wc -l | tr -d ' ') ficheros"
