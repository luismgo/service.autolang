# -*- coding: utf-8 -*-
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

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


if __name__ == '__main__':
    unittest.main()
