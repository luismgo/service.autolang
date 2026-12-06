# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest

from lib.config import build_config


class TestConfig(unittest.TestCase):
    def test_build_config_from_settings(self):
        settings = {
            'enabled': True,
            'auto_audio': True,
            'auto_subs': True,
            'audio_mode': 'original',
            'audio_fallback_languages': 'en',
            'sub_rule1_when_audio': 'en',
            'sub_rule1_action': 'select',
            'sub_rule1_languages': 'en',
            'sub_rule1_sdh': 'prefer',
            'sub_rule2_when_audio': '',
            'sub_default_action': 'select',
            'sub_default_languages': 'es-419,es,es-es,en',
            'sub_default_sdh': 'avoid',
        }
        cfg = build_config(settings)
        self.assertEqual(cfg['rules_source'], 'settings')
        self.assertEqual(cfg['audio']['mode'], 'original')
        self.assertEqual(len(cfg['subtitle_rules']), 2)
        self.assertEqual(cfg['subtitle_rules'][0]['when_audio'], ['en'])
        self.assertEqual(cfg['subtitle_rules'][0]['sdh'], 'prefer')
        self.assertEqual(cfg['subtitle_rules'][1]['when_audio'], ['*'])
        self.assertEqual(cfg['subtitle_rules'][1]['languages'], ['es-419', 'es', 'es-es', 'en'])

    def test_rules_json_overrides_settings(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rules_path = os.path.join(tmpdir, 'rules.json')
            with open(rules_path, 'w', encoding='utf-8') as f:
                json.dump(
                    {
                        'audio': {'mode': 'preferred', 'preferred_languages': ['ja', 'en']},
                        'subtitle_rules': [
                            {'when_audio': ['en'], 'action': 'off'},
                            {'when_audio': ['*'], 'action': 'select', 'languages': ['en'], 'sdh': 'avoid'},
                        ],
                    },
                    f,
                )
            cfg = build_config({'use_custom_rules_json': True}, rules_json_path=rules_path)
            self.assertEqual(cfg['rules_source'], 'rules.json')
            self.assertEqual(cfg['audio']['mode'], 'preferred')
            self.assertEqual(cfg['audio']['preferred_languages'], 'ja,en')
            self.assertEqual(len(cfg['subtitle_rules']), 2)
            self.assertEqual(cfg['subtitle_rules'][0]['action'], 'off')

    def test_invalid_rules_json_falls_back_to_settings(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rules_path = os.path.join(tmpdir, 'rules.json')
            with open(rules_path, 'w', encoding='utf-8') as f:
                f.write('{invalid json')
            logs = []
            cfg = build_config({'use_custom_rules_json': True}, rules_json_path=rules_path, log_fn=logs.append)
            self.assertEqual(cfg['rules_source'], 'settings')
            self.assertTrue(any('failed to load rules.json' in m for m in logs))

    def test_auto_audio_false_and_empty_subtitle_rules_in_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rules_path = os.path.join(tmpdir, 'rules.json')
            with open(rules_path, 'w', encoding='utf-8') as f:
                json.dump({'audio': {'mode': 'original'}, 'subtitle_rules': []}, f)
            cfg = build_config({'auto_audio': False, 'use_custom_rules_json': True}, rules_json_path=rules_path)
            self.assertEqual(cfg['audio']['mode'], 'disabled')
            self.assertEqual(cfg['subtitle_rules'], [])


if __name__ == '__main__':
    unittest.main()
