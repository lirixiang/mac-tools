#!/usr/bin/env python3
"""把 speechb 远端抓取数据 (speechb_dump.sqlite) 合并进本地 SweetNothings.db 的 talk_art 表。

合并规则（按归一化文本 + 模糊相似度配对）：
1. 远端与本地完全一致 -> 跳过。
2. 远端独有（相似度 < 0.85）-> 新增插入（id 从本地 max(id)+1 开始）。
3. 本地是远端的删减版（本地归一化文本是远端的子序列，即本地少了内容）
   或两侧是小改版（相似度 >= 0.85 但不互相包含）-> 用远端标题/内容更新本地行（保留本地 id、分类）。
4. 远端是本地删减版（远端归一化文本是本地子序列，本地更全）-> 跳过，不改。

分类映射：远端分类名 -> 本地 pasterCatName（本地存在错别字/拼音变体名），
找不到对应的远端分类（如 情感语录、聊天话题）直接用远端分类名新建分类。

默认只预览（dry-run），加 --apply 才写库（写前自动备份为 *.bak）。

用法：
    python scripts/merge_speechb.py                    # 预览
    python scripts/merge_speechb.py --apply            # 执行合并
"""
import argparse
import difflib
import os
import re
import shutil
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

# 允许直接 `python scripts/merge_speechb.py` 运行
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.cli.dedup_talk_art import normalize_content

FUZZY_THRESHOLD = 0.85

# 远端分类名 -> 本地 pasterCatName（仅本地不存在同名分类时需要）
CATEGORY_MAP = {
    "文字进挪": "文字进逻",
    "框架与拉伸": "框架与延伸",
    "进挪与升级": "进逻与升级",
    "废物测试应对": "废测应对",
}


def norm(s):
    s = unicodedata.normalize("NFKC", s or "").replace("&nbsp;", " ")
    s = normalize_content(s)
    s = re.sub(r"[，,。.！!？?、;；:：\"\"“”'‘’（）()\[\]【】~～\-—…_|]+", "", s)
    return s.lower()


def is_sub(a, b):
    """a 的字符是否按序全部出现在 b 中（子序列）。"""
    it = iter(b)
    return all(ch in it for ch in a)


def clean_text(s):
    """去掉首尾空白，以及成对包裹的引号。"""
    s = (s or "").strip()
    for ql, qr in (('"', '"'), ("“", "”"), ("'", "'")):
        if len(s) >= 2 and s.startswith(ql) and s.endswith(qr):
            s = s[1:-1].strip()
    return s


def load_remote(path):
    conn = sqlite3.connect(path)
    rows = conn.execute(
        "SELECT t.id, c.name, t.title, t.content FROM talks t JOIN categories c ON t.category_id = c.id"
    ).fetchall()
    conn.close()
    # 远端有 2 组完全重复文本，按归一化全文去重（保留第一条）
    seen = set()
    out = []
    for rid, cat, title, content in rows:
        k = norm((title or "") + (content or ""))
        if k in seen:
            continue
        seen.add(k)
        out.append({"rid": rid, "cat": cat, "title": title or "", "content": content or "", "key": k})
    return out


def load_local(path):
    conn = sqlite3.connect(path)
    rows = conn.execute("SELECT id, pasterCatName, title, content FROM talk_art ORDER BY id").fetchall()
    conn.close()
    return [{"id": i, "cat": c, "title": t or "", "content": x or "", "key": norm((t or "") + (x or ""))} for i, c, t, x in rows]


def grams(s, n=3):
    return {s[i:i + n] for i in range(max(0, len(s) - n + 1))}


def build_index(local_rows):
    idx = defaultdict(list)
    for r in local_rows:
        for g in grams(r["key"]):
            idx[g].append(r["key"])
    return idx


def ranked_matches(key, key_to_row, idx, limit=10):
    """按相似度降序返回候选本地行，跳过不在候选里的。"""
    cand = Counter()
    for g in grams(key):
        for x in idx.get(g, ()):
            cand[x] += 1
    out = []
    for x, _ in cand.most_common(limit):
        ratio = difflib.SequenceMatcher(None, key, x).ratio()
        out.append((ratio, key_to_row[x]))
    out.sort(key=lambda t: -t[0])
    return out


def plan_merge(remote, local):
    key_to_row = {}
    for r in local:
        key_to_row.setdefault(r["key"], r)
    idx = build_index(local)

    plan = {"insert": [], "update": [], "skip_exact": 0, "skip_local_fuller": 0}
    # exact 命中的本地行先锁住，不允许被任何模糊匹配覆盖
    used_local = set()
    fuzzy_remote = []
    for r in remote:
        if r["key"] in key_to_row:
            plan["skip_exact"] += 1
            used_local.add(key_to_row[r["key"]]["id"])
        else:
            fuzzy_remote.append(r)

    # 收集候选配对 (ratio, remote_idx, local_row)
    pairs = []
    for r in fuzzy_remote:
        for ratio, row in ranked_matches(r["key"], key_to_row, idx):
            if ratio < FUZZY_THRESHOLD:
                break
            if row["id"] in used_local:
                continue
            pairs.append((ratio, r, row))

    # 一对一贪心配对：相似度高者优先；本地行已被占用时，该远端行按新增处理
    remote_done = set()
    for ratio, r, row in sorted(pairs, key=lambda x: -x[0]):
        if r["rid"] in remote_done:
            continue
        if row["id"] in used_local:
            continue
        remote_done.add(r["rid"])
        used_local.add(row["id"])
        if is_sub(row["key"], r["key"]):
            plan["update"].append((r, row, "local_shortened"))   # 本地删减版 -> 补全
        elif is_sub(r["key"], row["key"]):
            plan["skip_local_fuller"] += 1                       # 本地更全 -> 不动
        else:
            plan["update"].append((r, row, "local_edited"))      # 小改版 -> 用远端更新

    # 没配上（无候选，或候选全被别的远端占用）-> 新增
    new_rows = [r for r in fuzzy_remote if r["rid"] not in remote_done]
    plan["insert"] = new_rows
    return plan


def apply_plan(db_path, plan, local, backup=True):
    db_path = Path(db_path)
    backup_path = None
    if backup:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = db_path.with_name(f"{db_path.name}.{stamp}.bak")
        shutil.copy2(db_path, backup_path)

    existing_cats = {r["cat"] for r in local}
    conn = sqlite3.connect(str(db_path))
    try:
        # 更新（保留本地 id 与分类）
        conn.executemany(
            "UPDATE talk_art SET title = ?, content = ? WHERE id = ?",
            [(clean_text(r["title"]), clean_text(r["content"]), row["id"]) for r, row, _ in plan["update"]],
        )
        # 新增
        next_id = conn.execute("SELECT COALESCE(MAX(id), 0) FROM talk_art").fetchone()[0] + 1
        inserts = []
        for r in plan["insert"]:
            cat = CATEGORY_MAP.get(r["cat"], r["cat"])
            inserts.append((next_id, clean_text(r["title"]), clean_text(r["content"]), cat))
            next_id += 1
        conn.executemany(
            "INSERT INTO talk_art (id, title, content, pasterCatName) VALUES (?, ?, ?, ?)", inserts
        )
        conn.commit()
    finally:
        conn.close()
    return backup_path


def main():
    ap = argparse.ArgumentParser(description="合并 speechb 抓取数据到本地 SweetNothings.db")
    ap.add_argument("--remote", default="speechb_dump.sqlite", help="远端抓取库")
    ap.add_argument("--db", default="SweetNothings.db", help="本地 SQLite 数据库")
    ap.add_argument("--apply", action="store_true", help="真正写入（默认只预览）")
    ap.add_argument("--no-backup", action="store_true", help="--apply 时不备份")
    args = ap.parse_args()

    remote = load_remote(args.remote)
    local = load_local(args.db)
    plan = plan_merge(remote, local)

    print(f"本地行数: {len(local)}  远端去重后: {len(remote)}")
    print(f"完全一致（跳过）: {plan['skip_exact']}")
    print(f"远端是删减版、本地更全（跳过）: {plan['skip_local_fuller']}")
    print(f"新增（远端独有）: {len(plan['insert'])}")
    upd_short = sum(1 for _, _, t in plan["update"] if t == "local_shortened")
    upd_edit = sum(1 for _, _, t in plan["update"] if t == "local_edited")
    print(f"更新-本地删减版补全: {upd_short}")
    print(f"更新-本地小改版用远端替换: {upd_edit}")

    # 新增行的分类分布
    bycat = Counter(CATEGORY_MAP.get(r["cat"], r["cat"]) for r in plan["insert"])
    print("\n新增行分类分布:")
    for cat, n in bycat.most_common():
        newcat = "" if cat in {r["cat"] for r in local} else "  [新分类]"
        print(f"  {cat}: {n}{newcat}")

    if not args.apply:
        print("\n（预览模式，未修改数据库；加 --apply 执行合并）")
        return

    backup = apply_plan(args.db, plan, local, backup=not args.no_backup)
    print(f"\n已应用：更新 {len(plan['update'])} 行，新增 {len(plan['insert'])} 行")
    if backup:
        print(f"备份: {backup}")


if __name__ == "__main__":
    main()
