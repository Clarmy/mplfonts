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


def _symlink_or_skip(link, target):
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symbolic links unavailable: {exc}")


@pytest.mark.parametrize("dangling", [False, True])
def test_init_and_reset_preserve_config_symlink(rc_dirs, tmp_path, dangling):
    rc_dirs.mkdir()
    target = tmp_path / "external-rc"
    if not dangling:
        target.write_text("axes.unicode_minus: True\n")
    rc = rc_dirs / "matplotlibrc"
    _symlink_or_skip(rc, target)
    # Windows returns a fully qualified substitution path from readlink.
    original_link = rc.readlink()
    if not dangling:
        assert rc.samefile(target)
    backup = rc_dirs / "matplotlibrc.backup"

    cli.init()
    cli.init()
    assert not rc.is_symlink()
    assert rc.read_text() == "axes.unicode_minus: False\n"
    assert backup.is_symlink()
    assert backup.readlink() == original_link
    if not dangling:
        assert backup.samefile(target)
    if dangling:
        assert not target.exists()
    else:
        assert target.read_text() == "axes.unicode_minus: True\n"

    manage.reset_rc()
    assert rc.is_symlink()
    assert rc.readlink() == original_link
    assert not backup.is_symlink()
    if dangling:
        assert not target.exists()
        # Materialize only the original target after reset, proving the
        # recovered dangling link actually points there on older Windows.
        target.write_text("axes.unicode_minus: True\n")
    assert rc.samefile(target)
    assert rc.read_text() == "axes.unicode_minus: True\n"
    assert target.read_text() == "axes.unicode_minus: True\n"


def test_failed_update_leaves_existing_config(rc_dirs, tmp_path, monkeypatch):
    rc_dirs.mkdir()
    rc = rc_dirs / "matplotlibrc"
    rc.write_text("axes.unicode_minus: True\n")
    with pytest.raises(FileNotFoundError):
        manage.update_custom_rc(tmp_path / "missing-rc")
    assert rc.read_text() == "axes.unicode_minus: True\n"
    assert not list(rc_dirs.glob(".matplotlibrc-*"))
