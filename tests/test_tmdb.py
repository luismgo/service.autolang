# -*- coding: utf-8 -*-
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

from lib.tmdb import OriginalLanguageResolver


class TestOriginalLanguageResolver(unittest.TestCase):
    def test_cache_hit_skips_http(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, 'cache.json')
            resolver = OriginalLanguageResolver(cache_path=cache_path, custom_api_key='fake')
            with patch.object(resolver, '_http_get_json', return_value={'original_language': 'ja'}) as mock_http:
                self.assertEqual(resolver.resolve(media_type='tv', tmdb_id='1399'), 'ja')
                self.assertEqual(mock_http.call_count, 1)
                # Second call should come from cache
                self.assertEqual(resolver.resolve(media_type='tv', tmdb_id='1399'), 'ja')
                self.assertEqual(mock_http.call_count, 1)

            # New instance reloads cache from disk
            resolver2 = OriginalLanguageResolver(cache_path=cache_path, custom_api_key='')
            self.assertEqual(resolver2.resolve(media_type='tv', tmdb_id='1399'), 'ja')

    def test_auto_detect_api_key_from_sqlite_and_xml(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fen_db_dir = os.path.join(tmpdir, 'plugin.video.fenlight', 'databases')
            os.makedirs(fen_db_dir)
            db_path = os.path.join(fen_db_dir, 'settings.db')
            con = sqlite3.connect(db_path)
            con.execute('CREATE TABLE settings (setting_id TEXT, setting_value TEXT)')
            con.execute("INSERT INTO settings VALUES ('tmdb_api', 'test_fen_key')")
            con.commit()
            con.close()

            resolver = OriginalLanguageResolver(
                cache_path=os.path.join(tmpdir, 'cache.json'),
                addon_data_dir=tmpdir,
                auto_detect_api_key=True,
            )
            self.assertEqual(resolver._get_api_key(), 'test_fen_key')

            # Respects auto_detect_api_key=False
            resolver.auto_detect_api_key = False
            self.assertEqual(resolver._get_api_key(), '')

    def test_auto_detect_api_key_from_tmdb_helper_xml(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            helper_dir = os.path.join(tmpdir, 'plugin.video.themoviedb.helper')
            os.makedirs(helper_dir)
            with open(os.path.join(helper_dir, 'settings.xml'), 'w', encoding='utf-8') as f:
                f.write('<settings version="2"><setting id="tmdb_api_key">helper_key_123</setting></settings>')

            resolver = OriginalLanguageResolver(
                cache_path=os.path.join(tmpdir, 'cache.json'),
                addon_data_dir=tmpdir,
                auto_detect_api_key=True,
            )
            self.assertEqual(resolver._get_api_key(), 'helper_key_123')

    def test_known_media_type_does_not_cross_query_opposite_namespace(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            resolver = OriginalLanguageResolver(cache_path=os.path.join(tmpdir, 'cache.json'), custom_api_key='fake')
            called_paths = []

            def fake_http(path, params):
                called_paths.append(path)
                return None

            with patch.object(resolver, '_http_get_json', side_effect=fake_http):
                self.assertEqual(resolver.resolve(media_type='tv', tmdb_id='12345'), '')
            self.assertEqual(called_paths, ['/tv/12345'])

    def test_lru_eviction_and_legacy_cache_compatibility(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, 'cache.json')
            # Write legacy plain-string cache
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump({'movie:1': 'en', 'movie:2': 'fr'}, f)

            resolver = OriginalLanguageResolver(
                cache_path=cache_path,
                custom_api_key='fake',
                max_cache_entries=2,
            )
            # Touch movie:1 so movie:2 becomes LRU
            self.assertEqual(resolver.resolve(media_type='movie', tmdb_id='1'), 'en')
            with patch.object(resolver, '_http_get_json', return_value={'original_language': 'ko'}):
                self.assertEqual(resolver.resolve(media_type='movie', tmdb_id='3'), 'ko')

            self.assertIn('movie:1', resolver._cache)
            self.assertIn('movie:3', resolver._cache)
            self.assertNotIn('movie:2', resolver._cache)

    def test_negative_cache_skips_repeat_http_and_abort_fn_halts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            resolver = OriginalLanguageResolver(
                cache_path=os.path.join(tmpdir, 'cache.json'),
                custom_api_key='fake',
                negative_ttl_seconds=600,
            )
            with patch.object(resolver, '_http_get_json', return_value=None) as mock_http:
                self.assertEqual(resolver.resolve(media_type='movie', tmdb_id='999', title='Dark'), '')
                self.assertEqual(mock_http.call_count, 2)
                # Identical lookup hits negative cache
                self.assertEqual(resolver.resolve(media_type='movie', tmdb_id='999', title='Dark'), '')
                self.assertEqual(mock_http.call_count, 2)

            # Same title with a different valid tmdb_id must NOT false-hit negative cache
            with patch.object(resolver, '_http_get_json', return_value={'original_language': 'de'}) as mock_http:
                self.assertEqual(resolver.resolve(media_type='movie', tmdb_id='1000', title='Dark'), 'de')
                self.assertEqual(mock_http.call_count, 1)

            # abort_fn=True skips HTTP completely
            with patch.object(resolver, '_http_get_json', return_value={'original_language': 'ja'}) as mock_http:
                self.assertEqual(resolver.resolve(media_type='movie', tmdb_id='555', abort_fn=lambda: True), '')
                self.assertEqual(mock_http.call_count, 0)

    def test_http_error_closes_response_and_redacts_api_key(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            logs = []
            resolver = OriginalLanguageResolver(
                cache_path=os.path.join(tmpdir, 'cache.json'),
                custom_api_key='SECRET_KEY_123',
                log_fn=logs.append,
            )
            err = urllib.error.HTTPError('https://api.themoviedb.org/3/movie/1', 404, 'Not Found', {}, None)
            orig_close = err.close
            err.close = MagicMock(side_effect=orig_close)
            with patch('urllib.request.urlopen', side_effect=err):
                self.assertIsNone(resolver._http_get_json('/movie/1', {'api_key': 'SECRET_KEY_123'}))
            err.close.assert_called_once()

            with patch('urllib.request.urlopen', side_effect=RuntimeError('boom api_key=SECRET_KEY_123')):
                self.assertIsNone(resolver._http_get_json('/movie/1', {'api_key': 'SECRET_KEY_123'}))
            self.assertTrue(all('SECRET_KEY_123' not in m for m in logs))

    def test_unknown_kind_cache_hit_and_episode_find_and_invalid_ids(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            resolver = OriginalLanguageResolver(
                cache_path=os.path.join(tmpdir, 'cache.json'),
                custom_api_key='fake',
            )
            # Invalid path-injection IDs are rejected without HTTP
            with patch.object(resolver, '_http_get_json') as mock_http:
                self.assertEqual(resolver.resolve(tmdb_id='../evil', imdb_id='not_tt', tvdb_id='abc'), '')
                mock_http.assert_not_called()

            # Unknown media_type caches under matched endpoint and hits on next call
            with patch.object(resolver, '_http_get_json', side_effect=[None, {'original_language': 'ja'}]) as mock_http:
                self.assertEqual(resolver.resolve(media_type='', tmdb_id='777'), 'ja')
                self.assertEqual(mock_http.call_count, 2)
                self.assertEqual(resolver.resolve(media_type='', tmdb_id='777'), 'ja')
                self.assertEqual(mock_http.call_count, 2)

            # tv_episode_results resolves parent show_id
            with patch.object(
                resolver,
                '_http_get_json',
                side_effect=[
                    {'tv_episode_results': [{'show_id': 888}]},
                    {'original_language': 'de'},
                ],
            ):
                self.assertEqual(resolver.resolve(imdb_id='tt1234567'), 'de')

    def test_concurrent_resolve_and_save(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, 'cache.json')
            resolver = OriginalLanguageResolver(cache_path=cache_path, custom_api_key='fake')
            errors = []

            def worker(idx):
                try:
                    res = resolver.resolve(media_type='movie', tmdb_id=str(1000 + idx))
                    if res != 'en':
                        errors.append('unexpected %r' % (res,))
                except Exception as exc:
                    errors.append(str(exc))

            with patch.object(resolver, '_http_get_json', return_value={'original_language': 'en'}):
                threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(timeout=5.0)
            self.assertEqual(errors, [])
            self.assertTrue(os.path.isfile(cache_path))


if __name__ == '__main__':
    unittest.main()
