# Changelog

All notable changes to **AutoLang (service.autolang)** are documented here.

## [2.1.2] - 2026-12-06

### Stability & Memory
- Eliminated circular references between the Kodi service monitor, player callbacks, and TMDB resolver so Kodi cleans up cleanly on exit or addon reload.
- Replaced per-playback thread spawning with a single persistent worker thread that cancels previous selections immediately during fast zapping or playback stop/end/error events.
- Closed HTTP error responses explicitly and added bounded LRU + TTL caching (plus short-lived negative caching) for TMDB lookups so memory and disk usage stay bounded on low-RAM devices.
- Added atomic cache saves with `fsync` and automatic temporary file cleanup on failure, plus live reload of `rules.json` only when the file changes.

### Language & Track Selection
- Fixed `any` and `all` wildcard language tags so rules using them work as expected.
- Improved audio codec detection for common track labels (`DDP5.1`, `DD+5.1`, `AAC2.0`, `E-AC-3`, `AC-3`, `DTS:X`).
- Reduced false positives on forced subtitles (`English (Foreign)`), documentary narration tracks, and dubbing/phrase tags (`vff`, `no audio`).
- Consolidated free-text language matching from 172 regexes to 6 for faster startup and lower memory usage.
- Hardened stream and configuration parsing against malformed metadata or invalid `rules.json` entries.

### Kodi Settings & Packaging
- Added missing UI dependencies and dialog headings in Kodi addon settings (`resources/settings.xml`).
- Improved release zip packaging with atomic output and stricter exclusion of temporary/hidden files.

## [2.1.1] - 2026-12-06

### Fixes
- Fixed BCP-47 region fallback for `en`, `es`, `pt`, `fr`, and `zh` (such as `en-au`, `fr-be`, `es-ar`).
- Added support for BCP-47 script subtags (such as `sr-Latn-RS` and `es-Latn-419`).
- Tightened ISO 639-3 passthrough validation to reject private-use and non-language codes.
- Reduced false positives when inferring languages from free-text track titles.

## [2.1.0] - 2026-12-06

### Added
- Full ISO 639-1, ISO 639-2 (T/B), and ISO 639-3 language support with BCP-47 regional variants (`es-419`, `es-es`, `pt-br`, `fr-ca`, `zh-hans`, etc.).
- Localized Kodi settings interface in English, Spanish, Brazilian Portuguese, French, and German.

## [2.0.0] - 2026-12-06

### Added
- Customizable Kodi service addon for automatic original-language audio selection (via TMDB or container metadata) and conditional subtitle rules.
- Regional subtitle prioritization, SDH preferences (`prefer`, `avoid`, `any`), forced-only rules, and optional `rules.json` overrides.
- Automatic TMDB API key detection from installed Kodi addons (Fen Light, Fen, TMDb Helper, Umbrella, POV).
- Safe Kodi shutdown handling, underscore-separated track name matching, and optional toast notifications.
