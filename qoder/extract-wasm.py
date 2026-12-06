#!/usr/bin/env python3
"""
extract-wasm.py — 从 Qoder CLI 单文件可执行文件中提取 qoder_auth.wasm。

背景：Qoder CN CLI 是 Bun 打包的单文件可执行；其内置的 WASM 解密模块
（qoder_auth.wasm）以连续 base64 字符串内嵌在二进制里。本脚本：

  1. 读取 CLI 二进制，定位以 wasm 头 base64（``AGFzbQEAAAA``，即
     ``\\0asm\\x01\\x00\\x00\\x00`` 的 base64）开头的候选串；
  2. 从锚点向后取连续 base64 字符，base64 解码；
  3. 校验解码结果是合法 wasm：魔数 + 版本号可识别，section 结构能完整走完，
     且导出表含 ``credential_storage_decrypt``；
  4. 命中即写出到 ``<脚本目录>/wasm/qoder_auth.wasm``。

不硬编码字节偏移：换机、CLI 版本升级后只要内嵌方式不变即可复用。

CLI 路径解析顺序：命令行第一个参数 > ``QODER_CLI`` 环境变量 >
``~/.local/bin/qoderclicn`` > glob ``~/.qoder-cn/bin/qoderclicn/qoderclicn-*``。

仅使用 Python 标准库。

退出码：0=提取成功；1=未找到合法 wasm；2=CLI 二进制缺失 / 不可读。
"""

import base64
import binascii
import glob
import os
import sys
from pathlib import Path

# wasm 魔数 \0asm 与版本号 1
WASM_MAGIC = b"\x00asm"
WASM_VERSION = b"\x01\x00\x00\x00"
# WASM_MAGIC + WASM_VERSION 的 base64 前缀（锚点）
B64_MAGIC = b"AGFzbQEAAAA"
# 导出表中必须存在的函数名（wasm-bindgen 解密入口）
REQUIRED_EXPORT = "credential_storage_decrypt"
# wasm 导出段 section id
EXPORT_SECTION_ID = 7

# 标准 base64 字母表（含填充 =）
B64_ALPHABET = set(
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
)

SCRIPT_DIR = Path(__file__).resolve().parent
OUT_WASM = SCRIPT_DIR / "wasm" / "qoder_auth.wasm"


def resolve_cli(argv):
    """按优先级解析 CLI 可执行文件路径；返回路径（可能不存在，交由主流程判）。"""
    if argv:
        return argv[0]
    env = os.environ.get("QODER_CLI", "").strip()
    if env:
        return env
    symlink = os.path.expanduser("~/.local/bin/qoderclicn")
    if os.path.isfile(symlink) and os.access(symlink, os.X_OK):
        return symlink
    for cand in sorted(glob.glob(os.path.expanduser(
            "~/.qoder-cn/bin/qoderclicn/qoderclicn-*"))):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return symlink


def read_u32_leb128(data, pos):
    """读取 unsigned LEB128 u32，返回 (value, new_pos)；越界 / 溢出抛 ValueError。"""
    result = 0
    shift = 0
    start = pos
    while pos < len(data):
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            if shift > 35:
                raise ValueError("LEB128 overflow")
            return result, pos
        shift += 7
        if pos - start > 10:
            raise ValueError("LEB128 too long")
    raise ValueError("truncated LEB128")


def validate_wasm(data):
    """校验 wasm 魔数 / 版本并走完 section 结构；返回导出名称集合，失败返回 None。"""
    if len(data) < 8:
        return None
    if data[:4] != WASM_MAGIC or data[4:8] != WASM_VERSION:
        return None

    pos = 8
    exports = set()
    try:
        while pos < len(data):
            section_id = data[pos]
            pos += 1
            size, pos = read_u32_leb128(data, pos)
            end = pos + size
            if end > len(data):
                return None

            if section_id == EXPORT_SECTION_ID:
                count, p = read_u32_leb128(data, pos)
                for _ in range(count):
                    name_len, p = read_u32_leb128(data, p)
                    name = data[p:p + name_len]
                    p += name_len
                    if p > end:
                        return None
                    try:
                        exports.add(name.decode("utf-8"))
                    except UnicodeDecodeError:
                        pass
                    p += 1  # 导出种类（function / table / memory / global）
                    _, p = read_u32_leb128(data, p)  # 导出索引
                if p != end:
                    return None
            pos = end
    except ValueError:
        return None
    return exports


def extract_wasm(data):
    """在 CLI 二进制里扫描候选 base64 串，返回首个校验通过的 wasm 字节串。"""
    pos = 0
    data_len = len(data)
    while True:
        idx = data.find(B64_MAGIC, pos)
        if idx < 0:
            return None
        end = idx
        while end < data_len and data[end] in B64_ALPHABET:
            end += 1
        candidate = data[idx:end]
        pos = idx + len(B64_MAGIC)

        # base64 长度需为 4 的倍数；尾部残缺部分丢弃
        remainder = len(candidate) % 4
        if remainder:
            candidate = candidate[:len(candidate) - remainder]
        if not candidate:
            continue
        try:
            decoded = base64.b64decode(candidate, validate=False)
        except (binascii.Error, ValueError):
            continue
        if not decoded:
            continue

        exports = validate_wasm(decoded)
        if exports is not None and REQUIRED_EXPORT in exports:
            return decoded
    return None


def main(argv):
    cli = resolve_cli(argv[1:])
    if not os.path.isfile(cli):
        print("ERROR: CLI 二进制不存在或不可执行：%s" % cli, file=sys.stderr)
        return 2
    if not os.access(cli, os.R_OK):
        print("ERROR: CLI 二进制不可读：%s" % cli, file=sys.stderr)
        return 2

    try:
        data = Path(cli).read_bytes()
    except OSError as exc:
        print("ERROR: 读取 CLI 二进制失败：%s" % exc, file=sys.stderr)
        return 2

    wasm = extract_wasm(data)
    if wasm is None:
        print("ERROR: 未在 CLI 中找到合法的 qoder_auth.wasm"
              "（校验：魔数 + section 结构 + 导出 %s）" % REQUIRED_EXPORT,
              file=sys.stderr)
        return 1

    OUT_WASM.parent.mkdir(parents=True, exist_ok=True)
    OUT_WASM.write_bytes(wasm)
    os.chmod(OUT_WASM, 0o644)
    print("OK: 写出 %s（%d 字节；导出含 %s）"
          % (OUT_WASM, len(wasm), REQUIRED_EXPORT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
