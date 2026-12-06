#!/usr/bin/env python3
"""check_i18n.py — 校验中英文档镜像版与中文原版结构一致。

比较项（对每个文件对）：
  1. 代码围栏数量一致；
  2. 每个代码块的**内容逐字符一致**（代码、命令、路径、变量、退出码数字不译）；
  3. 各级标题数量一致（# / ## / ### ...）；
  4. 表格行数一致（以 `|` 开头的行）；
  5. 语言切换行存在。

不比较正文文字（那是翻译的自由度），只保证「结构不缩水、代码不漂移」。

用法：
  python3 scripts/check_i18n.py            # 从仓库根跑
  python3 scripts/check_i18n.py --repo DIR
退出码：0=全部通过；1=有不一致；2=文件缺失。
"""

import argparse
import os
import re
import sys

# (中文文件, 英文文件)
PAIRS = [
    ("README.md", "README.en.md"),
    ("AGENTS.md", "AGENTS.en.md"),
    ("SECURITY.md", "SECURITY.en.md"),
    ("workbuddy/README.md", "workbuddy/README.en.md"),
    ("workbuddy/AGENTS.md", "workbuddy/AGENTS.en.md"),
    ("trae/README.md", "trae/README.en.md"),
    ("trae/AGENTS.md", "trae/AGENTS.en.md"),
    ("qoder/README.md", "qoder/README.en.md"),
    ("qoder/AGENTS.md", "qoder/AGENTS.en.md"),
]

FENCE_RE = re.compile(r"^\s*```(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+\S")
TABLE_RE = re.compile(r"^\s*\|")


def read_lines(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read().splitlines()


def code_blocks(lines):
    """返回 (代码块列表, 围栏行数, 围栏语言标记列表)。"""
    blocks, langs = [], []
    cur = None
    fences = 0
    for line in lines:
        m = FENCE_RE.match(line)
        if m:
            fences += 1
            if cur is None:
                cur = []
                langs.append(m.group(1).strip())
            else:
                blocks.append("\n".join(cur))
                cur = None
            continue
        if cur is not None:
            cur.append(line)
    if cur is not None:  # 未闭合围栏：按块处理，便于报错
        blocks.append("\n".join(cur))
    return blocks, fences, langs


def heading_levels(lines):
    counts = {}
    for line in lines:
        m = HEADING_RE.match(line)
        if m:
            lvl = len(m.group(1))
            counts[lvl] = counts.get(lvl, 0) + 1
    return counts


def table_rows(lines):
    return sum(1 for line in lines if TABLE_RE.match(line))


def has_lang_switch(lines, zh_name, en_name):
    for line in lines[:8]:
        if zh_name in line and en_name in line:
            return True
    return False


def first_diff(a_blocks, b_blocks):
    for i, (a, b) in enumerate(zip(a_blocks, b_blocks), 1):
        if a != b:
            a_lines, b_lines = a.splitlines(), b.splitlines()
            for j in range(max(len(a_lines), len(b_lines))):
                al = a_lines[j] if j < len(a_lines) else "<缺失>"
                bl = b_lines[j] if j < len(b_lines) else "<缺失>"
                if al != bl:
                    return i, j + 1, al, bl
            return i, None, "", ""
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--quiet", action="store_true", help="只输出失败项与汇总")
    args = ap.parse_args()

    repo = os.path.abspath(args.repo)
    failures = 0
    missing = 0
    checked = 0

    print("中英文档一致性校验 / i18n consistency check")
    print("仓库 / repo: %s\n" % repo)

    for zh_rel, en_rel in PAIRS:
        zh_path, en_path = os.path.join(repo, zh_rel), os.path.join(repo, en_rel)
        if not os.path.isfile(zh_path) or not os.path.isfile(en_path):
            miss = [p for p in (zh_path, en_path) if not os.path.isfile(p)]
            print("[MISS] %s" % zh_rel)
            for p in miss:
                print("       缺失 / missing: %s" % os.path.relpath(p, repo))
            missing += 1
            continue

        checked += 1
        zh, en = read_lines(zh_path), read_lines(en_path)
        z_blocks, z_fences, z_langs = code_blocks(zh)
        e_blocks, e_fences, _ = code_blocks(en)
        z_head, e_head = heading_levels(zh), heading_levels(en)
        z_rows, e_rows = table_rows(zh), table_rows(en)

        problems = []
        if z_fences != e_fences:
            problems.append("代码围栏数 %d != %d" % (z_fences, e_fences))
        if len(z_blocks) != len(e_blocks):
            problems.append("代码块数 %d != %d" % (len(z_blocks), len(e_blocks)))
        elif z_blocks != e_blocks:
            d = first_diff(z_blocks, e_blocks)
            if d:
                idx, ln, a, b = d
                problems.append(
                    "代码块 #%d 第 %s 行不一致：zh=%r en=%r" % (idx, ln, a, b))
        if z_head != e_head:
            problems.append("标题各级数量 %s != %s" % (
                dict(sorted(z_head.items())), dict(sorted(e_head.items()))))
        if z_rows != e_rows:
            problems.append("表格行数 %d != %d" % (z_rows, e_rows))
        if not has_lang_switch(en, os.path.basename(zh_rel), os.path.basename(en_rel)):
            problems.append("英文版缺少语言切换行")

        if problems:
            failures += 1
            print("[FAIL] %s  <->  %s" % (zh_rel, en_rel))
            for p in problems:
                print("       - %s" % p)
        elif not args.quiet:
            print("[ OK ] %s  <->  %s  (fences=%d, headings=%s, table_rows=%d)" % (
                zh_rel, en_rel, z_fences, dict(sorted(z_head.items())), z_rows))

    total_files = 0
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        total_files += len(filenames)
    print("\n仓库文件总数（不含 .git）/ total files: %d" % total_files)

    print("\n汇总 / summary: checked=%d  fail=%d  missing=%d" % (checked, failures, missing))
    if failures == 0 and missing == 0:
        print("RESULT: PASS")
        return 0
    print("RESULT: FAIL")
    return 2 if missing else 1


if __name__ == "__main__":
    sys.exit(main())
