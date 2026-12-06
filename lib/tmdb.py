# -*- coding: utf-8 -*-
import json
import os
import pathlib
import re
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

TMDB_BASE = 'https://api.themoviedb.org/3'


class OriginalLanguageResolver:
    def __init__(
        self,
        cache_path,
        addon_data_dir='',
        custom_api_key='',
        auto_detect_api_key=True,
        fenlight_settings_db='',
        log_fn=None,
    ):
        self.cache_path = cache_path
        self.addon_data_dir = addon_data_dir
        self.fenlight_settings_db = fenlight_settings_db
        self.custom_api_key = (custom_api_key or '').strip()
        self.auto_detect_api_key = bool(auto_detect_api_key)
        self.log = log_fn or (lambda msg: None)
        self._lock = threading.Lock()
        self._cache = self._load_cache()

    def _load_cache(self):
        try:
            if self.cache_path and os.path.isfile(self.cache_path):
                with open(self.cache_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
        except Exception as exc:
            self.log('cache load failed: %s' % exc)
        return {}

    def _save_cache(self):
        if not self.cache_path:
            return
        with self._lock:
            try:
                parent = os.path.dirname(self.cache_path)
                if parent and not os.path.isdir(parent):
                    os.makedirs(parent, exist_ok=True)
                tmp_path = '%s.%d.tmp' % (self.cache_path, threading.get_ident())
                with open(tmp_path, 'w', encoding='utf-8') as f:
                    json.dump(dict(self._cache), f, ensure_ascii=True, indent=2)
                os.replace(tmp_path, self.cache_path)
            except Exception as exc:
                self.log('cache save failed: %s' % exc)

    def _read_sqlite_setting(self, db_path, setting_id):
        if not db_path or not os.path.isfile(db_path):
            return ''
        con = None
        try:
            uri = pathlib.Path(db_path).resolve().as_uri() + '?mode=ro'
            con = sqlite3.connect(uri, uri=True, timeout=2.0)
            row = con.execute(
                'SELECT setting_value FROM settings WHERE setting_id = ? LIMIT 1',
                (setting_id,),
            ).fetchone()
            if row and row[0]:
                return str(row[0]).strip()
        except Exception as exc:
            self.log('reading %s failed: %s' % (db_path, exc))
        finally:
            if con:
                try:
                    con.close()
                except Exception:
                    pass
        return ''

    def _read_xml_setting(self, xml_path, setting_id):
        if not xml_path or not os.path.isfile(xml_path):
            return ''
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            for elem in root.findall('.//setting'):
                if elem.attrib.get('id') == setting_id:
                    val = (elem.text or elem.attrib.get('value') or '').strip()
                    if val:
                        return val
        except Exception as exc:
            self.log('reading %s failed: %s' % (xml_path, exc))
        return ''

    def _get_api_key(self):
        if self.custom_api_key:
            return self.custom_api_key
        if not self.auto_detect_api_key:
            return ''

        # 1. Explicit Fen Light DB path (if provided)
        if self.fenlight_settings_db:
            key = self._read_sqlite_setting(self.fenlight_settings_db, 'tmdb_api')
            if key:
                return key

        # 2. Auto-detect from common Kodi addons inside addon_data
        if self.addon_data_dir and os.path.isdir(self.addon_data_dir):
            sqlite_sources = (
                ('plugin.video.fenlight', 'databases/settings.db', 'tmdb_api'),
                ('plugin.video.fen', 'databases/settings.db', 'tmdb_api'),
            )
            for addon_name, rel_path, key_id in sqlite_sources:
                key = self._read_sqlite_setting(os.path.join(self.addon_data_dir, addon_name, rel_path), key_id)
                if key:
                    return key

            xml_sources = (
                ('plugin.video.themoviedb.helper', 'settings.xml', 'tmdb_api_key'),
                ('plugin.video.umbrella', 'settings.xml', 'tmdb.apikey'),
                ('plugin.video.pov', 'settings.xml', 'tmdb_api'),
            )
            for addon_name, rel_path, key_id in xml_sources:
                key = self._read_xml_setting(os.path.join(self.addon_data_dir, addon_name, rel_path), key_id)
                if key:
                    return key

        return ''

    def _http_get_json(self, path, params):
        url = '%s%s?%s' % (TMDB_BASE, path, urllib.parse.urlencode(params))
        req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'service.autolang/2.0'})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as exc:
            self.log('TMDB HTTP %s for %s' % (exc.code, path))
            return None
        except Exception as exc:
            self.log('TMDB request error for %s: %s' % (path, exc))
            return None

    def _extract_from_find(self, data, api_key):
        if not data:
            return ''
        for bucket in ('movie_results', 'tv_results'):
            items = data.get(bucket) or []
            if items and items[0].get('original_language'):
                return str(items[0]['original_language']).lower().strip()
        # TV episodes don't carry original_language directly; fetch parent show_id
        ep_items = data.get('tv_episode_results') or []
        if ep_items and ep_items[0].get('show_id'):
            show = self._http_get_json('/tv/%s' % ep_items[0]['show_id'], {'api_key': api_key})
            if show and show.get('original_language'):
                return str(show['original_language']).lower().strip()
        return ''

    def resolve(self, media_type='', tmdb_id='', imdb_id='', tvdb_id='', title='', year=''):
        """
        Return ISO 639-1 original_language (e.g. 'en', 'ja', 'ko', 'es') or ''.
        media_type: 'movie', 'tv', 'episode', or ''.
        """
        kind = 'tv' if media_type in ('tv', 'tvshow', 'episode') else ('movie' if media_type == 'movie' else '')
        tmdb_str = str(tmdb_id or '').strip()
        imdb_str = str(imdb_id or '').strip()
        if imdb_str and not imdb_str.lower().startswith('tt'):
            imdb_str = ''
        tvdb_str = str(tvdb_id or '').strip()
        title_str = re.sub(r'\s*\(\d{4}\)\s*$', '', str(title or '').strip())
        year_str = str(year or '').strip()
        if year_str in ('0', 'None'):
            year_str = ''

        cache_keys = []
        if tmdb_str and kind:
            cache_keys.append('%s:%s' % (kind, tmdb_str))
        if imdb_str:
            cache_keys.append('imdb:%s' % imdb_str)
        if tvdb_str:
            cache_keys.append('tvdb:%s' % tvdb_str)
        if title_str:
            cache_keys.append('title:%s:%s:%s' % (kind or 'any', title_str.lower(), year_str))

        with self._lock:
            for key in cache_keys:
                if key in self._cache and self._cache[key]:
                    return self._cache[key]

        api_key = self._get_api_key()
        if not api_key:
            self.log('no TMDB API key available')
            return ''

        lang = ''

        # 1. Direct TMDB ID lookup (never cross movie/tv namespaces when kind is known)
        if tmdb_str:
            endpoints = [kind] if kind else ['movie', 'tv']
            for ep in endpoints:
                data = self._http_get_json('/%s/%s' % (ep, tmdb_str), {'api_key': api_key})
                if data and data.get('original_language'):
                    lang = str(data['original_language']).lower().strip()
                    with self._lock:
                        self._cache['%s:%s' % (ep, tmdb_str)] = lang
                    break

        # 2. IMDb ID lookup (must start with 'tt')
        if not lang and imdb_str:
            data = self._http_get_json(
                '/find/%s' % imdb_str,
                {'api_key': api_key, 'external_source': 'imdb_id'},
            )
            lang = self._extract_from_find(data, api_key)

        # 3. TVDB ID lookup (used by Jellyfin/Kodi TV libraries)
        if not lang and tvdb_str:
            data = self._http_get_json(
                '/find/%s' % tvdb_str,
                {'api_key': api_key, 'external_source': 'tvdb_id'},
            )
            lang = self._extract_from_find(data, api_key)

        # 4. Title (+ year) search fallback
        if not lang and title_str:
            search_kinds = [kind] if kind else ['tv', 'movie']
            for sk in search_kinds:
                params = {'api_key': api_key, 'query': title_str}
                if year_str:
                    params['first_air_date_year' if sk == 'tv' else 'year'] = year_str
                data = self._http_get_json('/search/%s' % sk, params)
                results = (data or {}).get('results') or []
                if not results and year_str:
                    # Retry without year in case library year differs by 1
                    data = self._http_get_json('/search/%s' % sk, {'api_key': api_key, 'query': title_str})
                    results = (data or {}).get('results') or []
                if results and results[0].get('original_language'):
                    lang = str(results[0]['original_language']).lower().strip()
                    break

        if lang:
            with self._lock:
                for key in cache_keys:
                    self._cache[key] = lang
            self._save_cache()

        return lang
