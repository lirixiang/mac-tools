import os
import sys

import talk_art


def test_default_db_path_source(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert talk_art.default_db_path() == os.path.join(
        os.path.dirname(os.path.abspath(talk_art.__file__)), "SweetNothings.db")


def test_default_db_path_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert talk_art.default_db_path() == os.path.join(str(tmp_path), "SweetNothings.db")
