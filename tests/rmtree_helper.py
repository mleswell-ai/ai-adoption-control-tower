"""Test clean-up helper: shutil.rmtree that clears the Windows read-only bit and retries.

Same pattern as tests/t37_helpers.remove_project and tests/test_flags.py, kept in a tiny module
so the tests that need it do not import the heavier T37 helpers. Standard-library Python only.
"""
import os
import shutil
import stat
import sys


def _clear_read_only(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_tree(path):
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_clear_read_only)
    else:
        shutil.rmtree(path, onerror=_clear_read_only)
