import sqlite3
import argparse
import os
import random
import sys
from abc import ABC, abstractmethod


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


# MySQL 具体实现
class MySQLHandler(DatabaseHandler):
    def __init__(self):
        self.connection = None
        self.cursor = None
        self._random_func = "RAND()"

    @property
    def random_func(self):
        return self._random_func

    def connect(self, **kwargs):
        self.connection = pymysql.connect(
            host=kwargs.get('host'),
            user=kwargs.get('user'),
            password=kwargs.get('password'),
            database=kwargs.get('database')
        )
        self.cursor = self.connection.cursor()

    def execute_query(self, sql):
        self.cursor.execute(sql)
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

    def connect(self, **kwargs):
        self.connection = sqlite3.connect(kwargs.get('database'))
        self.cursor = self.connection.cursor()

    def execute_query(self, sql):
        self.cursor.execute(sql)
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


# 命令行参数解析
def default_db_path():
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, 'SweetNothings.db')
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'SweetNothings.db')


COMMANDS = ("talk", "rand", "nothings", "menu", "search")


def _positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"无效的数量: {value}")
    if number < 1:
        raise argparse.ArgumentTypeError(f"数量必须 >= 1: {value}")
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

    return parser.parse_args(argv)


def main():
    args = parse_args()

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
