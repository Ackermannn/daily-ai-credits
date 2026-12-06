#!/usr/bin/env bash
#
# extract-wasm.sh — 薄封装：调用同目录 extract-wasm.py 从 Qoder CLI 提取
# qoder_auth.wasm。参数透传（第一个参数可指定 CLI 路径）。
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$SCRIPT_DIR/extract-wasm.py" "$@"
