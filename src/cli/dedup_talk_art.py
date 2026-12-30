#!/usr/bin/env python3
"""清理 talk_art 表的重复话术，并列出标题被截断的条目。

规则：
- 重复判定：content 归一化后相同（统一换行写法、去掉所有空白、把
  xing/se/qing 等拼音替代还原成汉字）。
- 重复组只保留一行：优先保留标题未被截断的行，其次 id 最小。
- 标题截断判定：
  1) 重复组内，某行标题是另一行标题的严格前缀（显示宽度 >= 10）——被截断；
  2) 不在重复组内，标题显示宽度 10~12.5、不以标点结尾，且是自身内容的
     真前缀（后面还有内容）——疑似截断。
- 删除策略：截断且重复的行删掉；截断但不重复的行保留。
  默认只预览（dry-run），加 --apply 才真正写入数据库。
"""

import argparse
import os
import re
import shutil
import sqlite3
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# 允许直接 `python src/cli/dedup_talk_art.py` 运行
if __package__ in (None, "") and not getattr(sys, "frozen", False):
    _ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if _ROOT not in sys.path:
        sys.path.insert(0, _ROOT)

from src.backend.db import default_db_path

PINYIN_MAP = {
    "xing": "性",
    "qing": "情",
    "se": "色",
    "mo": "摸",
    "pi": "屁",
    "nei": "内",
    "shi": "湿",
    "tian": "舔",
    "jing": "精",
    "kai": "开",
    "xiong": "胸",
    "liu": "流",
    "ying": "硬",
    "min": "敏",
    "tuo": "脱",
    "sao": "骚",
    "tao": "套",
    "yin": "阴",
    "she": "舌",
    "si": "屎",
    "pao": "炮",
    "wei": "猥",
    "huo": "惑",
    "qian": "嵌",
    "han": "汉",
    "you": "诱",
    "xiao": "小",
    "ma": "码",
    "shang": "上",
    "duo": "逗",
    "chu": "处",
    "x": "性",
    "m": "咪",
    "c": "处",
    "t": "脱",
    "i": "爱",
}
# 拼音 token 的多种汉字写法（如 yin 同时对应 阴/淫），归一到主写法便于比较
CHAR_ALIASES = {"淫": "阴"}
_PINYIN_RE = re.compile(
    r"(?<![A-Za-z])(" + "|".join(sorted(PINYIN_MAP, key=len, reverse=True)) + r")(?![A-Za-z])",
    re.IGNORECASE,
)
_WS_RE = re.compile(r"\s+")
_END_PUNCT_RE = re.compile(r"[。！？!?：:）)~～，,\.…]$")

TRUNC_MIN_WIDTH = 10
TRUNC_MAX_WIDTH = 12.5


def normalize_content(text):
    text = (text or "").replace("\\n", "\n")
    text = _PINYIN_RE.sub(lambda m: PINYIN_MAP[m.group(1).lower()], text)
    for src, dst in CHAR_ALIASES.items():
        text = text.replace(src, dst)
    return _WS_RE.sub("", text)


def display_width(text):
    return sum(0.5 if ord(ch) < 128 else 1 for ch in text)


def group_duplicates(rows, per_category=False):
    groups = defaultdict(list)
    for row in rows:
        key = normalize_content(row["content"])
        if per_category:
            key = (key, row["pasterCatName"])
        groups[key].append(row)
    return [g for g in groups.values() if len(g) > 1]


def truncated_in_group(group):
    titles = {row["id"]: (row["title"] or "").strip() for row in group}
    flagged = set()
    for rid, title in titles.items():
        if not title or display_width(title) < TRUNC_MIN_WIDTH:
            continue
        if any(other != title and other.startswith(title) for other in titles.values()):
            flagged.add(rid)
    return flagged


def looks_truncated(title, content):
    title = (title or "").strip()
    if not title or _END_PUNCT_RE.search(title):
        return False
    if not TRUNC_MIN_WIDTH <= display_width(title) <= TRUNC_MAX_WIDTH:
        return False
    tn, cn = normalize_content(title), normalize_content(content)
    pos = cn.find(tn)
    return pos >= 0 and pos + len(tn) < len(cn)


@dataclass
class DedupPlan:
    total_rows: int = 0
    group_count: int = 0
    keepers: list = field(default_factory=list)
    deleted_ids: list = field(default_factory=list)
    truncated_deleted_ids: list = field(default_factory=list)
    truncated_kept_ids: list = field(default_factory=list)


def plan_dedup(rows, per_category=False):
    groups = group_duplicates(rows, per_category=per_category)
    deleted, trunc_deleted, trunc_kept = set(), set(), set()
    keepers = []
    grouped_ids = set()

    for group in groups:
        trunc = truncated_in_group(group)
        keeper = min(group, key=lambda r: (r["id"] in trunc, r["id"]))
        keepers.append(keeper["id"])
        if keeper["id"] in trunc:
            trunc_kept.add(keeper["id"])
        for row in group:
            grouped_ids.add(row["id"])
            if row["id"] == keeper["id"]:
                continue
            deleted.add(row["id"])
            if row["id"] in trunc:
                trunc_deleted.add(row["id"])

    for row in rows:
        if row["id"] not in grouped_ids and looks_truncated(row["title"], row["content"]):
            trunc_kept.add(row["id"])

    return DedupPlan(
        total_rows=len(rows),
        group_count=len(groups),
        keepers=sorted(keepers),
        deleted_ids=sorted(deleted),
        truncated_deleted_ids=sorted(trunc_deleted),
        truncated_kept_ids=sorted(trunc_kept),
    )


def load_rows(conn):
    cur = conn.execute("SELECT id, title, content, pasterCatName FROM talk_art ORDER BY id")
    return [
        {"id": i, "title": t, "content": c, "pasterCatName": cat}
        for i, t, c, cat in cur.fetchall()
    ]


def apply_dedup(db_path, plan, backup=True):
    db_path = Path(db_path)
    backup_path = None
    if backup:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = db_path.with_name(f"{db_path.name}.{stamp}.bak")
        shutil.copy2(db_path, backup_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executemany("DELETE FROM talk_art WHERE id = ?", [(i,) for i in plan.deleted_ids])
        conn.commit()
    finally:
        conn.close()
    return backup_path


def print_report(db_path, plan, rows):
    by_id = {r["id"]: r for r in rows}
    print(f"数据库: {db_path}")
    print(f"总行数: {plan.total_rows}")
    print(f"重复组: {plan.group_count}")
    print(f"将删除: {len(plan.deleted_ids)} 行")
    print(f"  其中 截断且重复（删除）: {len(plan.truncated_deleted_ids)} 行")
    print(f"截断但不重复（保留）: {len(plan.truncated_kept_ids)} 行")

    all_trunc = sorted(set(plan.truncated_deleted_ids) | set(plan.truncated_kept_ids))
    if all_trunc:
        print(f"\n截断标题列表（共 {len(all_trunc)} 条，[删]=截断且重复，[留]=截断但不重复）:")
        deleted_set = set(plan.truncated_deleted_ids)
        for i in all_trunc:
            r = by_id[i]
            mark = "删" if i in deleted_set else "留"
            print(f"[{mark}] {i}\t{r['title']}\t({r['pasterCatName']})")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="dedup_talk_art", description="清理 talk_art 重复话术")
    parser.add_argument("--db", default=default_db_path(), help="SQLite 数据库路径")
    parser.add_argument("--apply", action="store_true", help="真正删除（默认只预览）")
    parser.add_argument("--per-category", action="store_true", help="只在同一分类内去重")
    parser.add_argument("--no-backup", action="store_true", help="--apply 时不备份数据库文件")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    conn = sqlite3.connect(args.db)
    try:
        rows = load_rows(conn)
    finally:
        conn.close()

    plan = plan_dedup(rows, per_category=args.per_category)
    print_report(args.db, plan, rows)

    if args.apply and plan.deleted_ids:
        backup = apply_dedup(args.db, plan, backup=not args.no_backup)
        print(f"\n已删除 {len(plan.deleted_ids)} 行" + (f"，备份: {backup}" if backup else ""))
    elif not args.apply:
        print("\n（预览模式，未修改数据库；加 --apply 执行删除）")


if __name__ == "__main__":
    main()
