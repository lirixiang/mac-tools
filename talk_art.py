import sqlite3
import argparse
import json
import os
import random
import socket
import sys
import threading
import webbrowser
from abc import ABC, abstractmethod
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


# 抽象工厂基类
class DatabaseHandler(ABC):
    @abstractmethod
    def connect(self, **kwargs):
        pass

    @abstractmethod
    def execute_query(self, sql):
        pass

    @abstractmethod
    def close(self):
        pass

    @property
    @abstractmethod
    def random_func(self):
        pass

    @property
    @abstractmethod
    def placeholder(self):
        pass


# MySQL 具体实现
class MySQLHandler(DatabaseHandler):
    def __init__(self):
        self.connection = None
        self.cursor = None
        self._random_func = "RAND()"

    @property
    def random_func(self):
        return self._random_func

    @property
    def placeholder(self):
        return "%s"

    def connect(self, **kwargs):
        self.connection = pymysql.connect(
            host=kwargs.get('host'),
            user=kwargs.get('user'),
            password=kwargs.get('password'),
            database=kwargs.get('database')
        )
        self.cursor = self.connection.cursor()

    def execute_query(self, sql, params=()):
        self.cursor.execute(sql, params)
        return self.cursor.fetchall()

    def close(self):
        self.cursor.close()
        self.connection.close()


# SQLite 具体实现
class SQLiteHandler(DatabaseHandler):
    def __init__(self):
        self.connection = None
        self.cursor = None
        self._random_func = "RANDOM()"

    @property
    def random_func(self):
        return self._random_func

    @property
    def placeholder(self):
        return "?"

    def connect(self, **kwargs):
        self.connection = sqlite3.connect(kwargs.get('database'))
        self.cursor = self.connection.cursor()

    def execute_query(self, sql, params=()):
        self.cursor.execute(sql, params)
        return self.cursor.fetchall()

    def close(self):
        self.connection.close()


# 数据库工厂
class DBFactory:
    @staticmethod
    def create_handler(db_type):
        handlers = {
            'mysql': MySQLHandler,
            'sqlite': SQLiteHandler
        }
        return handlers[db_type]()


def _clean_text(text):
    return (text or "").replace("\\n", "\n").replace("<br>", "\n")


class Catalog:
    """参数化查询封装，供网页界面等只读场景使用。"""

    def __init__(self, handler):
        self.db = handler

    @classmethod
    def open(cls, db_type, db_name, host="localhost", user="root", password=""):
        handler = DBFactory.create_handler(db_type)
        handler.connect(database=db_name, host=host, user=user, password=password)
        return cls(handler)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self.db.close()

    def categories(self):
        sql = "SELECT pasterCatName FROM talk_art GROUP BY pasterCatName"
        return [row[0] for row in self.db.execute_query(sql) if row[0] is not None]

    def search_nothings(self, keyword, limit=200):
        keyword = (keyword or "").strip()
        if not keyword:
            return [], 0
        like = f"%{keyword}%"
        ph = self.db.placeholder
        total = self.db.execute_query(
            f"SELECT COUNT(*) FROM nothings WHERE sentence LIKE {ph}", (like,))[0][0]
        rows = self.db.execute_query(
            f"SELECT sentence FROM nothings WHERE sentence LIKE {ph} ORDER BY id LIMIT {int(limit)}",
            (like,))
        return [_clean_text(row[0]) for row in rows if row[0]], total

    def search_talk(self, keyword, limit=200):
        keyword = (keyword or "").strip()
        if not keyword:
            return [], 0
        like = f"%{keyword}%"
        ph = self.db.placeholder
        where = (f"WHERE pasterCatName LIKE {ph} OR title LIKE {ph} OR content LIKE {ph}",
                 (like, like, like))
        total = self.db.execute_query(
            f"SELECT COUNT(*) FROM talk_art {where[0]}", where[1])[0][0]
        rows = self.db.execute_query(
            f"SELECT title, pasterCatName, content FROM talk_art {where[0]} ORDER BY id LIMIT {int(limit)}",
            where[1])
        return self._dedupe_talk(rows), total

    def talk_by_category(self, category, limit=200):
        ph = self.db.placeholder
        total = self.db.execute_query(
            f"SELECT COUNT(*) FROM talk_art WHERE pasterCatName = {ph}", (category,))[0][0]
        rows = self.db.execute_query(
            f"SELECT title, pasterCatName, content FROM talk_art WHERE pasterCatName = {ph} "
            f"ORDER BY id LIMIT {int(limit)}", (category,))
        return self._dedupe_talk(rows), total

    def random_nothings(self, count=20):
        rows = self.db.execute_query(
            f"SELECT sentence FROM nothings ORDER BY {self.db.random_func} LIMIT {int(count)}")
        return [_clean_text(row[0]) for row in rows if row[0]]

    @staticmethod
    def _dedupe_talk(rows):
        seen = set()
        items = []
        for title, category, content in rows:
            key = (category, content)
            if key in seen:
                continue
            seen.add(key)
            items.append({
                "title": _clean_text(title),
                "category": category or "",
                "content": _clean_text(content),
            })
        return items


class SweetNothings:
    def __init__(self, handler, args):
        self.db = handler
        self.args = args
        self.paster_cat_names = self._get_menu_data()

    def _get_menu_data(self):
        sql = """SELECT pasterCatName FROM talk_art GROUP BY pasterCatName"""
        return [row[0] for row in self.db.execute_query(sql)]

    def query_menu(self):
        print("\n\033[1;31m菜单:\033[0m")
        for idx, name in enumerate(self.paster_cat_names, 1):
            print(f"{idx}. {name}", end="\t\t")
        print("\n")

    def query_talk(self):

        sql = f"""SELECT * FROM talk_art 
                    WHERE pasterCatName LIKE '%{self.args.key}%' OR title LIKE  '%{self.args.key}%'  OR content LIKE  '%{self.args.key}%' """

        results = self.db.execute_query(sql)
        self._display_results(results, "对话")

    def nothings(self):
        sql = f"""SELECT sentence FROM nothings
                WHERE sentence LIKE '%%{self.args.key}%%'"""
        results = self.db.execute_query(sql)
        self._display_colored_results(results)

    def rand_nothings(self, limit=20):
        sql = f"""SELECT sentence FROM nothings
                ORDER BY {self.db.random_func} LIMIT {int(limit)}"""
        results = self.db.execute_query(sql)
        self._display_colored_results(results)

    def _display_results(self, results, title):
        print(f"\033[1;31m{title}:\033[0m")

        seen = set()
        unique_results = []
        for row in results:
            key = tuple(row)
            if key not in seen:
                seen.add(key)
                unique_results.append(row)

        for idx, row in enumerate(unique_results):
            print(f"\n{idx + 1} {'*' * 50}")
            print(
                f"\033[1;33m{row[3]}\033[0m".replace(self.args.key, f"\033[1;31m{self.args.key}\033[0m").replace("\\n",
                                                                                                                 "\n"))
            print(
                f"\033[1;34m{row[1]}\033[0m".replace(self.args.key, f"\033[1;31m{self.args.key}\033[0m").replace("\\n",
                                                                                                                 "\n"))
            print(row[2].replace(self.args.key, f"\033[1;31m{self.args.key}\033[0m").replace("\\n", "\n"))
        print(f"总数: {len(unique_results)}")

    def _display_colored_results(self, results):
        colors = ['\033[3{}m'.format(i) for i in range(1, 7)]
        reset = '\033[0m'

        for idx, row in enumerate(results, 1):
            color = random.choice(colors)
            sentence = row[0].replace("<br>", "\n")
            print(f"{idx}. {color}{sentence}{reset}")


# ─── 本地网页界面 ───

MAX_LIMIT = 500


class WebApp:
    """只读网页界面的数据层：每次请求独立开连接，线程安全。"""

    def __init__(self, db_type, db_name, host="localhost", user="root", password=""):
        self.db_type = db_type
        self.db_name = db_name
        self.host = host
        self.user = user
        self.password = password

    def catalog(self):
        return Catalog.open(self.db_type, self.db_name, host=self.host,
                            user=self.user, password=self.password)


def _query_int(params, name, default, minimum, maximum):
    values = params.get(name)
    if not values or values[0] == "":
        return default
    try:
        number = int(values[0])
    except ValueError:
        raise ValueError(f"参数 {name} 无效: {values[0]}")
    if not minimum <= number <= maximum:
        raise ValueError(f"参数 {name} 超出范围: {number}（{minimum}~{maximum}）")
    return number


def _make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass  # 默认日志太吵，保持终端干净

        def _send(self, status, body, content_type):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, payload, status=200):
            self._send(status, json.dumps(payload, ensure_ascii=False),
                       "application/json; charset=utf-8")

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            params = parse_qs(parsed.query)
            try:
                if path in ("/", "/index.html"):
                    self._send(200, INDEX_HTML, "text/html; charset=utf-8")
                elif path == "/api/menu":
                    with app.catalog() as c:
                        self._send_json({"categories": c.categories()})
                elif path == "/api/search":
                    keyword = params.get("q", [""])[0]
                    limit = _query_int(params, "limit", 200, 1, MAX_LIMIT)
                    with app.catalog() as c:
                        nothings, n_total = c.search_nothings(keyword, limit)
                        talk, t_total = c.search_talk(keyword, limit)
                    self._send_json({"nothings": nothings, "talk": talk,
                                     "nothings_total": n_total, "talk_total": t_total})
                elif path == "/api/rand":
                    count = _query_int(params, "count", 20, 1, MAX_LIMIT)
                    with app.catalog() as c:
                        self._send_json({"nothings": c.random_nothings(count)})
                elif path == "/api/talk":
                    category = params.get("category", [""])[0].strip()
                    if not category:
                        self._send_json({"error": "缺少 category 参数"}, 400)
                        return
                    limit = _query_int(params, "limit", 200, 1, MAX_LIMIT)
                    with app.catalog() as c:
                        talk, total = c.talk_by_category(category, limit)
                    self._send_json({"talk": talk, "total": total})
                else:
                    self._send_json({"error": "not found"}, 404)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            except Exception as exc:  # noqa: BLE001 - 服务端错误统一返回 JSON
                self._send_json({"error": str(exc)}, 500)

    return Handler


def create_server(app, listen="127.0.0.1", port=8765):
    return ThreadingHTTPServer((listen, port), _make_handler(app))


INDEX_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>💕 土味情话</title>
<style>
  :root {
    --bg: #fff7f9; --card: #ffffff; --text: #2b2b2b; --muted: #9a8a90;
    --accent: #e0457b; --accent-soft: #fde3ec; --line: #f3d6df;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #1c1619; --card: #282025; --text: #f2e9ec; --muted: #a39297;
      --accent: #ff6b9a; --accent-soft: #44212e; --line: #3d2d34;
    }
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--text);
         font: 15px/1.6 -apple-system, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif; }
  .wrap { max-width: 860px; margin: 0 auto; padding: 20px 16px 60px; }
  header { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; }
  h1 { font-size: 22px; margin: 0; flex: 1; }
  .searchbar { display: flex; gap: 8px; position: sticky; top: 0; padding: 8px 0;
               background: var(--bg); z-index: 2; }
  input[type=search] { flex: 1; min-width: 0; padding: 10px 14px; border-radius: 10px;
      border: 1px solid var(--line); background: var(--card); color: var(--text); font-size: 16px; outline: none; }
  input[type=search]:focus { border-color: var(--accent); }
  button { padding: 10px 14px; border-radius: 10px; border: 1px solid var(--line);
      background: var(--card); color: var(--text); font-size: 14px; cursor: pointer; white-space: nowrap; }
  button:hover { border-color: var(--accent); color: var(--accent); }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
  button.primary:hover { opacity: .9; color: #fff; }
  .chips { display: flex; gap: 6px; overflow-x: auto; padding: 4px 0 10px; scrollbar-width: none; }
  .chips::-webkit-scrollbar { display: none; }
  .chip { padding: 4px 12px; border-radius: 999px; border: 1px solid var(--line);
          background: var(--card); font-size: 13px; cursor: pointer; white-space: nowrap; color: var(--muted); }
  .chip.active { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
  .section-title { font-size: 13px; color: var(--muted); margin: 18px 0 8px; letter-spacing: .05em; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 12px;
          padding: 12px 14px; margin-bottom: 10px; position: relative; cursor: pointer;
          transition: border-color .15s; white-space: pre-wrap; word-break: break-word; }
  .card:hover { border-color: var(--accent); }
  .card .meta { font-size: 12px; color: var(--accent); margin-bottom: 4px; display: flex; gap: 8px; flex-wrap: wrap; }
  .card .meta .tag { background: var(--accent-soft); padding: 1px 8px; border-radius: 999px; }
  .card .copy { position: absolute; top: 8px; right: 8px; font-size: 12px; color: var(--muted);
                opacity: 0; transition: opacity .15s; }
  .card:hover .copy { opacity: 1; }
  .empty { color: var(--muted); text-align: center; padding: 40px 0; }
  .loading { color: var(--muted); font-size: 13px; padding: 4px 2px; }
  .toast { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%);
           background: var(--text); color: var(--bg); padding: 8px 16px; border-radius: 999px;
           font-size: 13px; opacity: 0; pointer-events: none; transition: opacity .2s; }
  .toast.show { opacity: .92; }
  .count { font-size: 12px; color: var(--muted); margin-left: 6px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>💕 土味情话</h1>
  </header>
  <div class="searchbar">
    <input id="q" type="search" placeholder="搜索情话 / 话术，例如：月亮、撩妹…" autofocus>
    <button id="random" title="随机来几条">🎲 随机</button>
  </div>
  <div class="chips" id="chips"></div>
  <div id="status" class="loading"></div>
  <div id="results"></div>
</div>
<div class="toast" id="toast">已复制</div>
<script>
const $ = (s) => document.querySelector(s);
const results = $("#results");
const statusEl = $("#status");
const input = $("#q");
let activeChip = "";
let reqSeq = 0;

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.remove("show"), 1200);
}

function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    return navigator.clipboard.writeText(text);
  }
  const ta = document.createElement("textarea");
  ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
  document.body.appendChild(ta); ta.select();
  try { document.execCommand("copy"); } finally { document.body.removeChild(ta); }
  return Promise.resolve();
}

function bindCopy() {
  results.querySelectorAll(".card").forEach((el) => {
    el.addEventListener("click", () => {
      copyText(el.dataset.text || el.innerText).then(() => toast("已复制"));
    });
  });
}

function renderNothings(list, total, query) {
  const shown = list.length;
  const title = `土味情话 <span class="count">${total > shown ? `显示 ${shown} / 共 ${total}` : `共 ${total}`}</span>`;
  return `<div class="section-title">${title}</div>` + list.map((s) =>
    `<div class="card" data-text="${esc(s)}">${esc(s)}<span class="copy">点击复制</span></div>`
  ).join("");
}

function renderTalk(list, total, query) {
  const shown = list.length;
  const title = `话术 <span class="count">${total > shown ? `显示 ${shown} / 共 ${total}` : `共 ${total}`}</span>`;
  return `<div class="section-title">${title}</div>` + list.map((t) =>
    `<div class="card" data-text="${esc(t.content)}">` +
    `<div class="meta">${t.title ? `<span>${esc(t.title)}</span>` : ""}` +
    `${t.category ? `<span class="tag">${esc(t.category)}</span>` : ""}</div>` +
    `${esc(t.content)}<span class="copy">点击复制</span></div>`
  ).join("");
}

async function search(q) {
  const seq = ++reqSeq;
  if (!q.trim()) { results.innerHTML = ""; statusEl.textContent = ""; return; }
  statusEl.textContent = "搜索中…";
  try {
    const r = await fetch("/api/search?q=" + encodeURIComponent(q));
    const data = await r.json();
    if (seq !== reqSeq) return;
    statusEl.textContent = "";
    let html = "";
    if (data.nothings.length) html += renderNothings(data.nothings, data.nothings_total, q);
    if (data.talk.length) html += renderTalk(data.talk, data.talk_total, q);
    if (!html) html = `<div class="empty">没找到包含「${esc(q)}」的内容 😢</div>`;
    results.innerHTML = html;
    bindCopy();
  } catch (e) {
    if (seq !== reqSeq) return;
    statusEl.textContent = "请求失败：" + e;
  }
}

async function randomList() {
  const seq = ++reqSeq;
  activeChip = "";
  document.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
  statusEl.textContent = "正在抽取…";
  try {
    const r = await fetch("/api/rand?count=20");
    const data = await r.json();
    if (seq !== reqSeq) return;
    statusEl.textContent = "";
    results.innerHTML = renderNothings(data.nothings, data.nothings.length, "");
    bindCopy();
  } catch (e) {
    statusEl.textContent = "请求失败：" + e;
  }
}

async function loadCategory(name, chipEl) {
  const seq = ++reqSeq;
  activeChip = name;
  document.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
  chipEl.classList.add("active");
  statusEl.textContent = "加载中…";
  try {
    const r = await fetch("/api/talk?category=" + encodeURIComponent(name));
    const data = await r.json();
    if (seq !== reqSeq) return;
    statusEl.textContent = "";
    results.innerHTML = data.talk.length
      ? renderTalk(data.talk, data.total, "")
      : `<div class="empty">该分类暂无内容</div>`;
    bindCopy();
  } catch (e) {
    statusEl.textContent = "请求失败：" + e;
  }
}

async function loadMenu() {
  try {
    const r = await fetch("/api/menu");
    const data = await r.json();
    const chips = $("#chips");
    chips.innerHTML = data.categories.map((c) =>
      `<span class="chip" data-name="${esc(c)}">${esc(c)}</span>`).join("");
    chips.querySelectorAll(".chip").forEach((el) => {
      el.addEventListener("click", () => loadCategory(el.dataset.name, el));
    });
  } catch (e) { /* 分类加载失败不影响搜索 */ }
}

let timer = null;
input.addEventListener("input", () => {
  clearTimeout(timer);
  timer = setTimeout(() => search(input.value), 250);
  if (activeChip) {
    activeChip = "";
    document.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
  }
});
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { clearTimeout(timer); search(input.value); }
});
$("#random").addEventListener("click", randomList);
loadMenu();
randomList();
</script>
</body>
</html>
"""


def run_server(app, listen="127.0.0.1", port=8765, open_browser=True):
    server = create_server(app, listen, port)
    actual_port = server.server_address[1]
    display_host = "127.0.0.1" if listen in ("0.0.0.0", "::") else listen
    url = f"http://{display_host}:{actual_port}/"
    print(f"💕 土味情话网页界面已启动: {url}")
    if listen in ("0.0.0.0", "::"):
        lan_ip = _local_ip()
        if lan_ip:
            print(f"   局域网访问: http://{lan_ip}:{actual_port}/")
    print("   按 Ctrl+C 退出")
    if open_browser:
        timer = threading.Timer(0.4, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n再见 👋")
    finally:
        server.server_close()


def _local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return None


# 命令行参数解析
def default_db_path():
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, 'SweetNothings.db')
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'SweetNothings.db')


COMMANDS = ("talk", "rand", "nothings", "menu", "search", "serve")


def _positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"无效的数量: {value}")
    if number < 1:
        raise argparse.ArgumentTypeError(f"数量必须 >= 1: {value}")
    return number


def _port(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"无效的端口: {value}")
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError(f"端口必须在 1~65535 之间: {value}")
    return number


def parse_args(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # 裸关键词快捷方式: qinghua 撩妹 → qinghua search 撩妹
    if argv and not argv[0].startswith("-") and argv[0] not in COMMANDS:
        argv.insert(0, "search")

    parser = argparse.ArgumentParser(prog="qinghua", description="土味情话 CLI")
    parser.add_argument("--db-type", choices=['mysql', 'sqlite'], default='sqlite')
    parser.add_argument("--db-name", default=default_db_path())
    parser.add_argument("--host", default='localhost')
    parser.add_argument("--user", default='root')
    parser.add_argument("--password", default='')

    sub = parser.add_subparsers(dest="command")

    def add_db_options(subparser):
        # 用 SUPPRESS 避免子命令默认值覆盖写在子命令前面的全局选项
        subparser.add_argument("--db-type", choices=['mysql', 'sqlite'], default=argparse.SUPPRESS)
        subparser.add_argument("--db-name", default=argparse.SUPPRESS)
        subparser.add_argument("--host", default=argparse.SUPPRESS)
        subparser.add_argument("--user", default=argparse.SUPPRESS)
        subparser.add_argument("--password", default=argparse.SUPPRESS)

    p_talk = sub.add_parser("talk", help="搜话术（默认命令）")
    add_db_options(p_talk)
    p_talk.add_argument("keyword", nargs="?", default="")

    p_rand = sub.add_parser("rand", help="随机情话")
    add_db_options(p_rand)
    p_rand.add_argument("count", nargs="?", type=_positive_int, default=20)

    p_nothings = sub.add_parser("nothings", help="搜土味情话")
    add_db_options(p_nothings)
    p_nothings.add_argument("keyword", nargs="?", default="")

    p_menu = sub.add_parser("menu", help="查看分类；menu <序号|分类名> 查看该分类话术")
    add_db_options(p_menu)
    p_menu.add_argument("category", nargs="?", default="")

    p_search = sub.add_parser("search", help="同时搜情话和话术")
    add_db_options(p_search)
    p_search.add_argument("keyword")

    p_serve = sub.add_parser("serve", help="启动本地网页界面（浏览器搜索、随机、按分类浏览）")
    add_db_options(p_serve)
    p_serve.add_argument("--port", type=_port, default=8765, help="监听端口（默认 8765）")
    p_serve.add_argument("--listen", default="127.0.0.1",
                         help="监听地址（默认 127.0.0.1；0.0.0.0 可让局域网设备访问）")
    p_serve.add_argument("--no-open", action="store_true", help="启动后不自动打开浏览器")

    return parser.parse_args(argv)


def main():
    args = parse_args()

    if args.command == "serve":
        app = WebApp(args.db_type, args.db_name, host=args.host, user=args.user, password=args.password)
        run_server(app, listen=args.listen, port=args.port, open_browser=not args.no_open)
        return

    db_handler = DBFactory.create_handler(args.db_type)
    db_handler.connect(
        database=args.db_name,
        host=args.host,
        user=args.user,
        password=args.password
    )

    app = SweetNothings(db_handler, args)
    command = args.command or "talk"

    if command == "talk":
        args.key = getattr(args, "keyword", "")
        if args.key:
            app.query_talk()
        else:
            app.query_menu()
    elif command == "rand":
        app.rand_nothings(args.count)
    elif command == "nothings":
        args.key = args.keyword
        app.nothings()
    elif command == "menu":
        if args.category:
            if args.category.isdigit():
                index = int(args.category)
                if not 1 <= index <= len(app.paster_cat_names):
                    db_handler.close()
                    raise SystemExit(f"分类序号超出范围: {args.category}（共 {len(app.paster_cat_names)} 个）")
                args.key = app.paster_cat_names[index - 1]
            else:
                args.key = args.category
            app.query_talk()
        else:
            app.query_menu()
    elif command == "search":
        args.key = args.keyword
        app.nothings()
        app.query_talk()

    db_handler.close()


if __name__ == '__main__':
    main()
