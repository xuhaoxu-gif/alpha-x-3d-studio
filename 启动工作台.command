#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ ! -x .venv/bin/python ]]; then
  echo "请先按 README.md 的步骤创建 .venv 并安装依赖。"
  exit 1
fi
exec .venv/bin/python -B studio.py serve
