import os
import sys

import pytest

import talk_art


def test_default_db_path_source(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert talk_art.default_db_path() == os.path.join(
        os.path.dirname(os.path.abspath(talk_art.__file__)), "SweetNothings.db")


def test_default_db_path_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert talk_art.default_db_path() == os.path.join(str(tmp_path), "SweetNothings.db")


def test_no_args_defaults_to_talk():
    args = talk_art.parse_args([])
    assert args.command is None


def test_main_no_args_runs_talk(monkeypatch):
    called = {}
    monkeypatch.setattr(sys, "argv", ["qinghua"])
    monkeypatch.setattr(talk_art.SweetNothings, "query_talk",
                        lambda self: called.setdefault("call", "talk"))
    monkeypatch.setattr(talk_art.SweetNothings, "query_menu",
                        lambda self: called.setdefault("call", "menu"))
    talk_art.main()
    assert called == {"call": "menu"}


def test_main_talk_with_keyword_searches(monkeypatch):
    called = {}
    monkeypatch.setattr(sys, "argv", ["qinghua", "talk", "撩妹"])
    monkeypatch.setattr(talk_art.SweetNothings, "query_talk",
                        lambda self: called.setdefault("key", self.args.key))
    monkeypatch.setattr(talk_art.SweetNothings, "query_menu",
                        lambda self: called.setdefault("call", "menu"))
    talk_art.main()
    assert called == {"key": "撩妹"}


def test_talk_keyword():
    args = talk_art.parse_args(["talk", "撩妹"])
    assert args.command == "talk"
    assert args.keyword == "撩妹"


def test_rand_count_default_and_custom():
    assert talk_art.parse_args(["rand"]).count == 20
    assert talk_art.parse_args(["rand", "5"]).count == 5


def test_rand_rejects_invalid_count():
    with pytest.raises(SystemExit):
        talk_art.parse_args(["rand", "0"])
    with pytest.raises(SystemExit):
        talk_art.parse_args(["rand", "abc"])


def test_nothings_keyword():
    args = talk_art.parse_args(["nothings", "月亮"])
    assert args.command == "nothings"
    assert args.keyword == "月亮"


def test_menu_category():
    assert talk_art.parse_args(["menu"]).category == ""
    assert talk_art.parse_args(["menu", "12"]).category == "12"


def test_bare_keyword_becomes_search():
    args = talk_art.parse_args(["撩妹"])
    assert args.command == "search"
    assert args.keyword == "撩妹"


def test_global_options_before_and_after_subcommand():
    assert talk_art.parse_args(["--db-name", "x.db", "talk", "k"]).db_name == "x.db"
    assert talk_art.parse_args(["talk", "k", "--db-name", "y.db"]).db_name == "y.db"


def test_old_flags_removed():
    with pytest.raises(SystemExit):
        talk_art.parse_args(["--type=rand_nothings"])
