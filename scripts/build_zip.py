#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build an installable Kodi addon zip (service.autolang-<version>.zip)."""
import os
import posixpath
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON_XML = os.path.join(ROOT, 'addon.xml')
INCLUDE_FILES = ('addon.xml', 'LICENSE', 'service.py', 'rules.example.json')
INCLUDE_DIRS = ('lib', 'resources')
EXCLUDED_FILENAMES = frozenset(('Thumbs.db', 'desktop.ini'))
EXCLUDED_SUFFIXES = ('.pyc', '.pyo', '.swp', '.swo', '.bak', '~')


def _is_excluded_name(name):
    return name.startswith('.') or name == '__pycache__' or name in EXCLUDED_FILENAMES or name.endswith(EXCLUDED_SUFFIXES)


def _to_arcname(addon_id, rel_path):
    parts = [addon_id] + [p for p in rel_path.replace('\\', '/').split('/') if p and p != '.']
    return posixpath.join(*parts)


def build():
    tree = ET.parse(ADDON_XML)
    addon = tree.getroot()
    addon_id = addon.attrib['id']
    version = addon.attrib['version']

    for fname in INCLUDE_FILES:
        full = os.path.join(ROOT, fname)
        if not os.path.isfile(full):
            raise FileNotFoundError('Required file missing: %s' % full)

    for dname in INCLUDE_DIRS:
        base_dir = os.path.join(ROOT, dname)
        if not os.path.isdir(base_dir):
            raise FileNotFoundError('Required directory missing: %s' % base_dir)

    dist_dir = os.path.join(ROOT, 'dist')
    os.makedirs(dist_dir, exist_ok=True)
    zip_path = os.path.join(dist_dir, '%s-%s.zip' % (addon_id, version))
    tmp_path = '%s.%d.tmp' % (zip_path, os.getpid())

    try:
        with zipfile.ZipFile(tmp_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            for fname in INCLUDE_FILES:
                full = os.path.join(ROOT, fname)
                zf.write(full, _to_arcname(addon_id, fname))

            for dname in INCLUDE_DIRS:
                base_dir = os.path.join(ROOT, dname)
                for dirpath, dirnames, filenames in os.walk(base_dir):
                    dirnames[:] = [d for d in sorted(dirnames) if not _is_excluded_name(d)]
                    for fname in sorted(filenames):
                        if _is_excluded_name(fname):
                            continue
                        full = os.path.join(dirpath, fname)
                        rel = os.path.relpath(full, ROOT)
                        zf.write(full, _to_arcname(addon_id, rel))
        os.replace(tmp_path, zip_path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise

    print(zip_path)
    return zip_path


if __name__ == '__main__':
    build()
