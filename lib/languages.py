# -*- coding: utf-8 -*-
"""
Complete ISO 639-1 (all 184 codes) + ISO 639-2 (T & B) + common names mapping,
plus safe regex patterns for inferring language from free-text track names.
"""
import re

UNKNOWN_LANG_CODES = frozenset((
    'und', 'unk', 'unknown', 'xxx', 'none', 'mul', 'zxx', 'mis', 'nil', 'n/a',
    'not', 'off', 'yes', 'all', 'any', 'sub', 'dub', 'aac', 'dts', 'sdh', 'non',
    'vff', 'vfq', 'vfi', 'pcm', 'ogg', 'srt', 'ass', 'ssa', 'mka', 'ac3', 'mp3',
    'raw', 'sfx',
))


def is_valid_iso639_3_passthrough(code):
    """Accept 3-letter ASCII codes not in UNKNOWN_LANG_CODES or private-use qaa..qtz."""
    if not isinstance(code, str):
        return False
    norm = code.lower()
    if len(norm) != 3 or not norm.isascii() or not norm.isalpha():
        return False
    if norm in UNKNOWN_LANG_CODES:
        return False
    if 'qaa' <= norm <= 'qtz':
        return False
    return True

# Complete official ISO 639-1 table (184 languages):
# (iso639_1, (iso639_2t, iso639_2b, aliases...), (safe_name_keywords...))
ISO_639_1_DATA = (
    ('aa', ('aar',), ('afar',)),
    ('ab', ('abk',), ('abkhazian', 'abkhaz')),
    ('ae', ('ave',), ('avestan',)),
    ('af', ('afr',), ('afrikaans',)),
    ('ak', ('aka',), ('akan',)),
    ('am', ('amh',), ('amharic',)),
    ('an', ('arg',), ('aragonese',)),
    ('ar', ('ara',), ('arabic', 'arabe')),
    ('as', ('asm',), ('assamese',)),
    ('av', ('ava',), ('avaric',)),
    ('ay', ('aym',), ('aymara',)),
    ('az', ('aze',), ('azerbaijani', 'azeri')),
    ('ba', ('bak',), ('bashkir',)),
    ('be', ('bel',), ('belarusian', 'bielorruso')),
    ('bg', ('bul',), ('bulgarian', 'bulgaro')),
    ('bh', ('bih',), ('bihari',)),
    ('bi', ('bis',), ('bislama',)),
    ('bm', ('bam',), ('bambara',)),
    ('bn', ('ben',), ('bengali', 'bangla')),
    ('bo', ('bod', 'tib'), ('tibetan', 'tibetano')),
    ('br', ('bre',), ('breton',)),
    ('bs', ('bos',), ('bosnian', 'bosnio')),
    ('ca', ('cat',), ('catalan', 'valencian')),
    ('ce', ('che',), ('chechen',)),
    ('ch', ('cha',), ('chamorro',)),
    ('co', ('cos',), ('corsican',)),
    ('cr', ('cre',), ('cree',)),
    ('cs', ('ces', 'cze'), ('czech', 'checo')),
    ('cu', ('chu',), ('church slavic', 'old slavonic')),
    ('cv', ('chv',), ('chuvash',)),
    ('cy', ('cym', 'wel'), ('welsh', 'gales')),
    ('da', ('dan',), ('danish', 'danes', 'dansk')),
    ('de', ('deu', 'ger'), ('german', 'aleman', 'deutsch')),
    ('dv', ('div',), ('divehi', 'dhivehi', 'maldivian')),
    ('dz', ('dzo',), ('dzongkha',)),
    ('ee', ('ewe',), ('ewe',)),
    ('el', ('ell', 'gre'), ('greek', 'griego')),
    ('en', ('eng',), ('english', 'ingles')),
    ('eo', ('epo',), ('esperanto',)),
    ('es', ('spa', 'esp'), ('spanish', 'espanol', 'castellano', 'castilian', 'latino', 'latam')),
    ('et', ('est',), ('estonian', 'estonio')),
    ('eu', ('eus', 'baq'), ('basque', 'euskera', 'vasco')),
    ('fa', ('fas', 'per'), ('persian', 'farsi', 'persa')),
    ('ff', ('ful',), ('fulah', 'fulani')),
    ('fi', ('fin',), ('finnish', 'fines', 'suomi')),
    ('fj', ('fij',), ('fijian',)),
    ('fo', ('fao',), ('faroese',)),
    ('fr', ('fra', 'fre'), ('french', 'frances', 'francais')),
    ('fy', ('fry',), ('western frisian', 'frisian')),
    ('ga', ('gle',), ('irish', 'irlandes')),
    ('gd', ('gla',), ('scottish gaelic', 'gaelic')),
    ('gl', ('glg',), ('galician', 'gallego')),
    ('gn', ('grn',), ('guarani',)),
    ('gu', ('guj',), ('gujarati',)),
    ('gv', ('glv',), ('manx',)),
    ('ha', ('hau',), ('hausa',)),
    ('he', ('heb', 'iw'), ('hebrew', 'hebreo')),
    ('hi', ('hin',), ('hindi',)),
    ('ho', ('hmo',), ('hiri motu',)),
    ('hr', ('hrv', 'scr'), ('croatian', 'croata')),
    ('ht', ('hat',), ('haitian creole', 'haitian')),
    ('hu', ('hun',), ('hungarian', 'hungaro', 'magyar')),
    ('hy', ('hye', 'arm'), ('armenian', 'armenio')),
    ('hz', ('her',), ('herero',)),
    ('ia', ('ina',), ('interlingua',)),
    ('id', ('ind', 'in'), ('indonesian', 'indonesio')),
    ('ie', ('ile',), ('interlingue',)),
    ('ig', ('ibo',), ('igbo',)),
    ('ii', ('iii',), ('sichuan yi', 'nuosu')),
    ('ik', ('ipk',), ('inupiaq',)),
    ('io', ('ido',), ()),
    ('is', ('isl', 'ice'), ('icelandic', 'islandes')),
    ('it', ('ita',), ('italian', 'italiano')),
    ('iu', ('iku',), ('inuktitut',)),
    ('ja', ('jpn', 'jap', 'jp'), ('japanese', 'japones', 'nihongo')),
    ('jv', ('jav', 'jaw'), ('javanese',)),
    ('ka', ('kat', 'geo'), ('georgian', 'georgiano')),
    ('kg', ('kon',), ('kongo',)),
    ('ki', ('kik',), ('kikuyu', 'gikuyu')),
    ('kj', ('kua',), ('kuanyama', 'kwanyama')),
    ('kk', ('kaz',), ('kazakh', 'kazajo')),
    ('kl', ('kal',), ('kalaallisut', 'greenlandic')),
    ('km', ('khm',), ('khmer', 'cambodian')),
    ('kn', ('kan',), ('kannada',)),
    ('ko', ('kor',), ('korean', 'coreano')),
    ('kr', ('kau',), ('kanuri',)),
    ('ks', ('kas',), ('kashmiri',)),
    ('ku', ('kur',), ('kurdish', 'kurdo')),
    ('kv', ('kom',), ('komi',)),
    ('kw', ('cor',), ('cornish',)),
    ('ky', ('kir',), ('kyrgyz', 'kirghiz')),
    ('la', ('lat',), ('latin',)),
    ('lb', ('ltz',), ('luxembourgish', 'letzeburgesch')),
    ('lg', ('lug',), ('ganda', 'luganda')),
    ('li', ('lim',), ('limburgan', 'limburgish')),
    ('ln', ('lin',), ('lingala',)),
    ('lo', ('lao',), ('laotian',)),
    ('lt', ('lit',), ('lithuanian', 'lituano')),
    ('lu', ('lub',), ('luba-katanga',)),
    ('lv', ('lav',), ('latvian', 'leton')),
    ('mg', ('mlg',), ('malagasy',)),
    ('mh', ('mah',), ('marshallese',)),
    ('mi', ('mri', 'mao'), ('maori',)),
    ('mk', ('mkd', 'mac'), ('macedonian', 'macedonio')),
    ('ml', ('mal',), ('malayalam',)),
    ('mn', ('mon',), ('mongolian', 'mongol')),
    ('mr', ('mar',), ('marathi',)),
    ('ms', ('msa', 'may'), ('malay', 'malayo')),
    ('mt', ('mlt',), ('maltese', 'maltes')),
    ('my', ('mya', 'bur'), ('burmese', 'myanmar')),
    ('na', ('nau',), ('nauruan',)),
    ('nb', ('nob',), ('norwegian bokmal', 'bokmal')),
    ('nd', ('nde',), ('north ndebele',)),
    ('ne', ('nep',), ('nepali', 'nepalese')),
    ('ng', ('ndo',), ('ndonga',)),
    ('nl', ('nld', 'dut'), ('dutch', 'flemish', 'nederlands', 'holandes', 'neerlandes')),
    ('nn', ('nno',), ('norwegian nynorsk', 'nynorsk')),
    ('no', ('nor',), ('norwegian', 'noruego', 'norsk')),
    ('nr', ('nbl',), ('south ndebele',)),
    ('nv', ('nav',), ('navajo', 'navaho')),
    ('ny', ('nya',), ('chichewa', 'nyanja')),
    ('oc', ('oci',), ('occitan',)),
    ('oj', ('oji',), ('ojibwa',)),
    ('om', ('orm',), ('oromo',)),
    ('or', ('ori',), ('oriya', 'odia')),
    ('os', ('oss',), ('ossetian', 'ossetic')),
    ('pa', ('pan',), ('punjabi', 'panjabi')),
    ('pi', ('pli',), ('pali',)),
    ('pl', ('pol',), ('polish', 'polaco', 'polski')),
    ('ps', ('pus',), ('pashto', 'pushto')),
    ('pt', ('por',), ('portuguese', 'portugues', 'brazilian', 'brasileiro')),
    ('qu', ('que',), ('quechua',)),
    ('rm', ('roh',), ('romansh',)),
    ('rn', ('run',), ('rundi', 'kirundi')),
    ('ro', ('ron', 'rum', 'mo', 'mol'), ('romanian', 'moldavian', 'rumano')),
    ('ru', ('rus',), ('russian', 'ruso')),
    ('rw', ('kin',), ('kinyarwanda',)),
    ('sa', ('san',), ('sanskrit', 'sanscrito')),
    ('sc', ('srd',), ('sardinian',)),
    ('sd', ('snd',), ('sindhi',)),
    ('se', ('sme',), ('northern sami',)),
    ('sg', ('sag',), ('sango',)),
    ('si', ('sin',), ('sinhala', 'sinhalese')),
    ('sk', ('slk', 'slo'), ('slovak', 'eslovaco')),
    ('sl', ('slv',), ('slovenian', 'slovene', 'esloveno')),
    ('sm', ('smo',), ('samoan',)),
    ('sn', ('sna',), ('shona',)),
    ('so', ('som',), ('somali',)),
    ('sq', ('sqi', 'alb'), ('albanian', 'albanes')),
    ('sr', ('srp', 'scc', 'sh'), ('serbian', 'serbio')),
    ('ss', ('ssw',), ('swati',)),
    ('st', ('sot',), ('southern sotho', 'sesotho')),
    ('su', ('sun',), ('sundanese',)),
    ('sv', ('swe',), ('swedish', 'sueco', 'svenska')),
    ('sw', ('swa',), ('swahili',)),
    ('ta', ('tam',), ('tamil',)),
    ('te', ('tel',), ('telugu',)),
    ('tg', ('tgk',), ('tajik',)),
    ('th', ('tha',), ('thai', 'tailandes')),
    ('ti', ('tir',), ('tigrinya',)),
    ('tk', ('tuk',), ('turkmen',)),
    ('tl', ('tgl', 'fil'), ('tagalog', 'filipino')),
    ('tn', ('tsn',), ('tswana',)),
    ('to', ('ton',), ('tongan',)),
    ('tr', ('tur',), ('turkish', 'turco', 'turkce')),
    ('ts', ('tso',), ('tsonga',)),
    ('tt', ('tat',), ('tatar',)),
    ('tw', ('twi',), ()),
    ('ty', ('tah',), ('tahitian',)),
    ('ug', ('uig',), ('uighur', 'uyghur')),
    ('uk', ('ukr',), ('ukrainian', 'ucraniano')),
    ('ur', ('urd',), ('urdu',)),
    ('uz', ('uzb',), ('uzbek', 'uzbeko')),
    ('ve', ('ven',), ('venda',)),
    ('vi', ('vie',), ('vietnamese', 'vietnamita')),
    ('vo', ('vol',), ('volapuk',)),
    ('wa', ('wln',), ('walloon',)),
    ('wo', ('wol',), ('wolof',)),
    ('xh', ('xho',), ('xhosa',)),
    ('yi', ('yid', 'ji'), ('yiddish',)),
    ('yo', ('yor',), ('yoruba',)),
    ('za', ('zha',), ('zhuang',)),
    ('zh', ('zho', 'chi', 'cmn', 'yue', 'cn'), ('chinese', 'mandarin', 'cantonese', 'chino')),
    ('zu', ('zul',), ('zulu',)),
)

# Normalize Norwegian Bokmal / Nynorsk to 'no' when matching broad 'no' rules, while keeping direct ISO codes valid
CANONICAL_OVERRIDES = {
    'nb': 'no',
    'nn': 'no',
}

# Build LANG_MAP: code/name -> canonical ISO 639-1
LANG_MAP = {}
for _code, _codes, _names in ISO_639_1_DATA:
    _canon = CANONICAL_OVERRIDES.get(_code, _code)
    LANG_MAP[_code] = _canon
    for _c in _codes:
        LANG_MAP[_c] = _canon
    for _n in _names:
        LANG_MAP[_n] = _canon


# High-priority free-text patterns (checked before generic name table so 'Latin American Spanish' -> 'es', not 'la')
_PRIORITY_NAME_PATTERNS = (
    ('es', re.compile(r'\b(?:spanish|espanol|castellano|castilian|latino(?:americano|americana)?|latam|latin\s+american?|es[-\s](?:419|la|lat|mx|es|ar|co|cl|pe|ve|ec|gt|uy|py|bo|cr|pa|do|sv|hn|ni|pr|us|xl))\b')),
    ('en', re.compile(r'\b(?:english|ingles|en[-\s](?:us|gb|uk|ca|au))\b')),
    ('fr', re.compile(r'\b(?:french|frances|francais|vff|vfq|vfi)\b')),
    ('pt', re.compile(r'\b(?:portuguese|portugues|brazilian|brasileiro|pt[-\s](?:br|pt))\b')),
    ('zh', re.compile(r'\b(?:chinese|mandarin|cantonese|chino)\b')),
)

# Skip single-word names that collide with common non-language metadata words in track titles
_SKIP_FREE_TEXT_NAMES = frozenset((
    'latin', 'cree', 'ewe', 'afar', 'komi', 'venda', 'pali', 'akan', 'shona', 'sango',
    'fines', 'gales',
))


def _build_generic_name_matcher():
    covered = frozenset(code for code, _ in _PRIORITY_NAME_PATTERNS)
    keyword_to_lang = {}
    for code, _, names in ISO_639_1_DATA:
        canon = CANONICAL_OVERRIDES.get(code, code)
        if canon in covered:
            continue
        for name in names:
            if len(name) >= 4 and name not in _SKIP_FREE_TEXT_NAMES:
                keyword_to_lang.setdefault(name, canon)
    # Sort longest keywords first so multi-word names match before shorter prefixes
    ordered = sorted(keyword_to_lang.keys(), key=len, reverse=True)
    pattern = re.compile(r'\b(?:' + '|'.join(re.escape(k) for k in ordered) + r')\b') if ordered else None
    return pattern, keyword_to_lang


_GENERIC_NAME_PATTERN, _GENERIC_NAME_TO_LANG = _build_generic_name_matcher()


def match_name_lang(folded_name):
    """Infer canonical ISO 639-1 code from a folded track name in O(1) regex calls."""
    if not folded_name:
        return ''
    for code, pattern in _PRIORITY_NAME_PATTERNS:
        if pattern.search(folded_name):
            return code
    if _GENERIC_NAME_PATTERN is not None:
        m = _GENERIC_NAME_PATTERN.search(folded_name)
        if m:
            return _GENERIC_NAME_TO_LANG.get(m.group(0), '')
    return ''
