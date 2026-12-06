# -*- coding: utf-8 -*-
import json
import os

VALID_AUDIO_MODES = ('original', 'preferred', 'disabled')
VALID_SUB_ACTIONS = ('select', 'forced_only', 'off')
VALID_SDH_MODES = ('prefer', 'avoid', 'any')
VALID_NO_MATCH = ('keep', 'disable')
MAX_RULES_JSON_BYTES = 256 * 1024


def _as_bool(val, default=False):
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ('true', '1', 'yes', 'on'):
            return True
        if low in ('false', '0', 'no', 'off'):
            return False
    return default


def _as_int(val, default=0, min_val=None, max_val=None):
    if isinstance(val, bool):
        num = default
    else:
        try:
            num = int(val)
        except (TypeError, ValueError, OverflowError):
            num = default
    if min_val is not None and num < min_val:
        num = min_val
    if max_val is not None and num > max_val:
        num = max_val
    return num


def _as_choice(val, valid, default):
    if not isinstance(val, str):
        return default
    s = val.strip().lower()
    return s if s in valid else default


def _extract_str_list(raw_val, log_fn=None, field_name=''):
    if isinstance(raw_val, str):
        return [x.strip() for x in raw_val.replace(';', ',').split(',') if x.strip()]
    if isinstance(raw_val, list):
        out = []
        for item in raw_val:
            if isinstance(item, str):
                s = item.strip()
                if s:
                    out.append(s)
            elif log_fn:
                log_fn('ignoring non-string entry %r in %s' % (item, field_name or 'list'))
        return out
    return []


def _normalize_rule(raw, default_on_no_match='keep', log_fn=None):
    if not isinstance(raw, dict):
        if log_fn:
            log_fn('ignoring non-object subtitle rule: %r' % (raw,))
        return None
    when_audio = _extract_str_list(raw.get('when_audio'), log_fn=log_fn, field_name='when_audio')
    if not when_audio:
        if log_fn:
            log_fn('ignoring subtitle rule without valid when_audio: %r' % (raw,))
        return None

    languages = _extract_str_list(raw.get('languages', ''), log_fn=log_fn, field_name='languages')

    return {
        'when_audio': when_audio,
        'action': _as_choice(raw.get('action'), VALID_SUB_ACTIONS, 'select'),
        'languages': languages,
        'sdh': _as_choice(raw.get('sdh'), VALID_SDH_MODES, 'avoid'),
        'allow_forced_fallback': _as_bool(raw.get('allow_forced_fallback'), True),
        'on_no_match': _as_choice(raw.get('on_no_match'), VALID_NO_MATCH, default_on_no_match),
    }


def _rules_from_settings(settings):
    rules = []
    default_on_no_match = _as_choice(settings.get('sub_on_no_match'), VALID_NO_MATCH, 'keep')
    allow_forced = _as_bool(settings.get('sub_allow_forced_fallback'), True)

    for idx in (1, 2, 3):
        when_str = str(settings.get('sub_rule%d_when_audio' % idx, '') or '').strip()
        if not when_str:
            continue
        rule = _normalize_rule(
            {
                'when_audio': when_str,
                'action': settings.get('sub_rule%d_action' % idx, 'select'),
                'languages': settings.get('sub_rule%d_languages' % idx, ''),
                'sdh': settings.get('sub_rule%d_sdh' % idx, 'avoid'),
                'allow_forced_fallback': allow_forced,
                'on_no_match': default_on_no_match,
            },
            default_on_no_match=default_on_no_match,
        )
        if rule:
            rules.append(rule)

    default_rule = _normalize_rule(
        {
            'when_audio': ['*'],
            'action': settings.get('sub_default_action', 'select'),
            'languages': settings.get('sub_default_languages', 'en'),
            'sdh': settings.get('sub_default_sdh', 'avoid'),
            'allow_forced_fallback': allow_forced,
            'on_no_match': default_on_no_match,
        },
        default_on_no_match=default_on_no_match,
    )
    if default_rule:
        rules.append(default_rule)

    return rules


def build_config(settings, rules_json_path=None, log_fn=None):
    """
    Build normalized runtime configuration from Kodi settings dict and optional rules.json.
    """
    log = log_fn or (lambda msg: None)
    s = settings or {}

    auto_audio = _as_bool(s.get('auto_audio'), True)
    audio_mode = _as_choice(s.get('audio_mode'), VALID_AUDIO_MODES, 'original')
    if not auto_audio:
        audio_mode = 'disabled'

    config = {
        'enabled': _as_bool(s.get('enabled'), True),
        'auto_audio': auto_audio,
        'auto_subs': _as_bool(s.get('auto_subs'), True),
        'show_toast': _as_bool(s.get('show_toast'), False),
        'debug_log': _as_bool(s.get('debug_log'), False),
        'tmdb_api_key': str(s.get('tmdb_api_key', '') or '').strip(),
        'auto_detect_tmdb_key': _as_bool(s.get('auto_detect_tmdb_key'), True),
        'initial_delay_ms': _as_int(s.get('initial_delay_ms'), default=800, min_val=0, max_val=10000),
        'verify_delay_ms': _as_int(s.get('verify_delay_ms'), default=2500, min_val=0, max_val=15000),
        'use_custom_rules_json': _as_bool(s.get('use_custom_rules_json'), True),
        'audio': {
            'mode': audio_mode,
            'preferred_languages': str(s.get('audio_preferred_languages', '') or '').strip(),
            'fallback_languages': str(s.get('audio_fallback_languages', 'en') or '').strip(),
            'avoid_commentary': _as_bool(s.get('audio_avoid_commentary'), True),
            'avoid_audio_description': _as_bool(s.get('audio_avoid_ad'), True),
            'prefer_high_quality': _as_bool(s.get('audio_prefer_hq'), True),
        },
        'subtitle_rules': _rules_from_settings(s),
        'rules_source': 'settings',
    }

    if config['use_custom_rules_json'] and rules_json_path and os.path.isfile(rules_json_path):
        try:
            file_size = os.path.getsize(rules_json_path)
            if file_size > MAX_RULES_JSON_BYTES:
                raise ValueError('rules.json exceeds max size (%d bytes)' % MAX_RULES_JSON_BYTES)
            with open(rules_json_path, 'r', encoding='utf-8') as f:
                custom = json.load(f)
            if not isinstance(custom, dict):
                raise ValueError('rules.json root must be a JSON object')

            applied_any = False

            if 'audio' in custom:
                ca = custom['audio']
                if isinstance(ca, dict):
                    applied_any = True
                    if 'mode' in ca and config['auto_audio']:
                        config['audio']['mode'] = _as_choice(ca['mode'], VALID_AUDIO_MODES, config['audio']['mode'])
                    for key in ('preferred_languages', 'fallback_languages'):
                        if key in ca:
                            val = ca[key]
                            if isinstance(val, list):
                                items = _extract_str_list(val, log_fn=log, field_name='audio.%s' % key)
                                config['audio'][key] = ','.join(items)
                            elif isinstance(val, str):
                                config['audio'][key] = val.strip()
                            else:
                                log('ignoring invalid audio.%s value: %r' % (key, val))
                    for key in ('avoid_commentary', 'avoid_audio_description', 'prefer_high_quality'):
                        if key in ca:
                            config['audio'][key] = _as_bool(ca[key], config['audio'][key])
                else:
                    log('ignoring invalid audio section in rules.json (expected object)')

            if 'subtitle_rules' in custom:
                raw_rules = custom['subtitle_rules']
                if isinstance(raw_rules, list):
                    applied_any = True
                    parsed_rules = []
                    default_nm = _as_choice(s.get('sub_on_no_match'), VALID_NO_MATCH, 'keep')
                    for item in raw_rules:
                        nr = _normalize_rule(item, default_on_no_match=default_nm, log_fn=log)
                        if nr:
                            parsed_rules.append(nr)
                    config['subtitle_rules'] = parsed_rules
                else:
                    log('ignoring invalid subtitle_rules section in rules.json (expected list)')

            if applied_any:
                config['rules_source'] = 'rules.json'
                log('loaded custom rules from %s' % rules_json_path)
            else:
                log('rules.json had no valid audio/subtitle_rules sections, using Kodi settings')
        except Exception as exc:
            log('failed to load rules.json (%s), using Kodi settings' % exc)

    return config


def read_kodi_settings(addon, log_fn=None):
    """Read all supported settings from an xbmcaddon.Addon instance into a plain dict."""
    bool_keys = (
        'enabled',
        'auto_audio',
        'auto_subs',
        'show_toast',
        'debug_log',
        'auto_detect_tmdb_key',
        'use_custom_rules_json',
        'audio_avoid_commentary',
        'audio_avoid_ad',
        'audio_prefer_hq',
        'sub_allow_forced_fallback',
    )
    int_keys = (
        'initial_delay_ms',
        'verify_delay_ms',
    )
    str_keys = (
        'tmdb_api_key',
        'audio_mode',
        'audio_preferred_languages',
        'audio_fallback_languages',
        'sub_rule1_when_audio',
        'sub_rule1_action',
        'sub_rule1_languages',
        'sub_rule1_sdh',
        'sub_rule2_when_audio',
        'sub_rule2_action',
        'sub_rule2_languages',
        'sub_rule2_sdh',
        'sub_rule3_when_audio',
        'sub_rule3_action',
        'sub_rule3_languages',
        'sub_rule3_sdh',
        'sub_default_action',
        'sub_default_languages',
        'sub_default_sdh',
        'sub_on_no_match',
    )

    out = {}
    for k in bool_keys:
        try:
            out[k] = addon.getSettingBool(k)
        except Exception as exc:
            if log_fn:
                log_fn('failed reading bool setting %s: %s' % (k, exc))
    for k in int_keys:
        try:
            out[k] = addon.getSettingInt(k)
        except Exception as exc:
            if log_fn:
                log_fn('failed reading int setting %s: %s' % (k, exc))
    for k in str_keys:
        try:
            out[k] = addon.getSettingString(k)
        except Exception as exc:
            if log_fn:
                log_fn('failed reading string setting %s: %s' % (k, exc))
    return out
