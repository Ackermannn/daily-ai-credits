#!/usr/bin/env bash
# Trae CN 每日签到便捷入口
# 以本脚本所在目录定位 claim.py，避免硬编码绝对路径
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "${SCRIPT_DIR}/claim.py" "$@"
