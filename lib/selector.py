# -*- coding: utf-8 -*-
import re
import unicodedata

from lib.languages import (
    LANG_MAP,
    UNKNOWN_LANG_CODES,
    is_valid_iso639_3_passthrough,
    match_name_lang,
)

# Ambiguous 2-letter ISO codes that are also common English/metadata words when a free-text phrase is passed
_AMBIGUOUS_PHRASE_PREFIXES = frozenset((
    'am', 'an', 'as', 'be', 'by', 'do', 'go', 'he', 'hi', 'if', 'in',
    'is', 'it', 'me', 'my', 'no', 'of', 'on', 'or', 'so', 'to', 'up', 'us',
))

RE_LANG_SPLIT = re.compile(r'[-_\s/]')
RE_TAG_SPLIT = re.compile(r'[-_\s/]+')
RE_LIST_SPLIT = re.compile(r'[,;\s]+')
RE_REGION_SPLIT = re.compile(r'[-_]')

# Region aliases normalized per base language
REGION_ALIASES = {
    'es': {
        '419': '419', 'la': '419', 'lat': '419', 'latam': '419', 'latino': '419',
        'mx': '419', 'ar': '419', 'co': '419', 'cl': '419', 'pe': '419', 've': '419',
        'ec': '419', 'gt': '419', 'uy': '419', 'py': '419', 'bo': '419', 'cr': '419',
        'pa': '419', 'do': '419', 'sv': '419', 'hn': '419', 'ni': '419', 'pr': '419',
        'us': '419', 'xl': '419',
        'es': 'es', 'eu': 'es', 'ib': 'es', 'spain': 'es', 'castilian': 'es', 'castellano': 'es',
    },
    'pt': {
        'br': 'br', 'brazil': 'br', 'brazilian': 'br', 'pb': 'br',
        'pt': 'pt', 'eu': 'pt', 'portugal': 'pt',
    },
    'fr': {
        'ca': 'ca', 'qc': 'ca', 'vfq': 'ca', 'canadian': 'ca',
        'fr': 'fr', 'eu': 'fr', 'vff': 'fr', 'france': 'fr',
    },
    'zh': {
        'hans': 'hans', 'cn': 'hans', 'sg': 'hans', 'chs': 'hans', 'sc': 'hans', 'simplified': 'hans',
        'hant': 'hant', 'tw': 'hant', 'hk': 'hant', 'mo': 'hant', 'cht': 'hant', 'tc': 'hant', 'traditional': 'hant',
    },
    'en': {
        'us': 'us', 'american': 'us',
        'gb': 'gb', 'uk': 'gb', 'british': 'gb',
    },
}

RE_COMMENTARY = re.compile(
    r'\b(commentary|comentarios?|director(?:s)?\s+comment|cast\s+comment|trivia|'
    r'isolated\s+score|score\s+only|music\s+only|behind\s+the\s+scenes)\b'
)
RE_AUDIO_DESC = re.compile(
    r'(\baudio\s*descript\w*|\baudiodescrip\w*|\bvisually\s*impaired\b|\bdescriptive(?:\s+audio|\s+narrat\w*)?\b|'
    r'\baudio\s*narrat\w*\b|[\(\[]ad[\)\]])'
)
RE_FORCED = re.compile(
    r'\b(forced|forzados?|foreign\s+(?:parts|only|dialogue|audio)|signs?\s*(?:&|and)?\s*songs?|'
    r'signs?\s*only|songs?\s*only|carteles|letreros|rotulos)\b'
)
RE_NON_SDH = re.compile(r'\b(non|no)[-\s]*(?:sdh|hi|cc)\b')
RE_SDH = re.compile(
    r'\b(sdh|cc|hearing\s*impaired|hard\s*of\s*hearing|deaf|closed\s*captions?|'
    r'sordos|discapacidad\s*auditiva)\b'
)
# Match HI separately so lowercase ISO 639-1 'hi' (Hindi) does not false-positive
RE_SDH_HI_STRICT = re.compile(r'(?:^|[\s\-_/\(\[])HI(?:$|[\s\-_/\)\]])')
RE_SDH_HI_BRACKETED = re.compile(r'[\(\[]hi[\)\]]')

# Regional variant detection patterns for stream tags and names
RE_ES_LATAM_TAG = re.compile(r'^(?:es|spa)[-_](?:419|la|lat|latam|mx|ar|co|cl|pe|ve|ec|gt|uy|py|bo|cr|pa|do|sv|hn|ni|pr|us|xl)\b')
RE_ES_SPAIN_TAG = re.compile(r'^(?:es|spa)[-_](?:es|eu|ib)\b')
RE_ES_LATAM_NAME = re.compile(
    r'(\blatin(?:o|a|oamerica|oamericano|oamericana|\s+american?)?\b|'
    r'\blatam\b|\b419\b|\bmexic(?:o|an|ano|ana)?\b|\bmx\b|'
    r'\bamerica(?:n|s|no)?\b|\bhispan(?:o|ic|oamerica)?\b|\bneutral\b|'
    r'\bsudam|\bcentroam|\bargentin|\bcolombi|\bchile|'
    r'[\(\[]la[\)\]]|[\(\[]lat[\)\]])'
)
RE_ES_LATAM_UPPER_LA = re.compile(r'(?:^|[\s\-_/])LA(?:$|[\s\-_/])')
RE_ES_SPAIN_NAME = re.compile(
    r'\b(castellano|castilian|spain|espana|european|europeo|iberic[oa]?|peninsular|es[-\s]es|spa[-\s]es)\b'
)

RE_PT_BR_TAG = re.compile(r'^(?:pt|por)[-_](?:br|pb)\b')
RE_PT_PT_TAG = re.compile(r'^(?:pt|por)[-_](?:pt|eu)\b')
RE_PT_BR_NAME = re.compile(r'\b(brazil(?:ian)?|brasil(?:eiro|eira)?|pt[-\s]br|pob)\b')
RE_PT_PT_NAME = re.compile(r'\b(portugal|european|europeu|iberic[oa]?|pt[-\s]pt)\b')

RE_FR_CA_TAG = re.compile(r'^(?:fr|fra|fre)[-_](?:ca|qc)\b')
RE_FR_FR_TAG = re.compile(r'^(?:fr|fra|fre)[-_](?:fr|eu)\b')
RE_FR_CA_NAME = re.compile(r'\b(vfq|quebec(?:ois)?|canad(?:ian|ien|a)|fr[-\s]ca)\b')
RE_FR_FR_NAME = re.compile(r'\b(vff|truefrench|france|metropolitan|european|fr[-\s]fr)\b')

RE_ZH_HANS_TAG = re.compile(r'^(?:zh|zho|chi|cmn)[-_](?:hans|cn|sg|chs)\b')
RE_ZH_HANT_TAG = re.compile(r'^(?:zh|zho|chi|yue)[-_](?:hant|tw|hk|mo|cht)\b')
RE_ZH_HANS_NAME = re.compile(r'\b(simplified|hans|chs|gb|mainland|zh[-\s]cn)\b')
RE_ZH_HANT_NAME = re.compile(r'\b(traditional|hant|cht|big5|taiwan|hong\s*kong|zh[-\s]tw|zh[-\s]hk)\b')

RE_EN_US_TAG = re.compile(r'^(?:en|eng)[-_]us\b')
RE_EN_GB_TAG = re.compile(r'^(?:en|eng)[-_](?:gb|uk)\b')
RE_EN_US_NAME = re.compile(r'\b(american|us\s+english|en[-\s]us)\b')
RE_EN_GB_NAME = re.compile(r'\b(british|uk\s+english|en[-\s](?:gb|uk))\b')

_CODEC_END = r'(?=$|[^a-z0-9]|[0-9]\.[0-9])'
CODEC_PATTERNS = (
    (re.compile(r'(?<![a-z0-9])(?:truehd|atmos)' + _CODEC_END), 60),
    (re.compile(r'(?<![a-z0-9])(?:dts[-\s]*hd\s*ma|dtshd[\s_-]*ma|dts:?x)' + _CODEC_END), 55),
    (re.compile(r'(?<![a-z0-9])(?:dts[-\s]*hd|dtshd[\s_-]*hra|flac)' + _CODEC_END), 50),
    (re.compile(r'(?<![a-z0-9])(?:lpcm|pcm)' + _CODEC_END), 48),
    (re.compile(r'(?<![a-z0-9])(?:eac3|e-ac-?3|ec-?3|dd\+|ddp)' + _CODEC_END), 40),
    (re.compile(r'(?<![a-z0-9])dts' + _CODEC_END), 38),
    (re.compile(r'(?<![a-z0-9])(?:ac-?3|dd)(?=$|[^a-z0-9+]|[0-9]\.[0-9])'), 30),
    (re.compile(r'(?<![a-z0-9])opus' + _CODEC_END), 25),
    (re.compile(r'(?<![a-z0-9])aac' + _CODEC_END), 20),
    (re.compile(r'(?<![a-z0-9])vorbis' + _CODEC_END), 15),
    (re.compile(r'(?<![a-z0-9])mp3' + _CODEC_END), 10),
)


def _safe_int(val, default=0):
    if isinstance(val, bool) or val is None:
        return default
    try:
        return int(val)
    except (TypeError, ValueError, OverflowError):
        return default


def _fold(text):
    if not text:
        return ''
    s = text if isinstance(text, str) else str(text)
    if s.isascii():
        return s.lower().strip()
    norm = unicodedata.normalize('NFKD', s)
    ascii_str = ''.join(ch for ch in norm if not unicodedata.combining(ch))
    return ascii_str.lower().strip()


def _fold_words(text):
    """Fold text and replace underscores with spaces so word-boundary regexes match scene/anime track names."""
    return _fold(text).replace('_', ' ')


def _extract_bcp47_region(parts, base):
    """Extract normalized region subtag from split BCP-47 parts, skipping 4-letter script subtags (except for zh)."""
    if len(parts) < 2:
        return ''
    if base != 'zh' and len(parts) >= 3 and len(parts[1]) == 4 and parts[1].isascii() and parts[1].isalpha():
        raw_region = parts[2]
    else:
        raw_region = parts[1]
    aliases = REGION_ALIASES.get(base, {})
    return aliases.get(raw_region, raw_region)


def normalize_lang(raw_lang, track_name=''):
    """Return canonical ISO 639-1 code (or ISO 639-3 passthrough) or '' if unknown."""
    raw = _fold(raw_lang)
    if raw and raw not in UNKNOWN_LANG_CODES:
        if raw in LANG_MAP:
            return LANG_MAP[raw]
        base = RE_LANG_SPLIT.split(raw, 1)[0]
        if base and base not in UNKNOWN_LANG_CODES:
            if base in LANG_MAP and not (' ' in raw and base in _AMBIGUOUS_PHRASE_PREFIXES):
                return LANG_MAP[base]
            # Only passthrough 3-letter ISO 639-3 codes when raw looks like a language tag (no spaces)
            if ' ' not in raw and is_valid_iso639_3_passthrough(base):
                return base

    name = _fold_words(track_name)
    if name:
        return match_name_lang(name)
    return ''


def parse_lang_tag(spec):
    """
    Parse a user-configured language tag such as 'es-419', 'es-MX', 'pt-br', 'de-at', 'sr-Latn-RS', 'ast', 'en', or '*'.
    Returns (base_lang, normalized_region). Region is '' if none specified.
    """
    raw = _fold(spec)
    if not raw:
        return '', ''
    if raw in ('*', 'any', 'all'):
        return '*', ''
    if raw in UNKNOWN_LANG_CODES:
        return '', ''

    parts = [p for p in RE_TAG_SPLIT.split(raw) if p]
    if not parts:
        return '', ''

    base = LANG_MAP.get(parts[0], '')
    if not base:
        if is_valid_iso639_3_passthrough(parts[0]):
            base = parts[0]
        else:
            return '', ''

    region = ''
    if len(parts) > 1:
        region = _extract_bcp47_region(parts, base)
    elif raw in ('latino', 'latam'):
        region = '419'
    elif raw in ('castellano', 'castilian'):
        region = 'es'

    return base, region


def parse_lang_list(spec):
    """Parse a comma/semicolon-separated string or iterable of language tags into [(base, region), ...]."""
    if not spec:
        return []
    if isinstance(spec, str):
        tokens = [t.strip() for t in RE_LIST_SPLIT.split(spec) if t.strip()]
    elif isinstance(spec, (list, tuple, set)):
        tokens = [t.strip() for t in spec if isinstance(t, str) and t.strip()]
    else:
        return []

    result = []
    seen = set()
    for token in tokens:
        parsed = parse_lang_tag(token)
        if parsed[0] and parsed not in seen:
            seen.add(parsed)
            result.append(parsed)
    return result


def classify_stream_region(stream, base_lang):
    """Return normalized regional variant (e.g. '419', 'es', 'br', 'pt', 'ca', 'fr', 'hans', 'hant') or ''."""
    raw_lang = _fold(stream.get('language', ''))
    raw_name = str(stream.get('name', '') or '')
    name = _fold_words(raw_name)

    if base_lang == 'es':
        if RE_ES_LATAM_TAG.search(raw_lang):
            return '419'
        if RE_ES_SPAIN_TAG.search(raw_lang):
            return 'es'
        has_latam = bool(RE_ES_LATAM_NAME.search(name)) or bool(RE_ES_LATAM_UPPER_LA.search(raw_name))
        has_spain = bool(RE_ES_SPAIN_NAME.search(name))
        if has_latam and not has_spain:
            return '419'
        if has_spain and not has_latam:
            return 'es'

    elif base_lang == 'pt':
        if RE_PT_BR_TAG.search(raw_lang):
            return 'br'
        if RE_PT_PT_TAG.search(raw_lang):
            return 'pt'
        has_br = bool(RE_PT_BR_NAME.search(name))
        has_pt = bool(RE_PT_PT_NAME.search(name))
        if has_br and not has_pt:
            return 'br'
        if has_pt and not has_br:
            return 'pt'

    elif base_lang == 'fr':
        if RE_FR_CA_TAG.search(raw_lang):
            return 'ca'
        if RE_FR_FR_TAG.search(raw_lang):
            return 'fr'
        has_ca = bool(RE_FR_CA_NAME.search(name))
        has_fr = bool(RE_FR_FR_NAME.search(name))
        if has_ca and not has_fr:
            return 'ca'
        if has_fr and not has_ca:
            return 'fr'

    elif base_lang == 'zh':
        if RE_ZH_HANS_TAG.search(raw_lang):
            return 'hans'
        if RE_ZH_HANT_TAG.search(raw_lang):
            return 'hant'
        has_hans = bool(RE_ZH_HANS_NAME.search(name))
        has_hant = bool(RE_ZH_HANT_NAME.search(name))
        if has_hans and not has_hant:
            return 'hans'
        if has_hant and not has_hans:
            return 'hant'

    elif base_lang == 'en':
        if RE_EN_US_TAG.search(raw_lang):
            return 'us'
        if RE_EN_GB_TAG.search(raw_lang):
            return 'gb'
        has_us = bool(RE_EN_US_NAME.search(name))
        has_gb = bool(RE_EN_GB_NAME.search(name))
        if has_us and not has_gb:
            return 'us'
        if has_gb and not has_us:
            return 'gb'

    # Generic BCP-47 region fallback (e.g. 'en-au', 'fr-be', 'de-at', 'sr-Latn-RS', 'es-Latn-419', 'ast-es')
    parts = [p for p in RE_REGION_SPLIT.split(raw_lang) if p]
    if len(parts) >= 2:
        tag_base = LANG_MAP.get(parts[0], parts[0] if is_valid_iso639_3_passthrough(parts[0]) else '')
        if tag_base == base_lang:
            return _extract_bcp47_region(parts, base_lang)
    return ''


def classify_spanish_variant(stream):
    """Backward-compatible helper returning 'latam', 'spain', or 'generic'."""
    region = classify_stream_region(stream, 'es')
    if region == '419':
        return 'latam'
    if region == 'es':
        return 'spain'
    return 'generic'


def is_commentary(stream):
    name = _fold_words(stream.get('name', ''))
    return bool(RE_COMMENTARY.search(name))


def is_audio_description(stream):
    name = _fold_words(stream.get('name', ''))
    return bool(stream.get('isimpaired')) or bool(RE_AUDIO_DESC.search(name))


def is_forced_sub(stream):
    if stream.get('isforced'):
        return True
    name = _fold_words(stream.get('name', ''))
    return bool(RE_FORCED.search(name))


def is_sdh_sub(stream, base_lang=''):
    if stream.get('isimpaired'):
        return True
    raw_name = str(stream.get('name', '') or '')
    name = _fold_words(raw_name)
    if RE_NON_SDH.search(name):
        return False
    if RE_SDH.search(name):
        return True
    # Avoid misclassifying Hindi ('hi') tracks as Hearing Impaired ('HI')
    if base_lang != 'hi':
        if RE_SDH_HI_STRICT.search(raw_name) or RE_SDH_HI_BRACKETED.search(name):
            return True
    return False


def _codec_score(stream):
    text = '%s %s' % (_fold_words(stream.get('codec', '')), _fold_words(stream.get('name', '')))
    for pattern, val in CODEC_PATTERNS:
        if pattern.search(text):
            return val
    return 0


def _compile_priority_index(priority_list):
    """Precompute O(1) lookup tables for a parsed priority list [(base, region), ...]."""
    exact = {}
    generic = {}
    explicit_regions = {}
    wildcard_idx = None
    for idx, (base, region) in enumerate(priority_list or ()):
        if base == '*':
            if wildcard_idx is None:
                wildcard_idx = idx
        elif region:
            explicit_regions.setdefault(base, set()).add(region)
            exact.setdefault((base, region), idx)
        else:
            generic.setdefault(base, idx)
    return exact, generic, explicit_regions, wildcard_idx


def _match_priority_rank_indexed(stream_base, stream_region, compiled_index):
    if not stream_base or not compiled_index:
        return None
    exact, generic, explicit_regions, wildcard_idx = compiled_index

    if stream_region:
        idx = exact.get((stream_base, stream_region))
        if idx is not None:
            return idx, 1, '%s-%s' % (stream_base, stream_region)

    g_idx = generic.get(stream_base)
    if g_idx is not None:
        if not stream_region:
            return g_idx, 1, stream_base
        if stream_region not in explicit_regions.get(stream_base, ()):
            return g_idx, 0, stream_base

    if wildcard_idx is not None:
        return wildcard_idx, 0, '*'
    return None


def _match_priority_rank(stream_base, stream_region, priority_list):
    """
    Match (stream_base, stream_region) against a parsed priority list [(base, region), ...].
    Returns (index, exact_flag, matched_tag) or None if no match.
    Lower index is higher priority; exact_flag=1 beats 0 at the same index.
    """
    if not stream_base or not priority_list:
        return None
    return _match_priority_rank_indexed(stream_base, stream_region, _compile_priority_index(priority_list))


def _audio_score(stream, avoid_commentary=True, avoid_audio_desc=True, prefer_high_quality=True):
    idx = _safe_int(stream.get('index', 0), 0)
    comm_penalty = -1000 if (avoid_commentary and is_commentary(stream)) else 0
    ad_penalty = -500 if (avoid_audio_desc and is_audio_description(stream)) else 0
    orig_bonus = 50 if stream.get('isoriginal') else 0
    default_bonus = 10 if stream.get('isdefault') else 0
    channels = _safe_int(stream.get('channels', 0), 0)
    codec = _codec_score(stream)
    if prefer_high_quality:
        return (comm_penalty + ad_penalty, orig_bonus, codec, channels, default_bonus, -idx)
    return (comm_penalty + ad_penalty, orig_bonus, default_bonus, codec, channels, -idx)


def select_audio_stream(audiostreams, original_lang=None, audio_config=None):
    """
    Choose the best audio stream according to audio_config.
    Returns (selected_stream_dict_or_None, resolved_audio_lang_code, reason_str).
    """
    valid_streams = [s for s in (audiostreams or ()) if isinstance(s, dict)]
    if not valid_streams:
        return None, '', 'no_audio_streams'

    cfg = audio_config if isinstance(audio_config, dict) else {}
    mode = str(cfg.get('mode') or 'original').strip().lower()
    if mode == 'disabled':
        return None, '', 'audio_disabled'

    avoid_comm = bool(cfg.get('avoid_commentary', True))
    avoid_ad = bool(cfg.get('avoid_audio_description', True))
    prefer_hq = bool(cfg.get('prefer_high_quality', True))
    preferred_list = parse_lang_list(cfg.get('preferred_languages', ''))
    fallback_list = parse_lang_list(cfg.get('fallback_languages', ''))

    # Precompute stream metadata and scores once per call
    analyzed = []
    for s in valid_streams:
        base = normalize_lang(s.get('language', ''), s.get('name', ''))
        region = classify_stream_region(s, base) if base else ''
        score = _audio_score(s, avoid_comm, avoid_ad, prefer_hq)
        analyzed.append((s, base, region, score))

    def pick_from_priority(prio_list, reason_prefix, require_clean=False):
        if not prio_list:
            return None
        compiled = _compile_priority_index(prio_list)
        best_item = None
        for s, base, region, score in analyzed:
            if not base:
                continue
            if require_clean and score[0] < 0:
                continue
            ranked = _match_priority_rank_indexed(base, region, compiled)
            if ranked is None:
                continue
            p_idx, exact_flag, tag = ranked
            key = (score[0], -p_idx, exact_flag) + score[1:]
            if best_item is None or key > best_item[0]:
                best_item = (key, s, base, tag)
        if best_item is None:
            return None
        _, best, base, tag = best_item
        return best, base, '%s:%s' % (reason_prefix, tag)

    if mode == 'preferred':
        picked = pick_from_priority(preferred_list, 'matched_preferred_audio', require_clean=True)
        if picked:
            return picked

    # 'original' mode (and fallback when preferred mode finds no clean match)
    target = normalize_lang(original_lang) if original_lang else ''
    if mode == 'original' and target:
        target_prio = []
        seen_tp = set()
        for pair in preferred_list + fallback_list:
            if pair[0] == target and pair not in seen_tp:
                seen_tp.add(pair)
                target_prio.append(pair)
        if (target, '') not in seen_tp:
            target_prio.append((target, ''))
        picked = pick_from_priority(target_prio, 'matched_original_lang', require_clean=True)
        if picked:
            return picked

    # Fallback: MKV/container 'isoriginal' flag (clean only)
    flagged = [item for item in analyzed if item[0].get('isoriginal') and item[3][0] >= 0]
    if flagged:
        best_s, best_lang, _, _ = max(flagged, key=lambda item: item[3])
        return best_s, best_lang, 'matched_isoriginal_flag'

    # Fallback: user's fallback language priority list (clean only)
    if fallback_list:
        picked = pick_from_priority(fallback_list, 'matched_fallback_audio', require_clean=True)
        if picked:
            return picked

    # Final fallback: default non-commentary stream (or first stream if all are commentary/AD)
    clean = [item for item in analyzed if item[3][0] >= 0]
    pool = clean if clean else analyzed
    defaults = [item for item in pool if item[0].get('isdefault')]
    best_s, best_lang, _, _ = defaults[0] if defaults else pool[0]
    return best_s, best_lang, 'fallback_default'


def _rule_matches_audio(rule, audio_base, audio_region):
    if not isinstance(rule, dict):
        return False
    when_audio = parse_lang_list(rule.get('when_audio', ''))
    if not when_audio:
        return False
    for base, region in when_audio:
        if base == '*':
            return True
        if base == audio_base:
            if not region or region == audio_region:
                return True
    return False


def find_matching_subtitle_rule(rules, audio_lang, audio_region=''):
    """Find the first subtitle rule matching the given audio language (and optional region)."""
    audio_base = ''
    eff_region = _fold(audio_region) if audio_region else ''
    if audio_lang:
        if not eff_region:
            parsed_base, parsed_region = parse_lang_tag(audio_lang)
            if parsed_base and parsed_base != '*':
                audio_base = parsed_base
                eff_region = parsed_region
            else:
                audio_base = normalize_lang(audio_lang)
        else:
            audio_base = normalize_lang(audio_lang)
    for rule in rules or ():
        if _rule_matches_audio(rule, audio_base, eff_region):
            return rule
    return None


def select_subtitle_stream(subtitles, audio_lang, subtitle_rules=None, audio_region=''):
    """
    Evaluate conditional subtitle rules against the available subtitles.
    Returns (action, selected_sub_dict_or_None, reason_str):
      - action == 'enable': enable selected_sub_dict
      - action == 'disable': disable subtitles
      - action == 'keep': leave current subtitle state untouched
    """
    if subtitle_rules is None:
        subtitle_rules = [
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

    rule = find_matching_subtitle_rule(subtitle_rules, audio_lang, audio_region=audio_region)
    if not rule:
        return 'keep', None, 'no_matching_rule'

    action = str(rule.get('action') or 'select').strip().lower()
    if action == 'off':
        return 'disable', None, 'rule_off'

    on_no_match = str(rule.get('on_no_match') or 'keep').strip().lower()
    valid_subs = [s for s in (subtitles or ()) if isinstance(s, dict)]
    if not valid_subs:
        if action == 'forced_only' or on_no_match == 'disable':
            return 'disable', None, 'no_subtitles_disable'
        return 'keep', None, 'no_subtitles'

    prio_list = parse_lang_list(rule.get('languages', ''))
    if not prio_list:
        if action == 'forced_only' or on_no_match == 'disable':
            return 'disable', None, 'empty_languages_disable'
        return 'keep', None, 'empty_languages'

    sdh_pref = str(rule.get('sdh') or 'avoid').strip().lower()
    allow_forced_fallback = bool(rule.get('allow_forced_fallback', True))
    compiled_prio = _compile_priority_index(prio_list)

    best_candidate = None
    for sub in valid_subs:
        base = normalize_lang(sub.get('language', ''), sub.get('name', ''))
        if not base:
            continue
        region = classify_stream_region(sub, base)
        ranked = _match_priority_rank_indexed(base, region, compiled_prio)
        if ranked is None:
            continue

        if is_commentary(sub):
            continue

        p_idx, exact_flag, tag = ranked
        idx = _safe_int(sub.get('index', 0), 0)
        forced = is_forced_sub(sub)
        sdh = is_sdh_sub(sub, base_lang=base)
        is_def = 1 if sub.get('isdefault') else 0

        if action == 'forced_only':
            if not forced:
                continue
            tier = 100
            sdh_score = 0
            label = '%s_forced' % tag
        else:
            if not forced:
                tier = 100
                if sdh_pref == 'prefer':
                    sdh_score = 1 if sdh else 0
                elif sdh_pref == 'avoid':
                    sdh_score = 0 if sdh else 1
                else:
                    sdh_score = 0
                label = '%s_sdh' % tag if sdh else '%s_full' % tag
            elif allow_forced_fallback:
                tier = 20
                sdh_score = 0
                label = '%s_forced_fallback' % tag
            else:
                continue

        key = (tier, -p_idx, exact_flag, sdh_score, is_def, -idx)
        if best_candidate is None or key > best_candidate[0]:
            best_candidate = (key, sub, label)

    if best_candidate is None:
        if action == 'forced_only' or on_no_match == 'disable':
            return 'disable', None, 'no_matching_subtitle_disable'
        return 'keep', None, 'no_matching_subtitle'

    _, best_sub, best_label = best_candidate
    return 'enable', best_sub, best_label
