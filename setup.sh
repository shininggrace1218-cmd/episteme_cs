#!/usr/bin/env sh
# macOS/Linux 설치. 이 폴더의 .venv 에만 설치한다.
set -eu
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Python 3.11 이상이 필요합니다."; exit 1; }
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -q --require-hashes -r requirements.lock
.venv/bin/python -m pip install --disable-pip-version-check -q --no-deps -e .
.venv/bin/python -m episteme --version
[ "${1:-}" = "--no-prompt" ] || [ -f .local/workspace.json ] || .venv/bin/python -m episteme init
echo "설치를 마쳤습니다. ./start.sh 를 실행하세요."
