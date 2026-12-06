# -*- coding: utf-8 -*-
from collections import OrderedDict
import json
import os
import pathlib
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

TMDB_BASE = 'https://api.themoviedb.org/3'
MAX_CACHE_ENTRIES = 2000
CACHE_TTL_SECONDS = 90 * 86400
MAX_NEGATIVE_ENTRIES = 500
NEGATIVE_TTL_SECONDS = 900
API_KEY_DETECT_TTL_SECONDS = 300
MAX_HTTP_BODY_BYTES = 1024 * 1024

RE_YEAR_SUFFIX = re.compile(r'\s*\(\d{4}\)\s*$')
RE_IMDB_ID = re.compile(r'tt\d+', re.IGNORECASE)


class OriginalLanguageResolver:
    def __init__(
        self,
        cache_path,
        addon_data_dir='',
        custom_api_key='',
        auto_detect_api_key=True,
        fenlight_settings_db='',
        log_fn=None,
        max_cache_entries=MAX_CACHE_ENTRIES,
        cache_ttl_seconds=CACHE_TTL_SECONDS,
        negative_ttl_seconds=NEGATIVE_TTL_SECONDS,
    ):
        self.cache_path = cache_path
        self.addon_data_dir = addon_data_dir
        self.fenlight_settings_db = fenlight_settings_db
        self._custom_api_key = (custom_api_key or '').strip()
        self._auto_detect_api_key = bool(auto_detect_api_key)
        self.log = log_fn or (lambda msg: None)
        self._max_cache_entries = max(1, int(max_cache_entries))
        self._cache_ttl = max(0, int(cache_ttl_seconds))
        self._negative_ttl = max(0, int(negative_ttl_seconds))
        self._lock = threading.Lock()
        self._io_lock = threading.Lock()
        self._detected_api_key = ''
        self._detected_api_at = 0.0
        self._negative_cache = OrderedDict()
        self._cache = self._load_cache()

    @property
    def custom_api_key(self):
        with self._lock:
            return self._custom_api_key

    @custom_api_key.setter
    def custom_api_key(self, value):
        with self._lock:
            self._custom_api_key = (value or '').strip()

    @property
    def auto_detect_api_key(self):
        with self._lock:
            return self._auto_detect_api_key

    @auto_detect_api_key.setter
    def auto_detect_api_key(self, value):
        with self._lock:
            new_val = bool(value)
            if new_val != self._auto_detect_api_key:
                self._auto_detect_api_key = new_val
                self._detected_api_key = ''
                self._detected_api_at = 0.0

    def update_api_config(self, custom_api_key, auto_detect_api_key):
        with self._lock:
            self._custom_api_key = (custom_api_key or '').strip()
            new_auto = bool(auto_detect_api_key)
            if new_auto != self._auto_detect_api_key:
                self._auto_detect_api_key = new_auto
                self._detected_api_key = ''
                self._detected_api_at = 0.0

    def _load_cache(self):
        out = OrderedDict()
        now = time.time()
        try:
            if self.cache_path and os.path.isfile(self.cache_path):
                with open(self.cache_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for k, v in data.items():
                        if not isinstance(k, str) or not k:
                            continue
                        if isinstance(v, str) and v.strip():
                            out[k] = (v.strip().lower(), now)
                        elif (
                            isinstance(v, (list, tuple))
                            and len(v) == 2
                            and isinstance(v[0], str)
                            and v[0].strip()
                            and isinstance(v[1], (int, float))
                        ):
                            ts = float(v[1])
                            if self._cache_ttl <= 0 or (now - ts) <= self._cache_ttl:
                                out[k] = (v[0].strip().lower(), ts)
                    while len(out) > self._max_cache_entries:
                        out.popitem(last=False)
        except Exception as exc:
            self.log('cache load failed: %s' % exc)
        return out

    def _cache_get_locked(self, key, now):
        entry = self._cache.get(key)
        if entry is None:
            return ''
        lang, ts = entry
        if self._cache_ttl > 0 and (now - ts) > self._cache_ttl:
            del self._cache[key]
            return ''
        self._cache.move_to_end(key)
        return lang

    def _cache_put_locked(self, key, lang, now):
        self._cache[key] = (lang, now)
        self._cache.move_to_end(key)
        while len(self._cache) > self._max_cache_entries:
            self._cache.popitem(last=False)
        self._negative_cache.pop(key, None)

    def _neg_is_hit_locked(self, keys, now):
        if self._negative_ttl <= 0 or not keys:
            return False
        matched = []
        for key in keys:
            ts = self._negative_cache.get(key)
            if ts is None:
                return False
            if (now - ts) > self._negative_ttl:
                del self._negative_cache[key]
                return False
            matched.append(key)
        for key in matched:
            self._negative_cache.move_to_end(key)
        return True

    def _neg_put_locked(self, keys, now):
        if self._negative_ttl <= 0:
            return
        for key in keys:
            self._negative_cache[key] = now
            self._negative_cache.move_to_end(key)
        while len(self._negative_cache) > MAX_NEGATIVE_ENTRIES:
            self._negative_cache.popitem(last=False)

    def _save_cache(self):
        if not self.cache_path:
            return
        with self._io_lock:
            with self._lock:
                snapshot = {k: [lang, int(ts)] for k, (lang, ts) in self._cache.items()}
            tmp_path = '%s.%d.tmp' % (self.cache_path, threading.get_ident())
            try:
                parent = os.path.dirname(self.cache_path)
                if parent and not os.path.isdir(parent):
                    os.makedirs(parent, exist_ok=True)
                with open(tmp_path, 'w', encoding='utf-8') as f:
                    json.dump(snapshot, f, ensure_ascii=True, separators=(',', ':'))
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp_path, self.cache_path)
            except Exception as exc:
                self.log('cache save failed: %s' % exc)
                try:
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)
                except OSError:
                    pass

    def _read_sqlite_setting(self, db_path, setting_id):
        if not db_path or not os.path.isfile(db_path):
            return ''
        base_uri = pathlib.Path(db_path).resolve().as_uri()
        for suffix in ('?mode=ro', '?mode=ro&immutable=1'):
            con = None
            try:
                con = sqlite3.connect(base_uri + suffix, uri=True, timeout=2.0)
                row = con.execute(
                    'SELECT setting_value FROM settings WHERE setting_id = ? LIMIT 1',
                    (setting_id,),
                ).fetchone()
                if row and row[0]:
                    return str(row[0]).strip()
                return ''
            except Exception as exc:
                if suffix == '?mode=ro&immutable=1':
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

    def _detect_api_key_from_disk(self):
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

    def _get_api_key(self):
        now = time.monotonic()
        with self._lock:
            if self._custom_api_key:
                return self._custom_api_key
            if not self._auto_detect_api_key:
                return ''
            if self._detected_api_at and (now - self._detected_api_at) < API_KEY_DETECT_TTL_SECONDS:
                return self._detected_api_key

        detected = self._detect_api_key_from_disk()
        with self._lock:
            # Re-check in case settings changed while scanning disk
            if self._custom_api_key:
                return self._custom_api_key
            if not self._auto_detect_api_key:
                return ''
            self._detected_api_key = detected
            self._detected_api_at = time.monotonic()
            return detected

    def _http_get_json(self, path, params):
        api_key = str((params or {}).get('api_key') or '')
        url = '%s%s?%s' % (TMDB_BASE, path, urllib.parse.urlencode(params))
        req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'service.autolang/2.1'})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read(MAX_HTTP_BODY_BYTES)
                return json.loads(raw.decode('utf-8'))
        except urllib.error.HTTPError as exc:
            try:
                self.log('TMDB HTTP %s for %s' % (exc.code, path))
            finally:
                try:
                    exc.close()
                except Exception:
                    pass
            return None
        except Exception as exc:
            err_msg = str(exc)
            if api_key:
                err_msg = err_msg.replace(api_key, '***')
            self.log('TMDB request error for %s: %s' % (path, err_msg))
            return None

    def _extract_from_find(self, data, api_key, abort_fn=None):
        if not data:
            return ''
        for bucket in ('movie_results', 'tv_results'):
            items = data.get(bucket) or []
            if items and isinstance(items[0], dict) and items[0].get('original_language'):
                return str(items[0]['original_language']).lower().strip()
        # TV episodes don't carry original_language directly; fetch parent show_id
        ep_items = data.get('tv_episode_results') or []
        if ep_items and isinstance(ep_items[0], dict) and ep_items[0].get('show_id'):
            show_id = str(ep_items[0]['show_id']).strip()
            if show_id.isdigit() and not (abort_fn and abort_fn()):
                show = self._http_get_json('/tv/%s' % urllib.parse.quote(show_id, safe=''), {'api_key': api_key})
                if show and show.get('original_language'):
                    return str(show['original_language']).lower().strip()
        return ''

    def resolve(self, media_type='', tmdb_id='', imdb_id='', tvdb_id='', title='', year='', abort_fn=None):
        """
        Return ISO 639-1 original_language (e.g. 'en', 'ja', 'ko', 'es') or ''.
        media_type: 'movie', 'tv', 'episode', or ''.
        abort_fn: optional zero-arg callable returning True when lookup should abort.
        """
        if abort_fn and abort_fn():
            return ''

        kind = 'tv' if media_type in ('tv', 'tvshow', 'episode') else ('movie' if media_type == 'movie' else '')
        tmdb_str = str(tmdb_id or '').strip()
        if not tmdb_str.isdigit():
            tmdb_str = ''
        imdb_str = str(imdb_id or '').strip()
        if not RE_IMDB_ID.fullmatch(imdb_str):
            imdb_str = ''
        tvdb_str = str(tvdb_id or '').strip()
        if not tvdb_str.isdigit():
            tvdb_str = ''
        title_str = RE_YEAR_SUFFIX.sub('', str(title or '').strip())
        year_str = str(year or '').strip()
        if year_str in ('0', 'None') or not year_str.isdigit():
            year_str = ''

        write_keys = []
        lookup_keys = []
        if tmdb_str:
            if kind:
                k = '%s:%s' % (kind, tmdb_str)
                write_keys.append(k)
                lookup_keys.append(k)
            else:
                lookup_keys.extend(('movie:%s' % tmdb_str, 'tv:%s' % tmdb_str))
        if imdb_str:
            k = 'imdb:%s' % imdb_str.lower()
            write_keys.append(k)
            lookup_keys.append(k)
        if tvdb_str:
            k = 'tvdb:%s' % tvdb_str
            write_keys.append(k)
            lookup_keys.append(k)
        if title_str:
            k = 'title:%s:%s:%s' % (kind or 'any', title_str.lower(), year_str)
            write_keys.append(k)
            lookup_keys.append(k)

        if not lookup_keys:
            return ''

        now = time.time()
        with self._lock:
            for key in lookup_keys:
                hit = self._cache_get_locked(key, now)
                if hit:
                    return hit
            if self._neg_is_hit_locked(lookup_keys, now):
                return ''

        api_key = self._get_api_key()
        if not api_key:
            self.log('no TMDB API key available')
            return ''

        lang = ''
        matched_tmdb_key = ''

        # 1. Direct TMDB ID lookup (never cross movie/tv namespaces when kind is known)
        if tmdb_str:
            endpoints = (kind,) if kind else ('movie', 'tv')
            quoted_tmdb = urllib.parse.quote(tmdb_str, safe='')
            for ep in endpoints:
                if abort_fn and abort_fn():
                    return ''
                data = self._http_get_json('/%s/%s' % (ep, quoted_tmdb), {'api_key': api_key})
                if data and data.get('original_language'):
                    lang = str(data['original_language']).lower().strip()
                    matched_tmdb_key = '%s:%s' % (ep, tmdb_str)
                    break

        # 2. IMDb ID lookup (must match tt\d+)
        if not lang and imdb_str and not (abort_fn and abort_fn()):
            data = self._http_get_json(
                '/find/%s' % urllib.parse.quote(imdb_str, safe=''),
                {'api_key': api_key, 'external_source': 'imdb_id'},
            )
            lang = self._extract_from_find(data, api_key, abort_fn=abort_fn)

        # 3. TVDB ID lookup (used by Jellyfin/Kodi TV libraries)
        if not lang and tvdb_str and not (abort_fn and abort_fn()):
            data = self._http_get_json(
                '/find/%s' % urllib.parse.quote(tvdb_str, safe=''),
                {'api_key': api_key, 'external_source': 'tvdb_id'},
            )
            lang = self._extract_from_find(data, api_key, abort_fn=abort_fn)

        # 4. Title (+ year) search fallback
        if not lang and title_str:
            search_kinds = (kind,) if kind else ('tv', 'movie')
            for sk in search_kinds:
                if abort_fn and abort_fn():
                    return ''
                params = {'api_key': api_key, 'query': title_str}
                if year_str:
                    params['first_air_date_year' if sk == 'tv' else 'year'] = year_str
                data = self._http_get_json('/search/%s' % sk, params)
                results = (data or {}).get('results') or []
                if not results and year_str and not (abort_fn and abort_fn()):
                    # Retry without year in case library year differs by 1
                    data = self._http_get_json('/search/%s' % sk, {'api_key': api_key, 'query': title_str})
                    results = (data or {}).get('results') or []
                if results and isinstance(results[0], dict) and results[0].get('original_language'):
                    lang = str(results[0]['original_language']).lower().strip()
                    break

        if abort_fn and abort_fn():
            return ''

        now_done = time.time()
        if lang:
            keys_to_store = list(write_keys)
            if matched_tmdb_key and matched_tmdb_key not in keys_to_store:
                keys_to_store.append(matched_tmdb_key)
            with self._lock:
                for key in keys_to_store:
                    self._cache_put_locked(key, lang, now_done)
            self._save_cache()
        else:
            with self._lock:
                self._neg_put_locked(lookup_keys, now_done)

        return lang
