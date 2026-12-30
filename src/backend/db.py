import os
import sqlite3
import sys
from abc import ABC, abstractmethod


def default_db_path():
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, 'SweetNothings.db')
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(root, 'SweetNothings.db')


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
