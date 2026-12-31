#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Install Python 3.10 or newer from python.org first."
  read -r -p "Press Enter to close."
  exit 1
fi
python3 -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10+ required"'
if [ ! -f "$HOME/.vcloud/config.json" ]; then
  echo "Choose an existing folder to share. Do not choose your entire home directory."
  read -r -p "Folder path (example /Volumes/MyDisk/VCloud): " ROOT
  python3 server.py init --root "$ROOT" --username vishal
fi
echo "VCloud runs on this Mac only by default. Press Control+C to stop."
(sleep 1; open "http://127.0.0.1:8787/") &
python3 server.py serve
