#!/usr/bin/env bash
# Programa la copia en macOS: lo intenta cada día a las 13:00 y al iniciar sesión, y copia si la
# última tiene más de 7 días. Para quitarlo: launchctl bootout gui/$UID/local.running-vps-backup
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
[ -f "$here/.env" ] && . "$here/.env"
DEST="${BACKUP_DIR:-$HOME/Backups/running-vps}"
label=local.running-vps-backup
plist="$HOME/Library/LaunchAgents/$label.plist"
mkdir -p "$DEST" "$HOME/Library/LaunchAgents"
cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$here/backup.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>13</integer><key>Minute</key><integer>0</integer></dict>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$DEST/backup.log</string>
  <key>StandardErrorPath</key><string>$DEST/backup.log</string>
</dict></plist>
PLIST
launchctl bootout "gui/$UID/$label" 2>/dev/null || true
launchctl bootstrap "gui/$UID" "$plist"
echo "Programada. Registro en $DEST/backup.log"
