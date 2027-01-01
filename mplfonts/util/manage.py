import os
import shutil
import tempfile
from glob import glob
from struct import error as StructError

import matplotlib
import matplotlib.font_manager
from matplotlib.ft2font import FT2Font
from fontmeta import FontMeta
from fontTools.ttLib import TTLibError

from mplfonts.conf import FONT_DIR, RC_DIR

MPL_FONT_PATH = os.path.join(matplotlib.get_data_path(), "fonts/ttf")


def use_font(font="Noto Sans CJK SC"):
    """To choose the font that you want to use

    Args:
        font (str, optional): The font name that you want to use.
                              Defaults to 'Noto Sans CJK SC'.
    """
    matplotlib.rcParams["font.family"] = "sans-serif"
    matplotlib.rcParams["font.sans-serif"] = [font, "sans-serif"]
    matplotlib.rcParams["axes.unicode_minus"] = False


def update_custom_rc(custom_rc=None):
    """To update matplotlibrc by custom one

    Args:
        custom_rc (str, optional): The file path of matplotlibrc.
                                   Defaults to None.
    """
    install_fonts()
    if not custom_rc:
        custom_rc = os.path.join(RC_DIR, "matplotlibrc")
    config_dir = matplotlib.get_configdir()
    os.makedirs(config_dir, exist_ok=True)
    rc_fp = os.path.join(config_dir, "matplotlibrc")
    backup_fp = rc_fp + ".backup"
    # Keep a symbolic link itself, not the contents of its target.
    # lexists also detects dangling links and protects an existing backup.
    if os.path.lexists(rc_fp) and not os.path.lexists(backup_fp):
        shutil.copy2(rc_fp, backup_fp, follow_symlinks=False)

    # Stage a regular file in the same directory and atomically replace
    # the config entry, rather than following a symlink to write elsewhere.
    fd, staged_fp = tempfile.mkstemp(prefix=".matplotlibrc-", dir=config_dir)
    os.close(fd)
    try:
        shutil.copy2(custom_rc, staged_fp)
        os.replace(staged_fp, rc_fp)
    finally:
        if os.path.lexists(staged_fp):
            os.unlink(staged_fp)


def reset_rc():
    """To reset your matplotlibrc"""
    rc_fp = os.path.join(matplotlib.get_configdir(), "matplotlibrc")
    backup_rc_fp = rc_fp + ".backup"
    if os.path.lexists(backup_rc_fp):
        os.replace(backup_rc_fp, rc_fp)
    else:
        print("Sorry, no backup rc file to reset.")


def get_font_name(font_fp):
    """Get font's name

    Args:
        font_fp (str): The font file path

    Returns:
        str: font name
    """
    meta_instance = FontMeta(font_fp)
    try:
        return meta_instance.get_data()["full_font_name"]
    finally:
        meta_instance.FONT.close()


def update_rc_font_list(font_names, rcfp=None):
    if not rcfp:
        rcfp = os.path.join(RC_DIR, "matplotlibrc")

    with open(rcfp, encoding="utf-8", errors="ignore") as f:
        content = f.readlines()

    font_list_text = "font.sans-serif: " + ", ".join(font_names) + "sans-serif\n"
    for n, line in enumerate(content):
        if line.startswith("font.sans-serif"):
            break

    content[n] = font_list_text

    with open(rcfp, "w", encoding="utf-8") as f:
        f.write("".join(content))


def _validate_font(path, read_name):
    """Check that a file can actually be read by Matplotlib."""
    # Do not mistake a directory or a permission problem for damaged data.
    with open(path, "rb"):
        pass
    name = get_font_name(path) if read_name else None
    FT2Font(os.fspath(path))
    return name


def _existing_font(path, read_name):
    """Return whether the destination is a usable font and its name."""
    if not os.path.lexists(path):
        return False, None
    try:
        return True, _validate_font(path, read_name)
    except FileNotFoundError:
        if not os.path.islink(path):
            raise
        return False, None
    except (TTLibError, StructError, RuntimeError):
        return False, None


def _backup_invalid_font(path):
    # Keep the backup in the same directory so relative symbolic links
    # still refer to the original target. The suffix is not a font type.
    fd, backup = tempfile.mkstemp(
        prefix=os.path.basename(path) + ".", suffix=".mplfonts-backup",
        dir=os.path.dirname(path),
    )
    os.close(fd)
    try:
        if os.path.islink(path):
            os.unlink(backup)
        shutil.copy2(path, backup, follow_symlinks=False)
    except BaseException:
        if os.path.lexists(backup):
            os.unlink(backup)
        raise
    return backup


def _install_font(font_fp, read_name):
    """Retain good existing fonts; safely recover an unusable copy."""
    mpl_font_fp = os.path.join(MPL_FONT_PATH, os.path.basename(font_fp))
    valid, name = _existing_font(mpl_font_fp, read_name)
    if valid:
        return name

    # Copy and validate before touching the destination, including when a
    # previous interrupted installation has left a truncated font behind.
    fd, staged_fp = tempfile.mkstemp(prefix=".mplfonts-font-", suffix=".tmp",
                                    dir=MPL_FONT_PATH)
    os.close(fd)
    backup = None
    try:
        shutil.copy2(font_fp, staged_fp)
        name = _validate_font(staged_fp, read_name)
        # Another installation may have already completed the same copy.
        valid, existing_name = _existing_font(mpl_font_fp, read_name)
        if valid:
            return existing_name
        if os.path.lexists(mpl_font_fp):
            backup = _backup_invalid_font(mpl_font_fp)
        # Replace the directory entry, never write through a symbolic link.
        os.replace(staged_fp, mpl_font_fp)
        matplotlib.font_manager.fontManager.addfont(mpl_font_fp)
        if backup:
            print(f"Warning: Repaired invalid font {mpl_font_fp}; "
                  f"original saved to {backup}")
        return name
    finally:
        if os.path.lexists(staged_fp):
            os.unlink(staged_fp)


def install_fonts(font_dir=None):
    """To install all fonts in a specific directory

    Args:
        font_dir (str, optional): The directory that storing font files.
                                  Defaults to None.
    """
    if not font_dir:
        font_dir = FONT_DIR
    font_fps = glob(os.path.join(font_dir, "*.[ot]tf"))
    font_names = [_install_font(src_font_fp, read_name=True)
                  for src_font_fp in font_fps]
    update_rc_font_list(font_names)


def install_font(font_fp):
    """To install one font by specific font file(otf)

    Args:
        font_fp (str, optional): The font file's path.
    """
    _install_font(font_fp, read_name=False)


def list_font() -> list:
    """To list font names for choosing

    Returns:
        list: Font names
    """
    result = []
    for font in matplotlib.font_manager.fontManager.ttflist:
        print(f"{font.name}:\n{font.fname}\n---------------")

    return result


if __name__ == "__main__":
    pass
