"""Regression tests for malformed font files (GitHub issue #9)."""

import os
import shutil
from pathlib import Path

import pytest
from fontTools.ttLib import TTLibError
from matplotlib.ft2font import FT2Font

from mplfonts.conf import FONT_DIR
from mplfonts.util import manage


@pytest.fixture
def font_paths(tmp_path, monkeypatch):
    sources = tmp_path / "sources"
    installed = tmp_path / "installed"
    sources.mkdir()
    installed.mkdir()
    source = sources / "SimHei.ttf"
    shutil.copy2(Path(FONT_DIR) / source.name, source)
    monkeypatch.setattr(manage, "MPL_FONT_PATH", str(installed))
    monkeypatch.setattr(manage, "RC_DIR", str(tmp_path))
    (tmp_path / "matplotlibrc").write_text("font.sans-serif: sans-serif\n")
    registered = []
    monkeypatch.setattr(manage.matplotlib.font_manager.fontManager,
                        "addfont", lambda name: registered.append(Path(name)))
    return source, installed / source.name, registered


def backups(dest):
    return list(dest.parent.glob(dest.name + ".*.mplfonts-backup"))


def assert_no_staged_files(dest):
    assert not list(dest.parent.glob(".mplfonts-font-*"))


def symlink_or_skip(path, target, directory=False):
    try:
        path.symlink_to(target, target_is_directory=directory)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symbolic links unavailable: {exc}")


def test_install_fonts_repairs_corrupt_cached_font(font_paths):
    source, dest, registered = font_paths
    bad = b"version https://git-lfs.github.com/spec/v1\n"
    dest.write_bytes(bad)
    with pytest.raises(TTLibError, match="Not a TrueType or OpenType"):
        manage.get_font_name(dest)
    manage.install_fonts(source.parent)
    assert dest.read_bytes() == source.read_bytes()
    assert FT2Font(os.fspath(dest)).get_charmap()
    assert registered == [dest]
    assert len(backups(dest)) == 1
    assert backups(dest)[0].read_bytes() == bad
    manage.install_fonts(source.parent)
    assert len(backups(dest)) == 1
    assert registered == [dest]
    assert_no_staged_files(dest)


def test_install_font_repairs_truncated_cached_font(font_paths):
    source, dest, registered = font_paths
    bad = b"\x00\x01\x00\x00"
    dest.write_bytes(bad)
    manage.install_font(source)
    assert dest.read_bytes() == source.read_bytes()
    assert backups(dest)[0].read_bytes() == bad
    assert registered == [dest]
    assert_no_staged_files(dest)


def test_keep_good_existing_font_with_same_filename(font_paths):
    source, dest, registered = font_paths
    shutil.copy2(Path(FONT_DIR) / "NotoSansCJKsc-Regular.otf", dest)
    original = dest.read_bytes()
    manage.install_fonts(source.parent)
    manage.install_font(source)
    assert dest.read_bytes() == original
    assert not backups(dest)
    assert not registered
    assert_no_staged_files(dest)


def test_keep_good_existing_symlink(font_paths, tmp_path):
    source, dest, registered = font_paths
    target = tmp_path / "other.ttf"
    shutil.copy2(source, target)
    symlink_or_skip(dest, os.path.relpath(target, dest.parent))
    original_link = dest.readlink()
    manage.install_fonts(source.parent)
    assert dest.is_symlink()
    assert dest.readlink() == original_link
    assert dest.samefile(target)
    assert not backups(dest)
    assert not registered


@pytest.mark.parametrize("dangling", [False, True])
def test_repair_bad_symlink_without_touching_external_target(
    font_paths, tmp_path, dangling
):
    source, dest, registered = font_paths
    target = tmp_path / "other.ttf"
    if not dangling:
        target.write_bytes(b"damaged external font")
    symlink_or_skip(dest, os.path.relpath(target, dest.parent))
    original_link = dest.readlink()
    manage.install_fonts(source.parent)
    assert not dest.is_symlink()
    assert dest.read_bytes() == source.read_bytes()
    backup = backups(dest)[0]
    assert backup.is_symlink()
    assert backup.readlink() == original_link
    if dangling:
        assert not target.exists()
    else:
        assert backup.samefile(target)
        assert target.read_bytes() == b"damaged external font"
    assert registered == [dest]
    assert_no_staged_files(dest)


@pytest.mark.parametrize("as_symlink", [False, True])
def test_directory_at_font_path_is_never_replaced(
    font_paths, tmp_path, as_symlink
):
    source, dest, registered = font_paths
    if as_symlink:
        target = tmp_path / "directory"
        target.mkdir()
        symlink_or_skip(dest, os.path.relpath(target, dest.parent), directory=True)
    else:
        target = dest
        target.mkdir()
    (target / "keep.txt").write_text("do not replace a directory")
    with pytest.raises(OSError):
        manage.install_fonts(source.parent)
    assert dest.is_dir()
    assert dest.is_symlink() == as_symlink
    assert (target / "keep.txt").read_text() == "do not replace a directory"
    assert not backups(dest)
    assert not registered
    assert_no_staged_files(dest)


@pytest.mark.parametrize("existing", [False, True])
def test_invalid_source_does_not_create_or_replace_destination(
    font_paths, existing
):
    source, dest, registered = font_paths
    source.write_bytes(b"not a font")
    original = b"old damaged font"
    if existing:
        dest.write_bytes(original)
    with pytest.raises(TTLibError):
        manage.install_fonts(source.parent)
    if existing:
        assert dest.read_bytes() == original
    else:
        assert not dest.exists()
    assert not backups(dest)
    assert not registered
    assert_no_staged_files(dest)


def test_interrupted_copy_leaves_destination_untouched(font_paths, monkeypatch):
    source, dest, registered = font_paths
    original = b"damaged existing font"
    dest.write_bytes(original)
    real_copy = shutil.copy2

    def fail_copy(src, dst, *args, **kwargs):
        if Path(dst).name.startswith(".mplfonts-font-"):
            Path(dst).write_bytes(b"unfinished font")
            raise OSError("copy interrupted")
        return real_copy(src, dst, *args, **kwargs)

    monkeypatch.setattr(manage.shutil, "copy2", fail_copy)
    with pytest.raises(OSError, match="copy interrupted"):
        manage.install_fonts(source.parent)
    assert dest.read_bytes() == original
    assert not backups(dest)
    assert not registered
    assert_no_staged_files(dest)


def test_failed_backup_does_not_replace_destination(font_paths, monkeypatch):
    source, dest, registered = font_paths
    original = b"damaged existing font"
    dest.write_bytes(original)
    real_copy = shutil.copy2

    def fail_backup(src, dst, *args, **kwargs):
        if str(dst).endswith(".mplfonts-backup"):
            raise OSError("backup interrupted")
        return real_copy(src, dst, *args, **kwargs)

    monkeypatch.setattr(manage.shutil, "copy2", fail_backup)
    with pytest.raises(OSError, match="backup interrupted"):
        manage.install_fonts(source.parent)
    assert dest.read_bytes() == original
    assert not backups(dest)
    assert not registered
    assert_no_staged_files(dest)


def test_failed_replace_preserves_destination_and_backup(
    font_paths, monkeypatch
):
    source, dest, registered = font_paths
    original = b"damaged existing font"
    dest.write_bytes(original)

    def fail_replace(src, dst):
        raise OSError("replace interrupted")

    monkeypatch.setattr(manage.os, "replace", fail_replace)
    with pytest.raises(OSError, match="replace interrupted"):
        manage.install_fonts(source.parent)
    assert dest.read_bytes() == original
    assert backups(dest)[0].read_bytes() == original
    assert not registered
    assert_no_staged_files(dest)
