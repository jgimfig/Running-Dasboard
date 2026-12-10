#!/usr/bin/env bash
# Despliega en producción lo que hay en origin/main. Uso, desde el Mac: ./deploy/deploy.sh
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] && . ./.env
: "${VPS:?Define VPS=usuario@servidor en deploy/.env}"

ssh "$VPS" 'bash -s' <<'REMOTE'
set -euo pipefail

healthy() {
  for _ in $(seq 1 60); do
    curl -fs -o /dev/null -m 5 http://127.0.0.1:8050/ && return 0
    [ "$(docker inspect -f '{{.RestartCount}}' running-dashboard)" -gt 2 ] && return 1
    sleep 5
  done
  return 1
}

main() {
  cd ~/apps/running
  exec 9>/tmp/deploy-running.lock
  flock -n 9 || { echo "Ya hay un despliegue en marcha"; exit 1; }

  # Copia rápida en el servidor de lo que se edita desde la web
  mkdir -p ~/backups && chmod 700 ~/backups
  tar -czf ~/backups/datos-$(date +%Y%m%d-%H%M%S).tgz --ignore-failed-read \
    -C fit_raw activity_tags.json training_plan.json
  ls -t ~/backups/datos-*.tgz | tail -n +11 | xargs -r rm --

  git fetch -q origin main
  git merge -q --ff-only origin/main
  sha=$(git rev-parse --short HEAD)
  echo "Desplegando $sha: $(git log -1 --format=%s)"

  docker tag "$(docker inspect -f '{{.Image}}' running-dashboard)" running-dashboard:previous
  docker compose build -q
  docker tag running-dashboard:latest "running-dashboard:$sha"
  docker compose up -d

  if ! healthy; then
    docker compose logs --tail 30
    docker tag running-dashboard:previous running-dashboard:latest
    docker compose up -d --no-build --force-recreate
    healthy && echo "FALLÓ $sha: restaurada la versión anterior" || echo "ATENCIÓN: la versión anterior tampoco arranca"
    exit 1
  fi
  echo "Desplegado $sha"

  # Conservar solo las 3 últimas imágenes marcadas con commit
  docker images running-dashboard --format '{{.Tag}}' | { grep -Evx 'latest|previous' || true; } \
    | tail -n +4 | xargs -r -I{} docker rmi running-dashboard:{} >/dev/null
}
main </dev/null
REMOTE
