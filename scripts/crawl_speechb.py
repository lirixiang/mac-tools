#!/usr/bin/env python3
"""全量抓取 speechb.com 话术站点（/list/{分类id}/{页码}）的数据。

流程：
1. 抓取 /speech?type=1、2、3 三个入口页，解析出全部分类（分类 id、名称、所属分组、话术库类型）。
2. 每个分类先抓第 1 页，从分页栏解析最后一页页码，再并发抓取剩余所有页。
3. 解析每页的 div.item_div：span.item_a 的 value 是远端条目 id，
   内部每个 div>span 的行文本依次是标题行（女：...）和回复行（男：...）。
4. 写入 SQLite（categories / talks / pages 三张表）并导出同名 JSON。

支持断点续抓（pages 表记录已完成的页），默认复用已有输出文件。

用法示例：
    python scripts/crawl_speechb.py                        # 全量抓取
    python scripts/crawl_speechb.py --categories 154,155   # 只抓指定分类
    python scripts/crawl_speechb.py --out data/speechb.sqlite --workers 4
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser

DEFAULT_BASE_URL = "http://speechb.com:8082"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


# ---------------------------------------------------------------- HTTP

def fetch(url, timeout=20, retries=3):
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                return data.decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last_err = e
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"请求失败: {url}: {last_err}")


# ---------------------------------------------------------------- 解析

class ItemParser(HTMLParser):
    """解析列表页里的 div.item_div 条目。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self._in_item = False
        self._in_div = False
        self._in_span = False
        self._buf = []
        self._cur = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "") or ""
        if tag == "div" and "item_div" in cls.split():
            self._in_item = True
            self._cur = {"id": None, "parts": []}
        elif self._in_item and tag == "span" and "item_a" in cls.split():
            v = a.get("value")
            if v:
                self._cur["id"] = v
        elif self._in_item and tag == "div":
            self._in_div = True
        elif self._in_item and self._in_div and tag == "span" and not cls:
            self._in_span = True
            self._buf = []

    def handle_endtag(self, tag):
        if tag == "span" and self._in_span:
            text = "".join(self._buf).replace("\xa0", " ").strip()
            if text:
                self._cur["parts"].append(text)
            self._in_span = False
        elif tag == "div" and self._in_item and self._in_div:
            self._in_div = False
        elif tag == "div" and self._in_item and not self._in_div:
            if self._cur and self._cur["id"]:
                self.items.append(self._cur)
            self._in_item = False
            self._cur = None

    def handle_data(self, data):
        if self._in_span:
            self._buf.append(data)


class GroupParser(HTMLParser):
    """解析入口页 /speech?type=x：分组标题 + 分类按钮。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.categories = []  # [{'id', 'name', 'group_name', 'library'}]
        self._in_header = False
        self._header_depth = 0
        self._capture = None  # 'ft' | 'notice' | 'button'
        self._buf = []
        self._group = None
        self._library = None
        self._link_id = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class", "") or "").split()
        if tag == "div" and "line_header" in cls:
            self._in_header = True
            self._header_depth = 1
            self._group = None
            self._library = None
        elif self._in_header and tag == "div":
            self._header_depth += 1
        elif self._in_header and tag == "span" and "ft" in cls:
            self._capture = "ft"
            self._buf = []
        elif self._in_header and tag == "span" and "line_notice" in cls:
            self._capture = "notice"
            self._buf = []
        elif tag == "a":
            m = re.match(r"^/list/(\d+)/", a.get("href", "") or "")
            self._link_id = int(m.group(1)) if m else None
        elif tag == "button" and "item_style" in cls and self._link_id is not None:
            self._capture = "button"
            self._buf = []

    def handle_endtag(self, tag):
        if tag == "span" and self._capture in ("ft", "notice"):
            text = "".join(self._buf).strip()
            if self._capture == "ft":
                self._group = text
            else:
                self._library = text.lstrip("|").strip()
            self._capture = None
        elif tag == "button" and self._capture == "button":
            name = "".join(self._buf).strip()
            self.categories.append({
                "id": self._link_id,
                "name": name,
                "group_name": self._group or "",
                "library": self._library or "",
            })
            self._capture = None
            self._link_id = None
        elif tag == "div" and self._in_header:
            self._header_depth -= 1
            if self._header_depth <= 0:
                self._in_header = False
        elif tag == "a" and self._capture is None:
            self._link_id = None

    def handle_data(self, data):
        if self._capture:
            self._buf.append(data)


def parse_categories(html):
    p = GroupParser()
    p.feed(html)
    return p.categories


def parse_items(html):
    p = ItemParser()
    p.feed(html)
    return p.items


def parse_last_page(html, category_id):
    pages = [int(x) for x in re.findall(rf"/list/{category_id}/(\d+)", html)]
    # 分页栏里的页码最大即最后一页；没有则第 1 页就是最后一页（可能无分页栏）
    return max(pages) if pages else 1


# ---------------------------------------------------------------- 存储

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT,
    group_name TEXT,
    library TEXT,
    entry_type INTEGER,
    last_page INTEGER,
    item_count INTEGER,
    gated INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS talks (
    id TEXT NOT NULL,
    category_id INTEGER NOT NULL,
    title TEXT,
    content TEXT,
    parts TEXT,
    page INTEGER,
    PRIMARY KEY (id, category_id)
);
CREATE TABLE IF NOT EXISTS pages (
    category_id INTEGER NOT NULL,
    page INTEGER NOT NULL,
    item_count INTEGER NOT NULL,
    PRIMARY KEY (category_id, page)
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def open_db(path):
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(categories)")}
    if "gated" not in cols:
        conn.execute("ALTER TABLE categories ADD COLUMN gated INTEGER DEFAULT 0")
    conn.commit()
    return conn


VIP_GATE_MARKERS = ("不是VIP", "no_permission.jpg")


def is_vip_gated(html):
    return any(m in html for m in VIP_GATE_MARKERS)


def save_page(conn, category_id, page, items, lock=None):
    if lock:
        lock.acquire()
    try:
        conn.executemany(
            "INSERT OR REPLACE INTO talks (id, category_id, title, content, parts, page) VALUES (?,?,?,?,?,?)",
            [
                (
                    it["id"],
                    category_id,
                    it["parts"][0] if it["parts"] else "",
                    "\n".join(it["parts"][1:]) if len(it["parts"]) > 1 else "",
                    json.dumps(it["parts"], ensure_ascii=False),
                    page,
                )
                for it in items
            ],
        )
        conn.execute(
            "INSERT OR REPLACE INTO pages (category_id, page, item_count) VALUES (?,?,?)",
            (category_id, page, len(items)),
        )
        conn.commit()
    finally:
        if lock:
            lock.release()


def export_json(conn, json_path):
    cats = [
        dict(zip(["id", "name", "group_name", "library", "entry_type", "last_page", "item_count", "gated"], r))
        for r in conn.execute(
            "SELECT id, name, group_name, library, entry_type, last_page, item_count, gated FROM categories ORDER BY id"
        )
    ]
    cat_names = {c["id"]: c["name"] for c in cats}
    talks = [
        {
            "id": r[0],
            "category_id": r[1],
            "category_name": cat_names.get(r[1]),
            "title": r[2],
            "content": r[3],
            "parts": json.loads(r[4]) if r[4] else [],
        }
        for r in conn.execute("SELECT id, category_id, title, content, parts FROM talks ORDER BY category_id, page, id")
    ]
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"categories": cats, "talks": talks}, f, ensure_ascii=False, indent=1)
    return len(cats), len(talks)


# ---------------------------------------------------------------- 抓取主流程

def main():
    ap = argparse.ArgumentParser(description="全量抓取 speechb 话术站点的分类与话术")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL)
    ap.add_argument("--out", default="speechb_dump.sqlite", help="SQLite 输出路径，JSON 会写成同名 .json")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--delay", type=float, default=0.05, help="每次请求后的间隔秒数")
    ap.add_argument("--categories", default="", help="只抓这些分类 id，逗号分隔；默认全部")
    ap.add_argument("--force", action="store_true", help="忽略已抓取记录，重新抓取")
    args = ap.parse_args()

    base = args.base_url.rstrip("/")
    conn = open_db(args.out)
    lock = threading.Lock()

    # 1. 发现分类
    categories = {}
    for t in (1, 2, 3):
        html = fetch(f"{base}/speech?type={t}")
        for c in parse_categories(html):
            if c["id"] not in categories:
                c["entry_type"] = t
                categories[c["id"]] = c
    if args.categories:
        wanted = {int(x) for x in args.categories.split(",") if x.strip()}
        categories = {k: v for k, v in categories.items() if k in wanted}
    print(f"[发现] 分类 {len(categories)} 个")

    for c in categories.values():
        conn.execute(
            "INSERT OR REPLACE INTO categories (id, name, group_name, library, entry_type) VALUES (?,?,?,?,?)",
            (c["id"], c["name"], c["group_name"], c["library"], c["entry_type"]),
        )
    conn.commit()

    # 2. 抓每个分类第 1 页，拿到总页数
    first_pages = {}
    last_pages = {}

    def grab_first(cid):
        url = f"{base}/list/{cid}/1"
        html = fetch(url)
        time.sleep(args.delay)
        return cid, html

    gated_ids = set()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(grab_first, cid) for cid in categories]
        for fut in as_completed(futs):
            cid, html = fut.result()
            items = parse_items(html)
            last = parse_last_page(html, cid)
            if not items and is_vip_gated(html):
                gated_ids.add(cid)
                last = 1
            first_pages[cid] = (items, last)
            last_pages[cid] = last
            save_page(conn, cid, 1, items, lock)
            conn.execute(
                "UPDATE categories SET last_page=?, gated=?, item_count=(SELECT COALESCE(SUM(item_count),0) FROM pages WHERE category_id=?) WHERE id=?",
                (last, 1 if cid in gated_ids else 0, cid, cid),
            )
    conn.commit()
    total_pages = sum(last_pages.values())
    print(f"[第1页] 完成 {len(categories)} 个分类，总页数 {total_pages}；其中 VIP 受限分类 {len(gated_ids)} 个")

    # 3. 抓剩余页（跳过已完成的页，除非 --force）
    tasks = []
    for cid, last in last_pages.items():
        done = {
            r[0]
            for r in conn.execute("SELECT page FROM pages WHERE category_id=?", (cid,))
        }
        for page in range(1, last + 1):
            if args.force or page not in done:
                tasks.append((cid, page))
    print(f"[待抓] 剩余 {len(tasks)} 页")

    def grab(cid, page):
        html = fetch(f"{base}/list/{cid}/{page}")
        time.sleep(args.delay)
        return cid, page, parse_items(html)

    done_cnt = 0
    errors = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(grab, cid, page): (cid, page) for cid, page in tasks}
        for fut in as_completed(futs):
            cid, page = futs[fut]
            try:
                cid, page, items = fut.result()
                save_page(conn, cid, page, items, lock)
                done_cnt += 1
                if done_cnt % 100 == 0 or done_cnt == len(tasks):
                    print(f"[进度] {done_cnt}/{len(tasks)} 页")
            except Exception as e:  # noqa: BLE001
                errors.append((cid, page, str(e)))
                print(f"[错误] 分类 {cid} 第 {page} 页: {e}", file=sys.stderr)

    # 回填 item_count
    conn.execute(
        "UPDATE categories SET item_count=(SELECT COALESCE(SUM(item_count),0) FROM pages WHERE category_id=categories.id)"
    )
    conn.commit()

    # 4. 导出 JSON + 统计
    json_path = os.path.splitext(args.out)[0] + ".json"
    ncat, ntalk = export_json(conn, json_path)
    total = conn.execute("SELECT COUNT(*) FROM talks").fetchone()[0]
    gated = conn.execute("SELECT COUNT(*) FROM categories WHERE gated=1").fetchone()[0]
    print(f"[完成] 分类 {ncat} 个（VIP 受限 {gated} 个），话术行 {total} 条（按分类去重后 JSON 行 {ntalk} 条）")
    print(f"[输出] {args.out}")
    print(f"[输出] {json_path}")
    if errors:
        print(f"[警告] {len(errors)} 页失败，可重新运行同一命令续抓", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
