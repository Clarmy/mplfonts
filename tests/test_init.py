import matplotlib
import pytest

from mplfonts.bin import cli
from mplfonts.util import manage


@pytest.fixture
def rc_dirs(tmp_path, monkeypatch):
    source = tmp_path / "matplotlibrc"
    source.write_text("axes.unicode_minus: False\n")
    monkeypatch.setattr(manage, "RC_DIR", str(tmp_path))
    monkeypatch.setattr(manage, "install_fonts", lambda: None)
    monkeypatch.setattr(cli, "install_fonts", lambda: None)
    config = tmp_path / "config"
    monkeypatch.setattr(matplotlib, "get_configdir", lambda: str(config))
    monkeypatch.setattr(matplotlib, "get_cachedir", lambda: str(config))
    return config


def test_missing_config_directory(rc_dirs):
    manage.update_custom_rc()
    assert (rc_dirs / "matplotlibrc").read_text() == "axes.unicode_minus: False\n"


def test_init_twice_with_shared_config_and_cache(rc_dirs):
    rc_dirs.mkdir()
    font_cache = rc_dirs / "fontlist-v330.json"
    font_cache.touch()
    dotted_cache = rc_dirs / "fontlist-v3.11.0.json"
    dotted_cache.touch()
    unrelated_cache = rc_dirs / "fontlist-vcustom.json"
    unrelated_cache.touch()
    unrelated = rc_dirs / "other.json"
    unrelated.touch()
    cli.init()
    cli.init()
    assert (rc_dirs / "matplotlibrc").read_text() == "axes.unicode_minus: False\n"
    assert unrelated.exists()
    assert not font_cache.exists()
    assert not dotted_cache.exists()
    assert unrelated_cache.exists()


def test_separate_cache_and_config(rc_dirs, tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(matplotlib, "get_cachedir", lambda: str(cache))
    rc_dirs.mkdir()
    rc = rc_dirs / "matplotlibrc"
    rc.write_text("axes.unicode_minus: True\n")
    cli.init()
    cli.init()
    assert rc.read_text() == "axes.unicode_minus: False\n"
    manage.reset_rc()
    assert rc.read_text() == "axes.unicode_minus: True\n"
