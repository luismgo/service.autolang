# -*- coding: utf-8 -*-
import unittest

from lib.selector import (
    classify_spanish_variant,
    classify_stream_region,
    normalize_lang,
    parse_lang_list,
    parse_lang_tag,
    select_audio_stream,
    select_subtitle_stream,
)


class TestLanguageParsing(unittest.TestCase):
    def test_normalize_lang_codes_and_names(self):
        self.assertEqual(normalize_lang('eng'), 'en')
        self.assertEqual(normalize_lang('es-419'), 'es')
        self.assertEqual(normalize_lang('jpn'), 'ja')
        self.assertEqual(normalize_lang('und', 'Spanish (Latin America)'), 'es')
        self.assertEqual(normalize_lang('', 'Japanese 5.1'), 'ja')
        self.assertEqual(normalize_lang('und', 'Track 1'), '')

    def test_parse_lang_tag_and_list(self):
        self.assertEqual(parse_lang_tag('es-419'), ('es', '419'))
        self.assertEqual(parse_lang_tag('es-MX'), ('es', '419'))
        self.assertEqual(parse_lang_tag('es-ES'), ('es', 'es'))
        self.assertEqual(parse_lang_tag('pt-br'), ('pt', 'br'))
        self.assertEqual(parse_lang_tag('fr-CA'), ('fr', 'ca'))
        self.assertEqual(parse_lang_tag('zh-CN'), ('zh', 'hans'))
        self.assertEqual(parse_lang_tag('zh-TW'), ('zh', 'hant'))
        self.assertEqual(parse_lang_tag('*'), ('*', ''))
        self.assertEqual(
            parse_lang_list('es-419, es, es-es, en'),
            [('es', '419'), ('es', ''), ('es', 'es'), ('en', '')],
        )

    def test_regional_variant_classification(self):
        self.assertEqual(classify_spanish_variant({'language': 'es-419', 'name': ''}), 'latam')
        self.assertEqual(classify_spanish_variant({'language': 'spa', 'name': 'Spanish (Latin America)'}), 'latam')
        self.assertEqual(classify_spanish_variant({'language': 'spa', 'name': 'CR_Spanish(Latin_America)'}), 'latam')
        self.assertEqual(classify_spanish_variant({'language': 'spa', 'name': 'Castellano'}), 'spain')
        self.assertEqual(classify_spanish_variant({'language': 'spa', 'name': 'Spanish'}), 'generic')
        self.assertEqual(classify_stream_region({'language': 'por', 'name': 'Brazilian Portuguese'}, 'pt'), 'br')
        self.assertEqual(classify_stream_region({'language': 'fre', 'name': 'VFQ 5.1'}, 'fr'), 'ca')
        self.assertEqual(classify_stream_region({'language': 'chi', 'name': 'Traditional Chinese'}, 'zh'), 'hant')
        self.assertEqual(classify_stream_region({'language': 'de-AT', 'name': ''}, 'de'), 'at')
        self.assertEqual(classify_stream_region({'language': 'nl-BE', 'name': ''}, 'nl'), 'be')

    def test_full_iso_639_1_and_iso_639_3_passthrough(self):
        from lib.languages import ISO_639_1_DATA
        self.assertEqual(len(ISO_639_1_DATA), 184)
        # ISO 639-2/T & 2/B codes across world languages
        self.assertEqual(normalize_lang('kat'), 'ka')
        self.assertEqual(normalize_lang('geo'), 'ka')
        self.assertEqual(normalize_lang('lit'), 'lt')
        self.assertEqual(normalize_lang('slv'), 'sl')
        self.assertEqual(normalize_lang('eus'), 'eu')
        self.assertEqual(normalize_lang('baq'), 'eu')
        self.assertEqual(normalize_lang('cym'), 'cy')
        self.assertEqual(normalize_lang('wel'), 'cy')
        self.assertEqual(normalize_lang('hye'), 'hy')
        self.assertEqual(normalize_lang('arm'), 'hy')
        self.assertEqual(normalize_lang('mya'), 'my')
        self.assertEqual(normalize_lang('bur'), 'my')
        self.assertEqual(normalize_lang('swa'), 'sw')
        self.assertEqual(normalize_lang('urd'), 'ur')
        self.assertEqual(normalize_lang('afr'), 'af')
        # Free-text track name inference when tag is 'und'
        self.assertEqual(normalize_lang('und', 'Georgian Full'), 'ka')
        self.assertEqual(normalize_lang('und', 'Lithuanian'), 'lt')
        self.assertEqual(normalize_lang('und', 'Ukrainian'), 'uk')
        self.assertEqual(normalize_lang('und', 'Swahili'), 'sw')
        self.assertEqual(normalize_lang('und', 'Basque (Euskera)'), 'eu')
        # ISO 639-3 passthrough (languages without ISO 639-1 code)
        self.assertEqual(normalize_lang('ast'), 'ast')
        self.assertEqual(normalize_lang('gsw'), 'gsw')
        self.assertEqual(parse_lang_tag('ast-ES'), ('ast', 'es'))
        self.assertEqual(normalize_lang('zxx'), '')
        # Invalid 2-letter, private-use, and non-language words must NOT short-circuit name fallback
        self.assertEqual(normalize_lang('xx', 'Spanish (Latin America)'), 'es')
        self.assertEqual(normalize_lang('un', 'English 5.1'), 'en')
        self.assertEqual(normalize_lang('not specified', 'English'), 'en')
        self.assertEqual(normalize_lang('qaa', 'Japanese'), 'ja')
        self.assertEqual(parse_lang_tag('off'), ('', ''))
        # Free-text false positives avoided
        self.assertEqual(normalize_lang('und', 'Traditional Japanese'), 'ja')
        self.assertEqual(normalize_lang('und', 'Parking Fines'), '')
        # BCP-47 generic region fallback works for en/fr/es AND script subtags
        self.assertEqual(classify_stream_region({'language': 'en-AU', 'name': ''}, 'en'), 'au')
        self.assertEqual(classify_stream_region({'language': 'fr-BE', 'name': ''}, 'fr'), 'be')
        self.assertEqual(classify_stream_region({'language': 'sr-Latn-RS', 'name': ''}, 'sr'), 'rs')
        self.assertEqual(classify_stream_region({'language': 'es-Latn-419', 'name': ''}, 'es'), '419')
        self.assertEqual(parse_lang_tag('sr-Latn-RS'), ('sr', 'rs'))

    def test_generic_bcp47_and_iso639_3_subtitle_selection(self):
        rules = [
            {'when_audio': ['*'], 'action': 'select', 'languages': ['de-at', 'de', 'ast']},
        ]
        subs = [
            {'index': 0, 'language': 'de', 'name': 'German'},
            {'index': 1, 'language': 'de-AT', 'name': 'Austrian German'},
            {'index': 2, 'language': 'ast', 'name': 'Asturian'},
        ]
        action, sub, reason = select_subtitle_stream(subs, 'en', rules)
        self.assertEqual(action, 'enable')
        self.assertEqual(sub['index'], 1)
        self.assertEqual(reason, 'de-at_full')

        action, sub, reason = select_subtitle_stream([subs[2]], 'en', rules)
        self.assertEqual(action, 'enable')
        self.assertEqual(sub['index'], 2)
        self.assertEqual(reason, 'ast_full')


class TestAudioSelection(unittest.TestCase):
    def test_selects_original_language_highest_quality_avoiding_commentary(self):
        streams = [
            {'index': 0, 'language': 'spa', 'name': 'Spanish Latino', 'codec': 'eac3', 'channels': 6, 'isdefault': True},
            {'index': 1, 'language': 'eng', 'name': 'Director Commentary', 'codec': 'truehd', 'channels': 8},
            {'index': 2, 'language': 'eng', 'name': 'English AAC', 'codec': 'aac', 'channels': 2},
            {'index': 3, 'language': 'eng', 'name': 'English TrueHD Atmos', 'codec': 'truehd', 'channels': 8},
        ]
        stream, lang, reason = select_audio_stream(streams, original_lang='en')
        self.assertEqual(stream['index'], 3)
        self.assertEqual(lang, 'en')
        self.assertIn('matched_original_lang', reason)

    def test_preferred_mode_respects_regional_variant(self):
        streams = [
            {'index': 0, 'language': 'eng', 'name': 'English', 'codec': 'eac3', 'channels': 6},
            {'index': 1, 'language': 'spa', 'name': 'Castellano', 'codec': 'eac3', 'channels': 6},
            {'index': 2, 'language': 'spa', 'name': 'Latino', 'codec': 'ac3', 'channels': 6},
        ]
        cfg = {'mode': 'preferred', 'preferred_languages': 'es-419,es,en'}
        stream, lang, reason = select_audio_stream(streams, original_lang='en', audio_config=cfg)
        self.assertEqual(stream['index'], 2)
        self.assertEqual(lang, 'es')
        self.assertEqual(reason, 'matched_preferred_audio:es-419')

    def test_fallback_languages_when_original_missing(self):
        streams = [
            {'index': 0, 'language': 'fre', 'name': 'French', 'codec': 'aac', 'channels': 2, 'isdefault': True},
            {'index': 1, 'language': 'eng', 'name': 'English', 'codec': 'eac3', 'channels': 6},
        ]
        cfg = {'mode': 'original', 'fallback_languages': 'en'}
        stream, lang, reason = select_audio_stream(streams, original_lang='ja', audio_config=cfg)
        self.assertEqual(stream['index'], 1)
        self.assertEqual(lang, 'en')
        self.assertEqual(reason, 'matched_fallback_audio:en')

    def test_disabled_mode(self):
        streams = [{'index': 0, 'language': 'eng', 'name': 'English'}]
        stream, lang, reason = select_audio_stream(streams, original_lang='ja', audio_config={'mode': 'disabled'})
        self.assertIsNone(stream)
        self.assertEqual(reason, 'audio_disabled')

    def test_dd_plus_beats_ac3_and_commentary_only_original_falls_back(self):
        streams = [
            {'index': 0, 'language': 'eng', 'name': 'English AC3 5.1', 'codec': 'ac3', 'channels': 6},
            {'index': 1, 'language': 'eng', 'name': 'English DD+ 5.1', 'codec': '', 'channels': 6},
        ]
        stream, _, _ = select_audio_stream(streams, original_lang='en')
        self.assertEqual(stream['index'], 1)

        # If original language track is only commentary, fall back to clean fallback language
        mixed = [
            {'index': 0, 'language': 'jpn', 'name': 'Director Commentary', 'codec': 'aac', 'channels': 2},
            {'index': 1, 'language': 'eng', 'name': 'English 5.1', 'codec': 'eac3', 'channels': 6},
        ]
        stream, lang, reason = select_audio_stream(mixed, original_lang='ja', audio_config={'fallback_languages': 'en'})
        self.assertEqual(stream['index'], 1)
        self.assertEqual(lang, 'en')
        self.assertEqual(reason, 'matched_fallback_audio:en')


class TestSubtitleSelection(unittest.TestCase):
    def setUp(self):
        self.bilingual_rules = [
            {
                'when_audio': ['en'],
                'action': 'select',
                'languages': ['en'],
                'sdh': 'prefer',
                'allow_forced_fallback': True,
                'on_no_match': 'keep',
            },
            {
                'when_audio': ['*'],
                'action': 'select',
                'languages': ['es-419', 'es', 'es-es', 'en'],
                'sdh': 'avoid',
                'allow_forced_fallback': True,
                'on_no_match': 'keep',
            },
        ]

    def test_english_audio_prefers_english_sdh(self):
        subs = [
            {'index': 0, 'language': 'spa', 'name': 'Spanish (Latin America)'},
            {'index': 1, 'language': 'eng', 'name': 'English'},
            {'index': 2, 'language': 'eng', 'name': 'English SDH', 'isimpaired': True},
        ]
        action, sub, reason = select_subtitle_stream(subs, 'en', self.bilingual_rules)
        self.assertEqual(action, 'enable')
        self.assertEqual(sub['index'], 2)
        self.assertEqual(reason, 'en_sdh')

    def test_non_english_audio_prefers_latam_over_generic_over_spain_over_en(self):
        subs = [
            {'index': 0, 'language': 'eng', 'name': 'English'},
            {'index': 1, 'language': 'spa', 'name': 'Castellano'},
            {'index': 2, 'language': 'spa', 'name': 'Spanish'},
            {'index': 3, 'language': 'spa', 'name': 'Spanish (Latin America)'},
        ]
        action, sub, reason = select_subtitle_stream(subs, 'ja', self.bilingual_rules)
        self.assertEqual(action, 'enable')
        self.assertEqual(sub['index'], 3)
        self.assertEqual(reason, 'es-419_full')

        # Without LatAm, generic beats Spain
        action, sub, reason = select_subtitle_stream(subs[:3], 'ja', self.bilingual_rules)
        self.assertEqual(sub['index'], 2)
        self.assertEqual(reason, 'es_full')

        # Without generic, Spain beats English
        action, sub, reason = select_subtitle_stream(subs[:2], 'ja', self.bilingual_rules)
        self.assertEqual(sub['index'], 1)
        self.assertEqual(reason, 'es-es_full')

    def test_rule_off_disables_subtitles(self):
        rules = [
            {'when_audio': ['en'], 'action': 'off'},
            {'when_audio': ['*'], 'action': 'select', 'languages': ['en']},
        ]
        subs = [{'index': 0, 'language': 'eng', 'name': 'English'}]
        action, sub, reason = select_subtitle_stream(subs, 'en', rules)
        self.assertEqual(action, 'disable')
        self.assertIsNone(sub)
        self.assertEqual(reason, 'rule_off')

    def test_forced_only_rule(self):
        rules = [
            {'when_audio': ['en'], 'action': 'forced_only', 'languages': ['en']},
        ]
        subs_with_forced = [
            {'index': 0, 'language': 'eng', 'name': 'English'},
            {'index': 1, 'language': 'eng', 'name': 'English Forced', 'isforced': True},
        ]
        action, sub, reason = select_subtitle_stream(subs_with_forced, 'en', rules)
        self.assertEqual(action, 'enable')
        self.assertEqual(sub['index'], 1)
        self.assertEqual(reason, 'en_forced')

        # Without forced track, forced_only disables subtitles
        action, sub, reason = select_subtitle_stream(subs_with_forced[:1], 'en', rules)
        self.assertEqual(action, 'disable')
        self.assertIsNone(sub)

    def test_avoid_sdh_prefers_standard_over_sdh(self):
        subs = [
            {'index': 0, 'language': 'spa', 'name': 'Spanish Latino SDH', 'isimpaired': True},
            {'index': 1, 'language': 'spa', 'name': 'Spanish Latino'},
        ]
        action, sub, reason = select_subtitle_stream(subs, 'ko', self.bilingual_rules)
        self.assertEqual(action, 'enable')
        self.assertEqual(sub['index'], 1)

    def test_portuguese_brazil_priority(self):
        rules = [
            {'when_audio': ['*'], 'action': 'select', 'languages': ['pt-br', 'pt', 'en'], 'sdh': 'avoid'},
        ]
        subs = [
            {'index': 0, 'language': 'por', 'name': 'Portuguese (Portugal)'},
            {'index': 1, 'language': 'por', 'name': 'Portuguese (Brazil)'},
        ]
        action, sub, reason = select_subtitle_stream(subs, 'ja', rules)
        self.assertEqual(action, 'enable')
        self.assertEqual(sub['index'], 1)
        self.assertEqual(reason, 'pt-br_full')

    def test_commentary_subtitles_never_enabled_and_hindi_not_sdh(self):
        rules = [
            {'when_audio': ['*'], 'action': 'select', 'languages': ['en'], 'allow_forced_fallback': True},
        ]
        subs = [{'index': 0, 'language': 'eng', 'name': 'Director Commentary'}]
        action, sub, _ = select_subtitle_stream(subs, 'ja', rules)
        self.assertEqual(action, 'keep')
        self.assertIsNone(sub)

        # Hindi track named 'hi - Hindi' should NOT be classified as SDH
        hindi_rules = [
            {'when_audio': ['*'], 'action': 'select', 'languages': ['hi'], 'sdh': 'prefer'},
        ]
        hindi_subs = [
            {'index': 0, 'language': 'hin', 'name': 'hi - Hindi'},
            {'index': 1, 'language': 'hin', 'name': 'Hindi SDH'},
        ]
        action, sub, reason = select_subtitle_stream(hindi_subs, 'en', hindi_rules)
        self.assertEqual(sub['index'], 1)
        self.assertEqual(reason, 'hi_sdh')

        # forced_only with empty subtitles consistently returns disable
        action, sub, _ = select_subtitle_stream([], 'en', [{'when_audio': ['en'], 'action': 'forced_only', 'languages': ['en']}])
        self.assertEqual(action, 'disable')
        self.assertIsNone(sub)

    def test_wildcards_malformed_streams_codecs_and_false_positives(self):
        # Wildcards 'any' and 'all' must not be swallowed by UNKNOWN_LANG_CODES
        self.assertEqual(parse_lang_tag('any'), ('*', ''))
        self.assertEqual(parse_lang_tag('all'), ('*', ''))
        self.assertEqual(parse_lang_list(12345), [])

        # Ambiguous phrases and dubbing tokens should fall back to track name
        self.assertEqual(normalize_lang('no audio', 'English'), 'en')
        self.assertEqual(normalize_lang('vff', 'French VFF'), 'fr')

        # Malformed streams must not crash audio or subtitle selection
        streams = [
            None,
            {'index': None, 'language': 'eng', 'name': 'English DDP5.1', 'channels': '5.1'},
            {'index': 1, 'language': 'eng', 'name': 'English AAC2.0', 'channels': 2},
            {'index': 2, 'language': 'eng', 'name': 'Narration', 'codec': 'ac-3', 'channels': 2},
        ]
        chosen, lang, _ = select_audio_stream(streams, original_lang='en')
        self.assertEqual(lang, 'en')
        # DDP5.1 (score 40) beats AC-3 (30) and AAC2.0 (20)
        self.assertEqual(chosen['name'], 'English DDP5.1')

        # 'English (Foreign)' should NOT be treated as forced, and sdh='any' reports accurate label
        rules = [
            {'when_audio': ['es-419'], 'action': 'select', 'languages': ['en'], 'sdh': 'any'},
        ]
        subs = [
            None,
            {'index': None, 'language': 'eng', 'name': 'English (Foreign) SDH'},
        ]
        action, sub, reason = select_subtitle_stream(subs, 'es-419', rules)
        self.assertEqual(action, 'enable')
        self.assertEqual(sub['name'], 'English (Foreign) SDH')
        self.assertEqual(reason, 'en_sdh')


if __name__ == '__main__':
    unittest.main()
