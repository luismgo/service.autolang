# -*- coding: utf-8 -*-
import re
import unicodedata

# Map ISO 639-1, ISO 639-2/B, ISO 639-2/T, ISO 639-3 and common names to ISO 639-1
LANG_MAP = {
    'en': 'en', 'eng': 'en', 'english': 'en', 'ingles': 'en',
    'es': 'es', 'spa': 'es', 'esp': 'es', 'spanish': 'es', 'espanol': 'es',
    'castellano': 'es', 'castilian': 'es', 'latino': 'es', 'latam': 'es',
    'ja': 'ja', 'jpn': 'ja', 'jap': 'ja', 'japanese': 'ja', 'japones': 'ja',
    'ko': 'ko', 'kor': 'ko', 'korean': 'ko', 'coreano': 'ko',
    'fr': 'fr', 'fra': 'fr', 'fre': 'fr', 'french': 'fr', 'frances': 'fr', 'francais': 'fr',
    'de': 'de', 'deu': 'de', 'ger': 'de', 'german': 'de', 'aleman': 'de', 'deutsch': 'de',
    'it': 'it', 'ita': 'it', 'italian': 'it', 'italiano': 'it',
    'pt': 'pt', 'por': 'pt', 'portuguese': 'pt', 'portugues': 'pt',
    'zh': 'zh', 'zho': 'zh', 'chi': 'zh', 'cmn': 'zh', 'yue': 'zh', 'cn': 'zh',
    'chinese': 'zh', 'mandarin': 'zh', 'cantonese': 'zh', 'chino': 'zh',
    'ru': 'ru', 'rus': 'ru', 'russian': 'ru', 'ruso': 'ru',
    'hi': 'hi', 'hin': 'hi', 'hindi': 'hi',
    'th': 'th', 'tha': 'th', 'thai': 'th', 'tailandes': 'th',
    'tr': 'tr', 'tur': 'tr', 'turkish': 'tr', 'turco': 'tr',
    'ar': 'ar', 'ara': 'ar', 'arabic': 'ar', 'arabe': 'ar',
    'pl': 'pl', 'pol': 'pl', 'polish': 'pl', 'polaco': 'pl', 'polski': 'pl',
    'nl': 'nl', 'nld': 'nl', 'dut': 'nl', 'dutch': 'nl', 'holandes': 'nl', 'neerlandes': 'nl', 'nederlands': 'nl',
    'sv': 'sv', 'swe': 'sv', 'swedish': 'sv', 'sueco': 'sv', 'svenska': 'sv',
    'da': 'da', 'dan': 'da', 'danish': 'da', 'danes': 'da', 'dansk': 'da',
    'no': 'no', 'nor': 'no', 'nob': 'no', 'nno': 'no', 'nb': 'no', 'nn': 'no',
    'norwegian': 'no', 'noruego': 'no', 'norsk': 'no',
    'fi': 'fi', 'fin': 'fi', 'finnish': 'fi', 'fines': 'fi', 'suomi': 'fi',
    'cs': 'cs', 'ces': 'cs', 'cze': 'cs', 'czech': 'cs', 'checo': 'cs',
    'hu': 'hu', 'hun': 'hu', 'hungarian': 'hu', 'hungaro': 'hu',
    'el': 'el', 'ell': 'el', 'gre': 'el', 'greek': 'el', 'griego': 'el',
    'he': 'he', 'heb': 'he', 'iw': 'he', 'hebrew': 'he', 'hebreo': 'he',
    'id': 'id', 'ind': 'id', 'indonesian': 'id', 'indonesio': 'id',
    'vi': 'vi', 'vie': 'vi', 'vietnamese': 'vi', 'vietnamita': 'vi',
    'tl': 'tl', 'tgl': 'tl', 'fil': 'tl', 'tagalog': 'tl', 'filipino': 'tl',
    'uk': 'uk', 'ukr': 'uk', 'ukrainian': 'uk', 'ucraniano': 'uk',
    'fa': 'fa', 'fas': 'fa', 'per': 'fa', 'persian': 'fa', 'farsi': 'fa', 'persa': 'fa',
    'ca': 'ca', 'cat': 'ca', 'catalan': 'ca',
    'ro': 'ro', 'ron': 'ro', 'rum': 'ro', 'romanian': 'ro', 'rumano': 'ro',
    'hr': 'hr', 'hrv': 'hr', 'croatian': 'hr', 'croata': 'hr',
    'sr': 'sr', 'srp': 'sr', 'serbian': 'sr', 'serbio': 'sr',
    'sk': 'sk', 'slk': 'sk', 'slo': 'sk', 'slovak': 'sk', 'eslovaco': 'sk',
    'bg': 'bg', 'bul': 'bg', 'bulgarian': 'bg', 'bulgaro': 'bg',
    'ms': 'ms', 'msa': 'ms', 'may': 'ms', 'malay': 'ms', 'malayo': 'ms',
    'bn': 'bn', 'ben': 'bn', 'bengali': 'bn',
    'ta': 'ta', 'tam': 'ta', 'tamil': 'ta',
    'te': 'te', 'tel': 'te', 'telugu': 'te',
    'is': 'is', 'isl': 'is', 'ice': 'is', 'icelandic': 'is', 'islandes': 'is',
}

# Longer/safer keywords for inferring language from free-text track name when tag is 'und'/empty
# Note: _fold_words() replaces underscores with spaces so Crunchyroll/scene names match cleanly.
NAME_LANG_PATTERNS = [
    ('es', re.compile(r'\b(spanish|espanol|castellano|castilian|latino|latam|latin\s*american?|es[-\s](?:419|mx|la|es|ar|co|cl))\b')),
    ('en', re.compile(r'\b(english|ingles|en[-\s](?:us|gb|uk|ca|au))\b')),
    ('ja', re.compile(r'\b(japanese|japones|nihongo)\b')),
    ('ko', re.compile(r'\b(korean|coreano)\b')),
    ('fr', re.compile(r'\b(french|frances|francais|vff|vfq|vfi)\b')),
    ('de', re.compile(r'\b(german|aleman|deutsch)\b')),
    ('it', re.compile(r'\b(italian|italiano)\b')),
    ('pt', re.compile(r'\b(portuguese|portugues|brazilian|brasileiro|pt[-\s](?:br|pt))\b')),
    ('zh', re.compile(r'\b(chinese|mandarin|cantonese|chino|simplified|traditional)\b')),
    ('ru', re.compile(r'\b(russian|ruso)\b')),
    ('hi', re.compile(r'\b(hindi)\b')),
    ('th', re.compile(r'\b(thai|tailandes)\b')),
    ('tr', re.compile(r'\b(turkish|turco)\b')),
    ('ar', re.compile(r'\b(arabic|arabe)\b')),
    ('pl', re.compile(r'\b(polish|polaco|polski)\b')),
    ('nl', re.compile(r'\b(dutch|nederlands|holandes)\b')),
    ('sv', re.compile(r'\b(swedish|svenska|sueco)\b')),
    ('da', re.compile(r'\b(danish|dansk|danes)\b')),
    ('no', re.compile(r'\b(norwegian|norsk|noruego)\b')),
    ('fi', re.compile(r'\b(finnish|suomi|fines)\b')),
]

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
    r'(\baudio\s*descript\w*|\baudiodescrip\w*|\bvisually\s*impaired\b|\bdescriptive\b|\bnarrat(?:ed|ion)\b|'
    r'[\(\[]ad[\)\]])'
)
RE_FORCED = re.compile(
    r'\b(forced|forzados?|foreign\s*(?:parts|only|dialogue)?|signs?\s*(?:&|and)?\s*songs?|'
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

CODEC_PATTERNS = [
    (re.compile(r'(?<![a-z0-9])(truehd|atmos)(?![a-z0-9])'), 60),
    (re.compile(r'(?<![a-z0-9])(dts[-\s]*hd\s*ma|dtshd[\s_-]*ma)(?![a-z0-9])'), 55),
    (re.compile(r'(?<![a-z0-9])(dts[-\s]*hd|dtshd[\s_-]*hra|flac)(?![a-z0-9])'), 50),
    (re.compile(r'(?<![a-z0-9])(lpcm|pcm)(?![a-z0-9])'), 48),
    (re.compile(r'(?<![a-z0-9])(eac3|e-ac3|dd\+|ddp)(?![a-z0-9])'), 40),
    (re.compile(r'(?<![a-z0-9])dts(?![a-z0-9])'), 38),
    (re.compile(r'(?<![a-z0-9])(ac3|dd)(?![a-z0-9+])'), 30),
    (re.compile(r'(?<![a-z0-9])opus(?![a-z0-9])'), 25),
    (re.compile(r'(?<![a-z0-9])aac(?![a-z0-9])'), 20),
    (re.compile(r'(?<![a-z0-9])vorbis(?![a-z0-9])'), 15),
    (re.compile(r'(?<![a-z0-9])mp3(?![a-z0-9])'), 10),
]


def _fold(text):
    if not text:
        return ''
    norm = unicodedata.normalize('NFKD', str(text))
    ascii_str = ''.join(ch for ch in norm if not unicodedata.combining(ch))
    return ascii_str.lower().strip()


def _fold_words(text):
    """Fold text and replace underscores with spaces so word-boundary regexes match scene/anime track names."""
    return _fold(text).replace('_', ' ')


def normalize_lang(raw_lang, track_name=''):
    """Return canonical ISO 639-1 code (e.g. 'en', 'es', 'ja') or '' if unknown."""
    raw = _fold(raw_lang)
    if raw and raw not in ('und', 'unk', 'unknown', 'xxx', 'none', 'mul'):
        if raw in LANG_MAP:
            return LANG_MAP[raw]
        base = re.split(r'[-_\s/]', raw)[0]
        if base in LANG_MAP:
            return LANG_MAP[base]

    name = _fold_words(track_name)
    if name:
        for code, pattern in NAME_LANG_PATTERNS:
            if pattern.search(name):
                return code
    return ''


def parse_lang_tag(spec):
    """
    Parse a user-configured language tag such as 'es-419', 'es-MX', 'pt-br', 'en', or '*'.
    Returns (base_lang, normalized_region). Region is '' if none specified.
    """
    raw = _fold(spec)
    if not raw:
        return '', ''
    if raw in ('*', 'any', 'all'):
        return '*', ''

    parts = [p for p in re.split(r'[-_\s/]+', raw) if p]
    if not parts:
        return '', ''

    base = LANG_MAP.get(parts[0], '')
    if not base:
        if len(parts[0]) == 2 and parts[0].isalpha():
            base = parts[0]
        else:
            return '', ''

    region = ''
    if len(parts) > 1:
        raw_region = parts[1]
        aliases = REGION_ALIASES.get(base, {})
        region = aliases.get(raw_region, raw_region)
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
        tokens = [t.strip() for t in re.split(r'[,;\s]+', spec) if t.strip()]
    else:
        tokens = [str(t).strip() for t in spec if str(t).strip()]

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
        return ''

    if base_lang == 'pt':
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
        return ''

    if base_lang == 'fr':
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
        return ''

    if base_lang == 'zh':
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
        return ''

    if base_lang == 'en':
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
        return ''

    # Generic BCP-47 region fallback (e.g. 'de-at', 'nl-be')
    parts = [p for p in re.split(r'[-_]', raw_lang) if p]
    if len(parts) >= 2 and LANG_MAP.get(parts[0]) == base_lang:
        return parts[1]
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


def _match_priority_rank(stream_base, stream_region, priority_list):
    """
    Match (stream_base, stream_region) against a parsed priority list [(base, region), ...].
    Returns (index, exact_flag, matched_tag) or None if no match.
    Lower index is higher priority; exact_flag=1 beats 0 at the same index.
    """
    if not stream_base or not priority_list:
        return None

    explicit_regions = {}
    for base, region in priority_list:
        if region:
            explicit_regions.setdefault(base, set()).add(region)

    # 1. Exact (base, region) match
    if stream_region:
        for idx, (base, region) in enumerate(priority_list):
            if base == stream_base and region == stream_region:
                return idx, 1, '%s-%s' % (base, region)

    # 2. Generic base match (e.g. 'es' matches generic 'es', or unlisted variant like 'es-es' if not listed elsewhere)
    for idx, (base, region) in enumerate(priority_list):
        if base == stream_base and region == '':
            if not stream_region:
                return idx, 1, base
            if stream_region not in explicit_regions.get(base, ()):
                return idx, 0, base

    # 3. Wildcard '*' match
    for idx, (base, region) in enumerate(priority_list):
        if base == '*':
            return idx, 0, '*'

    return None


def _audio_score(stream, avoid_commentary=True, avoid_audio_desc=True, prefer_high_quality=True):
    idx = stream.get('index', 0)
    comm_penalty = -1000 if (avoid_commentary and is_commentary(stream)) else 0
    ad_penalty = -500 if (avoid_audio_desc and is_audio_description(stream)) else 0
    orig_bonus = 50 if stream.get('isoriginal') else 0
    default_bonus = 10 if stream.get('isdefault') else 0
    channels = int(stream.get('channels', 0) or 0)
    codec = _codec_score(stream)
    if prefer_high_quality:
        return (comm_penalty + ad_penalty, orig_bonus, codec, channels, default_bonus, -idx)
    return (comm_penalty + ad_penalty, orig_bonus, default_bonus, codec, channels, -idx)


def select_audio_stream(audiostreams, original_lang=None, audio_config=None):
    """
    Choose the best audio stream according to audio_config.
    Returns (selected_stream_dict_or_None, resolved_audio_lang_code, reason_str).
    """
    if not audiostreams:
        return None, '', 'no_audio_streams'

    cfg = audio_config or {}
    mode = (cfg.get('mode') or 'original').lower()
    if mode == 'disabled':
        return None, '', 'audio_disabled'

    avoid_comm = cfg.get('avoid_commentary', True)
    avoid_ad = cfg.get('avoid_audio_description', True)
    prefer_hq = cfg.get('prefer_high_quality', True)
    preferred_list = parse_lang_list(cfg.get('preferred_languages', ''))
    fallback_list = parse_lang_list(cfg.get('fallback_languages', ''))

    def pick_from_priority(prio_list, reason_prefix, require_clean=False):
        if not prio_list:
            return None
        candidates = []
        for s in audiostreams:
            base = normalize_lang(s.get('language', ''), s.get('name', ''))
            if not base:
                continue
            region = classify_stream_region(s, base)
            ranked = _match_priority_rank(base, region, prio_list)
            if ranked is None:
                continue
            p_idx, exact_flag, tag = ranked
            score = _audio_score(s, avoid_comm, avoid_ad, prefer_hq)
            if require_clean and score[0] < 0:
                continue
            candidates.append(((score[0], -p_idx, exact_flag) + score[1:], s, base, tag))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0], reverse=True)
        _, best, base, tag = candidates[0]
        return best, base, '%s:%s' % (reason_prefix, tag)

    if mode == 'preferred':
        picked = pick_from_priority(preferred_list, 'matched_preferred_audio', require_clean=True)
        if picked:
            return picked

    # 'original' mode (and fallback when preferred mode finds no clean match)
    target = normalize_lang(original_lang) if original_lang else ''
    if mode == 'original' and target:
        target_prio = [(b, r) for (b, r) in (preferred_list + fallback_list) if b == target]
        if (target, '') not in target_prio:
            target_prio.append((target, ''))
        picked = pick_from_priority(target_prio, 'matched_original_lang', require_clean=True)
        if picked:
            return picked

    # Fallback: MKV/container 'isoriginal' flag (clean only)
    flagged = [
        s for s in audiostreams
        if s.get('isoriginal')
        and not (avoid_comm and is_commentary(s))
        and not (avoid_ad and is_audio_description(s))
    ]
    if flagged:
        best = max(flagged, key=lambda s: _audio_score(s, avoid_comm, avoid_ad, prefer_hq))
        lang = normalize_lang(best.get('language', ''), best.get('name', ''))
        return best, lang, 'matched_isoriginal_flag'

    # Fallback: user's fallback language priority list (clean only)
    if fallback_list:
        picked = pick_from_priority(fallback_list, 'matched_fallback_audio', require_clean=True)
        if picked:
            return picked

    # Final fallback: default non-commentary stream (or first stream if all are commentary/AD)
    clean = [
        s for s in audiostreams
        if not (avoid_comm and is_commentary(s))
        and not (avoid_ad and is_audio_description(s))
    ]
    pool = clean if clean else audiostreams
    defaults = [s for s in pool if s.get('isdefault')]
    best = defaults[0] if defaults else pool[0]
    lang = normalize_lang(best.get('language', ''), best.get('name', ''))
    return best, lang, 'fallback_default'


def _rule_matches_audio(rule, audio_base, audio_region):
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
    audio_base = normalize_lang(audio_lang) if audio_lang else ''
    for rule in rules or []:
        if _rule_matches_audio(rule, audio_base, audio_region):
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

    action = (rule.get('action') or 'select').lower()
    if action == 'off':
        return 'disable', None, 'rule_off'

    on_no_match = (rule.get('on_no_match') or 'keep').lower()
    if not subtitles:
        if action == 'forced_only' or on_no_match == 'disable':
            return 'disable', None, 'no_subtitles_disable'
        return 'keep', None, 'no_subtitles'

    prio_list = parse_lang_list(rule.get('languages', ''))
    if not prio_list:
        if action == 'forced_only' or on_no_match == 'disable':
            return 'disable', None, 'empty_languages_disable'
        return 'keep', None, 'empty_languages'

    sdh_pref = (rule.get('sdh') or 'avoid').lower()
    allow_forced_fallback = bool(rule.get('allow_forced_fallback', True))

    candidates = []
    for sub in subtitles:
        base = normalize_lang(sub.get('language', ''), sub.get('name', ''))
        if not base:
            continue
        region = classify_stream_region(sub, base)
        ranked = _match_priority_rank(base, region, prio_list)
        if ranked is None:
            continue

        p_idx, exact_flag, tag = ranked
        idx = sub.get('index', 0)
        forced = is_forced_sub(sub)
        comm = is_commentary(sub)
        sdh = is_sdh_sub(sub, base_lang=base)
        is_def = 1 if sub.get('isdefault') else 0

        if comm:
            continue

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
                    label = '%s_sdh' % tag if sdh else '%s_full' % tag
                elif sdh_pref == 'avoid':
                    sdh_score = 0 if sdh else 1
                    label = '%s_sdh' % tag if sdh else '%s_full' % tag
                else:
                    sdh_score = 0
                    label = '%s_full' % tag
            elif allow_forced_fallback:
                tier = 20
                sdh_score = 0
                label = '%s_forced_fallback' % tag
            else:
                continue

        candidates.append(((tier, -p_idx, exact_flag, sdh_score, is_def, -idx), sub, label))

    if not candidates:
        if action == 'forced_only' or on_no_match == 'disable':
            return 'disable', None, 'no_matching_subtitle_disable'
        return 'keep', None, 'no_matching_subtitle'

    candidates.sort(key=lambda item: item[0], reverse=True)
    _, best_sub, best_label = candidates[0]
    return 'enable', best_sub, best_label
