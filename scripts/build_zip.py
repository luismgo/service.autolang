#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build an installable Kodi addon zip (service.autolang-<version>.zip)."""
import os
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON_XML = os.path.join(ROOT, 'addon.xml')
INCLUDE_FILES = ('addon.xml', 'LICENSE', 'service.py', 'rules.example.json')
INCLUDE_DIRS = ('lib', 'resources')


def build():
    tree = ET.parse(ADDON_XML)
    addon = tree.getroot()
    addon_id = addon.attrib['id']
    version = addon.attrib['version']

    dist_dir = os.path.join(ROOT, 'dist')
    os.makedirs(dist_dir, exist_ok=True)
    zip_path = os.path.join(dist_dir, '%s-%s.zip' % (addon_id, version))

    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for fname in INCLUDE_FILES:
            full = os.path.join(ROOT, fname)
            if os.path.isfile(full):
                zf.write(full, os.path.join(addon_id, fname))

        for dname in INCLUDE_DIRS:
            base_dir = os.path.join(ROOT, dname)
            for dirpath, dirnames, filenames in os.walk(base_dir):
                dirnames[:] = [d for d in sorted(dirnames) if d != '__pycache__']
                for fname in sorted(filenames):
                    if fname.endswith(('.pyc', '.pyo')):
                        continue
                    full = os.path.join(dirpath, fname)
                    rel = os.path.relpath(full, ROOT)
                    zf.write(full, os.path.join(addon_id, rel))

    print(zip_path)
    return zip_path


if __name__ == '__main__':
    build()
