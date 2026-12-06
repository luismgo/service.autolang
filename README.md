# AutoLang (`service.autolang`)

A lightweight Kodi 19+ (Python 3) service addon that automatically selects the **original audio language** (or your preferred audio languages) and applies **conditional subtitle rules** based on the active audio track.

Works with local libraries, Jellyfin for Kodi, Plex/Emby, and streaming addons (Fen Light, POV, Umbrella, etc.).

## Features

- **Original audio detection**: Resolves the movie or TV show's `original_language` via TMDB (using TMDB, IMDb, TVDB IDs, or title + year) with local JSON caching, plus MKV `isoriginal` flag fallback.
- **Smart audio scoring**: Automatically avoids commentary and audio description (AD) tracks, and prefers higher-quality codecs (TrueHD/Atmos > DTS-HD MA > EAC3/DTS > AC3 > AAC) and higher channel counts.
- **Conditional subtitle rules**: Pick different subtitle languages, SDH preferences, forced-only tracks, or disable subtitles depending on the active audio language.
- **Full language support**: Recognizes all 184 ISO 639-1 languages (plus ISO 639-2/B & T codes, free-text track names, and passthrough for ISO 639-3 codes like `ast` or `gsw`).
- **Regional variant awareness**: Built-in track-name heuristics for `es-419` vs `es-es`, `pt-br` vs `pt-pt`, `fr-ca` (VFQ) vs `fr-fr` (VFF), `zh-hans` vs `zh-hant`, and `en-us` vs `en-gb`, plus generic BCP-47 tag matching for any language (e.g. `de-at`, `nl-be`, `ar-eg`, `en-au`).
- **Localized Kodi UI**: Settings available in English, Spanish, Brazilian Portuguese, French, and German.
- **Advanced `rules.json` support**: Drop a `rules.json` file in `addon_data/service.autolang/` for unlimited conditional rules.
- **Zero external dependencies**: Uses only Python's standard library and Kodi's built-in APIs.

## Installation

1. Download the latest `service.autolang-x.y.z.zip` from the [Releases](https://github.com/luismgo/service.autolang/releases) page (or build it locally with `python3 scripts/build_zip.py`).
2. In Kodi, go to **Add-ons** > **Install from zip file** and select the downloaded zip.
3. Open **Add-ons** > **My add-ons** > **Services** > **AutoLang** > **Configure** to customize your rules.

## Configuration (Kodi Settings)

Out of the box, AutoLang selects the **original audio language** (falling back to English) and **standard English subtitles** (avoiding SDH). Open the addon settings to customize audio modes and conditional subtitle rules.

### Audio
- **Audio selection mode**:
  - `Original language (TMDB / metadata)`: Picks the original language track, falling back to the container's `isoriginal` flag and then your fallback audio list.
  - `Preferred language list`: Always picks from your comma-separated preferred audio list (e.g. `es-419,es,en`).
  - `Disabled`: Leaves Kodi's audio choice untouched while still running conditional subtitle rules.
- **TMDB API Key** (under *Advanced*): Optional free v3 API key from [themoviedb.org](https://www.themoviedb.org/settings/api). If left blank and auto-detection is enabled, AutoLang will check for an existing key configured in Fen Light, TMDb Helper, Umbrella, or POV. Without a TMDB key, container `isoriginal` flags and conditional subtitles still work.

### Subtitles
Configure up to 3 **Conditional Rules** (evaluated in order) plus a **Default Rule** for all other audio languages:

- **When audio language is**: Comma-separated ISO 639-1 codes (e.g. `en` or `en,es`). Leave empty to disable the rule.
- **Action**:
  - `Select subtitle`: Pick the best matching track from your priority list.
  - `Forced subtitles only`: Pick only forced tracks (turns subtitles off if none exist).
  - `Disable subtitles`: Turn subtitles off.
- **Subtitle language priority**: Comma-separated list supporting regional tags (e.g. `es-419,es,es-es,en`).
- **SDH preference**: `Prefer SDH`, `Prefer standard (avoid SDH)`, or `No preference`.

### Supported Regional Tags

| Tag | Matches |
| --- | --- |
| `es-419` (or `es-mx`, `es-la`) | Latin American Spanish |
| `es-es` | Spain / Castilian Spanish |
| `pt-br` | Brazilian Portuguese |
| `pt-pt` | European Portuguese |
| `fr-ca` | Canadian / Quebec French (VFQ) |
| `fr-fr` | European French (VFF) |
| `zh-hans` (or `zh-cn`) | Simplified Chinese |
| `zh-hant` (or `zh-tw`) | Traditional Chinese |
| `en-us` / `en-gb` | US / UK English |

Use the base code (e.g. `es`, `pt`, `fr`) to match generic tracks or any unlisted regional variant. Any standard BCP-47 regional tag (such as `de-at`, `nl-be`, `ar-eg`, `en-au`) and any 3-letter ISO 639-3 code (such as `ast`, `gsw`) also work automatically.

## Common Examples

### 1. Bilingual Spanish (LatAm) + English viewer
- **Audio mode**: Original language
- **Conditional rule 1**: When audio is `en` -> Action: `Select subtitle`, Languages: `en`, SDH: `Prefer SDH`
- **Default rule**: Action: `Select subtitle`, Languages: `es-419,es,es-es,en`, SDH: `Prefer standard`

### 2. Native English viewer (subs only for foreign audio + forced for English)
- **Audio mode**: Original language
- **Conditional rule 1**: When audio is `en` -> Action: `Forced subtitles only`, Languages: `en`
- **Default rule**: Action: `Select subtitle`, Languages: `en`, SDH: `Prefer standard`

### 3. Unlimited rules via `rules.json`
Create `rules.json` inside your Kodi `addon_data/service.autolang/` folder (see [`rules.example.json`](rules.example.json)):

- **Windows**: `%APPDATA%\Kodi\userdata\addon_data\service.autolang\rules.json`
- **Linux**: `~/.kodi/userdata/addon_data/service.autolang/rules.json`
- **LibreELEC / CoreELEC**: `/storage/.kodi/userdata/addon_data/service.autolang/rules.json`
- **Android / Nvidia Shield**: `/sdcard/Android/data/org.xbmc.kodi/files/.kodi/userdata/addon_data/service.autolang/rules.json`
- **macOS**: `~/Library/Application Support/Kodi/userdata/addon_data/service.autolang/rules.json`

```json
{
  "audio": {
    "mode": "original",
    "fallback_languages": ["en"],
    "avoid_commentary": true,
    "avoid_audio_description": true,
    "prefer_high_quality": true
  },
  "subtitle_rules": [
    {
      "when_audio": ["en"],
      "action": "select",
      "languages": ["en"],
      "sdh": "prefer",
      "allow_forced_fallback": true,
      "on_no_match": "keep"
    },
    {
      "when_audio": ["es"],
      "action": "forced_only",
      "languages": ["es-419", "es", "es-es"],
      "on_no_match": "disable"
    },
    {
      "when_audio": ["*"],
      "action": "select",
      "languages": ["es-419", "es", "es-es", "en"],
      "sdh": "avoid",
      "allow_forced_fallback": true,
      "on_no_match": "keep"
    }
  ]
}
```

## Development & Testing

```bash
python3 -m unittest discover -s tests -v
python3 scripts/build_zip.py
```

## License

MIT
