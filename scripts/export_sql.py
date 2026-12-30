#!/usr/bin/env python3
"""把 SweetNothings.db 导出为 MySQL 导入用的 SQL 文件（resources/SweetNothings.sql）。

默认导出 talk_art、nothings 两张表，格式与现有 resources/SweetNothings.sql 一致。

用法：
    python scripts/export_sql.py                         # 默认导出到 resources/SweetNothings.sql
    python scripts/export_sql.py --out /tmp/dump.sql
"""
import argparse
import os
import sqlite3
import sys
from datetime import datetime

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.backend.db import default_db_path

TABLES = {
    "nothings": {
        "schema": """CREATE TABLE `nothings` (
  `id` int(10) unsigned NOT NULL AUTO_INCREMENT,
  `sentence` text CHARACTER SET utf8mb4,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT={auto_increment} DEFAULT CHARSET=utf8;""",
        "columns": ["id", "sentence"],
    },
    "talk_art": {
        "schema": """CREATE TABLE `talk_art` (
  `id` int(10) unsigned NOT NULL AUTO_INCREMENT,
  `title` varchar(255) DEFAULT NULL,
  `content` text,
  `pasterCatName` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT={auto_increment} DEFAULT CHARSET=utf8;""",
        "columns": ["id", "title", "content", "pasterCatName"],
    },
}


def escape_sql(value):
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        return str(value)
    s = str(value)
    s = s.replace("\\", "\\\\")
    s = s.replace("'", "\\'")
    s = s.replace("\x00", "\\0")
    s = s.replace("\x1a", "\\Z")
    s = s.replace("\r", "\\r")
    s = s.replace("\n", "\\n")
    return f"'{s}'"


def export(db_path, out_path):
    conn = sqlite3.connect(db_path)
    lines = [
        "/*",
        " MySQL dump regenerated from SweetNothings.db",
        " Source Schema         : SweetNothings",
        " Target Server Type    : MySQL",
        " File Encoding         : 65001",
        "",
        f" Date: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}",
        "*/",
        "",
        "SET NAMES utf8mb4;",
        "SET FOREIGN_KEY_CHECKS = 0;",
    ]
    total = 0
    for table, spec in TABLES.items():
        cols = spec["columns"]
        rows = conn.execute(
            f"SELECT {', '.join(cols)} FROM {table} ORDER BY id"
        ).fetchall()
        max_id = max((r[0] for r in rows), default=0)
        lines += [
            "",
            "-- ----------------------------",
            f"-- Table structure for {table}",
            "-- ----------------------------",
            f"DROP TABLE IF EXISTS `{table}`;",
            spec["schema"].format(auto_increment=max_id + 1),
            "",
            "-- ----------------------------",
            f"-- Records of {table}",
            "-- ----------------------------",
            "BEGIN;",
        ]
        for row in rows:
            values = ", ".join(escape_sql(v) for v in row)
            lines.append(f"INSERT INTO `{table}` VALUES ({values});")
        lines += ["COMMIT;"]
        total += len(rows)
    lines += ["", "SET FOREIGN_KEY_CHECKS = 1;", ""]
    conn.close()

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return total


def main():
    ap = argparse.ArgumentParser(description="把 SweetNothings.db 导出为 MySQL SQL 文件")
    ap.add_argument("--db", default=default_db_path(), help="SQLite 数据库路径")
    ap.add_argument("--out", default=os.path.join(_ROOT, "resources", "SweetNothings.sql"))
    args = ap.parse_args()

    n = export(args.db, args.out)
    size = os.path.getsize(args.out)
    print(f"已导出 {n} 行 -> {args.out} ({size / 1024 / 1024:.2f} MB)")


if __name__ == "__main__":
    main()
