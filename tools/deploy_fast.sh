#!/bin/bash
# Быстрый деплой: собираем сайт локально и отдаём платформе готовый docs.
# Платформа не запускает python/pip — только раздаёт статику, поэтому сборка
# не может залипнуть на PyPI и не упирается в 15-минутный таймаут её билдера.
#
#   tools/deploy_fast.sh            # локальная сборка + деплой в прод
#   tools/deploy_fast.sh --no-build # без пересборки, если docs уже собран
set -euo pipefail
cd "$(dirname "$0")/.."
export NRZ_WORKSPACE=${NRZ_WORKSPACE:-nplx}

if [ "${1:-}" != "--no-build" ]; then
  echo "== сборка локально"
  /usr/bin/python3 build.py --theme editorial --out docs --strict-images
fi

if [ -n "$(git status --porcelain docs build.py static content 2>/dev/null)" ]; then
  echo "== коммит собранного сайта"
  git add -A build.py docs static content
  git commit -q -m "build: сборка для деплоя $(date '+%d.%m %H:%M')" || true
  git push -q || true
fi

echo "== деплой без сборки на платформе"
nrz deploy --prod --skip-build --skip-install --verify --wait-timeout 600
