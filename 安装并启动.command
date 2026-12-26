#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ ! -x .venv/bin/python ]]; then
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "请安装 Python 3.11 或更高版本")'
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -r requirements.txt
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
  echo "视频环拍功能需要 ffmpeg 和 ffprobe。其他功能可以直接使用。"
fi
exec .venv/bin/python -B studio.py serve
