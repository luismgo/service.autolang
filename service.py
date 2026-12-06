# -*- coding: utf-8 -*-
import json
import os
import threading

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from lib.config import build_config, read_kodi_settings
from lib.selector import (
    classify_stream_region,
    normalize_lang,
    select_audio_stream,
    select_subtitle_stream,
)
from lib.tmdb import OriginalLanguageResolver

ADDON_ID = 'service.autolang'


class AutoLangService(xbmc.Monitor):
    def __init__(self):
        super(AutoLangService, self).__init__()
        self._lock = threading.Lock()
        self._session_id = 0
        self.addon = xbmcaddon.Addon(ADDON_ID)
        self.profile_dir = xbmcvfs.translatePath(self.addon.getAddonInfo('profile'))
        self.addon_data_dir = xbmcvfs.translatePath('special://profile/addon_data/')
        self.cache_path = os.path.join(self.profile_dir, 'orig_lang_cache.json')
        self.rules_json_path = os.path.join(self.profile_dir, 'rules.json')
        self.config = self._load_config()
        self.resolver = OriginalLanguageResolver(
            cache_path=self.cache_path,
            addon_data_dir=self.addon_data_dir,
            custom_api_key=self.config['tmdb_api_key'],
            auto_detect_api_key=self.config['auto_detect_tmdb_key'],
            log_fn=self.log,
        )
        self.player = AutoLangPlayer(self)

    def _load_config(self):
        addon = xbmcaddon.Addon(ADDON_ID)
        raw_settings = read_kodi_settings(addon)
        return build_config(raw_settings, rules_json_path=self.rules_json_path, log_fn=self.log)

    def _get_config(self):
        with self._lock:
            return self.config

    def _jsonrpc(self, method, params=None):
        payload = {'jsonrpc': '2.0', 'id': 1, 'method': method}
        if params is not None:
            payload['params'] = params
        try:
            raw = xbmc.executeJSONRPC(json.dumps(payload))
            parsed = json.loads(raw)
            if 'error' in parsed:
                self.log('JSON-RPC %s error: %s' % (method, parsed['error']))
                return None
            return parsed.get('result')
        except Exception as exc:
            self.log('JSON-RPC %s exception: %s' % (method, exc))
            return None

    def onSettingsChanged(self):
        cfg = self._load_config()
        with self._lock:
            self.config = cfg
        self.resolver.custom_api_key = cfg['tmdb_api_key']
        self.resolver.auto_detect_api_key = cfg['auto_detect_tmdb_key']
        self.log('settings reloaded (source=%s)' % cfg['rules_source'])

    def log(self, msg, force=False):
        cfg = getattr(self, 'config', None)
        debug_enabled = cfg.get('debug_log', False) if isinstance(cfg, dict) else False
        if force or debug_enabled:
            xbmc.log('[%s] %s' % (ADDON_ID, msg), xbmc.LOGINFO)

    def notify(self, msg, cfg=None):
        active_cfg = cfg if cfg is not None else self._get_config()
        if active_cfg.get('show_toast', False) and msg:
            xbmcgui.Dialog().notification('AutoLang', msg, xbmcgui.NOTIFICATION_INFO, 2500, False)

    def trigger_selection(self):
        cfg = self._load_config()
        with self._lock:
            self.config = cfg
            if not cfg.get('enabled', True):
                return
            self._session_id += 1
            sid = self._session_id
        self.resolver.custom_api_key = cfg['tmdb_api_key']
        self.resolver.auto_detect_api_key = cfg['auto_detect_tmdb_key']
        t = threading.Thread(target=self._handle_playback, args=(sid, cfg), daemon=True)
        t.start()

    def _is_stale(self, sid):
        with self._lock:
            current = self._session_id
        return self.abortRequested() or sid != current or not self.player.isPlayingVideo()

    def _get_video_player_id(self):
        players = self._jsonrpc('Player.GetActivePlayers') or []
        for p in players:
            if p.get('type') == 'video':
                return p.get('playerid')
        return None

    def _get_player_props(self, player_id):
        return self._jsonrpc(
            'Player.GetProperties',
            {
                'playerid': player_id,
                'properties': [
                    'audiostreams',
                    'currentaudiostream',
                    'subtitles',
                    'currentsubtitle',
                    'subtitleenabled',
                ],
            },
        )

    def _collect_media_ids(self, player_id=None):
        tmdb_id = ''
        imdb_id = ''
        tvdb_id = ''
        media_type = ''
        title = ''
        year = ''
        is_library_item = False

        # 1. Kodi Player.GetItem + parent TVShowDetails (authoritative for Jellyfin and local library)
        if player_id is not None:
            try:
                res = self._jsonrpc(
                    'Player.GetItem',
                    {
                        'playerid': player_id,
                        'properties': ['tvshowid', 'showtitle', 'title', 'originaltitle', 'year', 'uniqueid', 'imdbnumber'],
                    },
                )
                item = (res or {}).get('item') or {}
                if item.get('id') is not None and int(item.get('id')) > 0:
                    is_library_item = True
                item_type = (item.get('type') or '').lower()
                if item_type in ('episode', 'tvshow'):
                    media_type = 'tv'
                elif item_type == 'movie':
                    media_type = 'movie'

                tvshowid = item.get('tvshowid')
                if tvshowid and int(tvshowid) > 0:
                    is_library_item = True
                    # For episodes, read parent show IDs exclusively so episode uniqueids never leak into /tv/<id>
                    show_res = self._jsonrpc(
                        'VideoLibrary.GetTVShowDetails',
                        {
                            'tvshowid': int(tvshowid),
                            'properties': ['title', 'originaltitle', 'year', 'uniqueid', 'imdbnumber'],
                        },
                    )
                    show = (show_res or {}).get('tvshowdetails') or {}
                    suids = show.get('uniqueid') or {}
                    if suids.get('tmdb'):
                        tmdb_id = str(suids['tmdb']).strip()
                    raw_imdb = str(suids.get('imdb') or show.get('imdbnumber') or '').strip()
                    if raw_imdb.lower().startswith('tt'):
                        imdb_id = raw_imdb
                    if suids.get('tvdb'):
                        tvdb_id = str(suids['tvdb']).strip()
                    title = str(show.get('originaltitle') or show.get('title') or '').strip()
                    if show.get('year'):
                        year = str(show['year']).strip()
                else:
                    uids = item.get('uniqueid') or {}
                    if uids.get('tmdb'):
                        tmdb_id = str(uids['tmdb']).strip()
                    raw_imdb = str(uids.get('imdb') or item.get('imdbnumber') or '').strip()
                    if raw_imdb.lower().startswith('tt'):
                        imdb_id = raw_imdb
                    if uids.get('tvdb'):
                        tvdb_id = str(uids['tvdb']).strip()

                if not title:
                    title = str(item.get('showtitle') or item.get('originaltitle') or item.get('title') or '').strip()
                if not year and item.get('year'):
                    year = str(item['year']).strip()
            except Exception:
                pass

        # 2. Streaming addons (Fen Light, POV, Umbrella, etc.) set script.trakt.ids; skip for library items
        if not is_library_item:
            try:
                raw_trakt = xbmcgui.Window(10000).getProperty('script.trakt.ids')
                if raw_trakt:
                    data = json.loads(raw_trakt)
                    if isinstance(data, dict):
                        if not tmdb_id and data.get('tmdb'):
                            tmdb_id = str(data.get('tmdb')).strip()
                        raw_imdb = str(data.get('imdb') or '').strip()
                        if not imdb_id and raw_imdb.lower().startswith('tt'):
                            imdb_id = raw_imdb
                        if data.get('tvdb'):
                            if not tvdb_id:
                                tvdb_id = str(data.get('tvdb')).strip()
                            if not media_type:
                                media_type = 'tv'
            except Exception:
                pass

        # 3. Kodi VideoInfoTag fallback (skip episode uniqueids for library TV items to avoid cross-ID leaks)
        try:
            tag = self.player.getVideoInfoTag()
            if tag:
                tag_mt = (tag.getMediaType() or '').lower().strip()
                if tag_mt in ('episode', 'tvshow'):
                    media_type = 'tv'
                elif tag_mt == 'movie' and not media_type:
                    media_type = 'movie'
                elif not media_type and (tag.getTVShowTitle() or (tag.getSeason() or 0) > 0):
                    media_type = 'tv'

                if not (is_library_item and media_type == 'tv'):
                    if not tmdb_id:
                        tmdb_id = str(tag.getUniqueID('tmdb') or '').strip()
                    if not imdb_id:
                        cand = str(tag.getUniqueID('imdb') or tag.getIMDBNumber() or '').strip()
                        if cand.lower().startswith('tt'):
                            imdb_id = cand
                    if not tvdb_id:
                        tvdb_id = str(tag.getUniqueID('tvdb') or '').strip()
                if not title:
                    title = str(tag.getTVShowTitle() or tag.getOriginalTitle() or tag.getTitle() or '').strip()
                if not year and tag.getYear():
                    year = str(tag.getYear()).strip()
        except Exception:
            pass

        return media_type, tmdb_id, imdb_id, tvdb_id, title, year

    def _format_toast(self, want_audio, want_sub_action, want_sub_idx):
        parts = []
        if want_audio is not None:
            parts.append('Audio #%s' % want_audio)
        if want_sub_action == 'enable' and want_sub_idx is not None:
            parts.append('Sub #%s' % want_sub_idx)
        elif want_sub_action == 'disable':
            parts.append('Sub off')
        return ' | '.join(parts)

    def _apply_once(self, player_id, original_lang, cfg):
        props = self._get_player_props(player_id)
        if not props:
            return None, None, None, False

        audiostreams = props.get('audiostreams') or []
        subtitles = props.get('subtitles') or []
        curr_audio = props.get('currentaudiostream') or {}
        curr_sub = props.get('currentsubtitle') or {}
        sub_enabled = bool(props.get('subtitleenabled'))

        self.log(
            'streams detected: audio=%d subs=%d orig_lang=%s rules=%s'
            % (len(audiostreams), len(subtitles), original_lang or 'unknown', cfg['rules_source'])
        )

        # 1. Audio selection
        want_audio = None
        audio_changed = False
        chosen_audio_stream = curr_audio
        chosen_audio_lang = normalize_lang(curr_audio.get('language', ''), curr_audio.get('name', ''))

        audio_cfg = cfg['audio']
        if cfg.get('auto_audio', True) and audio_cfg.get('mode') != 'disabled' and audiostreams:
            audio_stream, resolved_lang, audio_reason = select_audio_stream(
                audiostreams,
                original_lang=original_lang,
                audio_config=audio_cfg,
            )
            if audio_stream is not None:
                want_audio = audio_stream.get('index')
                chosen_audio_stream = audio_stream
                chosen_audio_lang = resolved_lang or chosen_audio_lang
                if want_audio != curr_audio.get('index'):
                    self._jsonrpc('Player.SetAudioStream', {'playerid': player_id, 'stream': want_audio})
                    audio_changed = True
                    self.log(
                        'audio -> #%s [%s | %s] (%s)'
                        % (want_audio, audio_stream.get('language'), audio_stream.get('name'), audio_reason)
                    )
                    if self.waitForAbort(0.35):
                        return want_audio, None, None, audio_changed
                else:
                    self.log(
                        'audio kept #%s [%s | %s] (%s)'
                        % (want_audio, audio_stream.get('language'), audio_stream.get('name'), audio_reason)
                    )

        # 2. Conditional subtitle selection
        want_sub_action = None
        chosen_sub_idx = None
        sub_changed = False
        if cfg.get('auto_subs', True):
            effective_lang = chosen_audio_lang or original_lang
            effective_region = (
                classify_stream_region(chosen_audio_stream, effective_lang)
                if chosen_audio_stream and effective_lang
                else ''
            )
            sub_action, sub_stream, sub_reason = select_subtitle_stream(
                subtitles,
                audio_lang=effective_lang,
                subtitle_rules=cfg['subtitle_rules'],
                audio_region=effective_region,
            )
            want_sub_action = sub_action
            if sub_action == 'enable' and sub_stream is not None:
                chosen_sub_idx = sub_stream.get('index')
                if chosen_sub_idx != curr_sub.get('index') or not sub_enabled:
                    self._jsonrpc(
                        'Player.SetSubtitle',
                        {'playerid': player_id, 'subtitle': chosen_sub_idx, 'enable': True},
                    )
                    sub_changed = True
                    self.log(
                        'subs -> #%s [%s | %s] (%s, audio=%s)'
                        % (chosen_sub_idx, sub_stream.get('language'), sub_stream.get('name'), sub_reason, effective_lang)
                    )
                else:
                    self.log(
                        'subs kept #%s [%s | %s] (%s)'
                        % (chosen_sub_idx, sub_stream.get('language'), sub_stream.get('name'), sub_reason)
                    )
            elif sub_action == 'disable':
                if sub_enabled:
                    self._jsonrpc('Player.SetSubtitle', {'playerid': player_id, 'subtitle': 'off'})
                    sub_changed = True
                    self.log('subs -> off (%s, audio=%s)' % (sub_reason, effective_lang))
                else:
                    self.log('subs kept off (%s, audio=%s)' % (sub_reason, effective_lang))
            else:
                self.log('subs unchanged: %s (audio=%s)' % (sub_reason, effective_lang))

        return want_audio, want_sub_action, chosen_sub_idx, (audio_changed or sub_changed)

    def _handle_playback(self, sid, cfg):
        init_delay = cfg.get('initial_delay_ms', 800) / 1000.0
        if init_delay > 0 and self.waitForAbort(init_delay):
            return

        player_id = None
        props = None
        for _ in range(30):
            if self._is_stale(sid):
                return
            player_id = self._get_video_player_id()
            if player_id is not None:
                props = self._get_player_props(player_id)
                if props and (props.get('audiostreams') or props.get('subtitles')):
                    break
            if self.waitForAbort(0.25):
                return

        if self._is_stale(sid) or player_id is None or not props:
            return

        original_lang = ''
        if cfg.get('auto_audio', True) and cfg['audio'].get('mode') == 'original':
            media_type, tmdb_id, imdb_id, tvdb_id, title, year = self._collect_media_ids(player_id)
            if tmdb_id or imdb_id or tvdb_id or title:
                original_lang = self.resolver.resolve(
                    media_type=media_type,
                    tmdb_id=tmdb_id,
                    imdb_id=imdb_id,
                    tvdb_id=tvdb_id,
                    title=title,
                    year=year,
                )
                self.log(
                    'TMDB lookup media_type=%s tmdb=%s imdb=%s tvdb=%s title=%s year=%s -> orig_lang=%s'
                    % (
                        media_type or '?',
                        tmdb_id or '-',
                        imdb_id or '-',
                        tvdb_id or '-',
                        title or '-',
                        year or '-',
                        original_lang or 'none',
                    )
                )

        if self._is_stale(sid):
            return

        want_audio, want_sub_action, want_sub_idx, changed = self._apply_once(player_id, original_lang, cfg)

        verify_delay = cfg.get('verify_delay_ms', 2500) / 1000.0
        reapplied = False
        if verify_delay > 0:
            if self.waitForAbort(verify_delay) or self._is_stale(sid):
                return
            after = self._get_player_props(player_id)
            if not after:
                return
            cur_a = (after.get('currentaudiostream') or {}).get('index')
            cur_s = (after.get('currentsubtitle') or {}).get('index')
            sub_on = bool(after.get('subtitleenabled'))

            if want_audio is not None and cur_a != want_audio:
                self._jsonrpc('Player.SetAudioStream', {'playerid': player_id, 'stream': want_audio})
                reapplied = True
            if want_sub_action == 'enable' and want_sub_idx is not None and (cur_s != want_sub_idx or not sub_on):
                self._jsonrpc('Player.SetSubtitle', {'playerid': player_id, 'subtitle': want_sub_idx, 'enable': True})
                reapplied = True
            elif want_sub_action == 'disable' and sub_on:
                self._jsonrpc('Player.SetSubtitle', {'playerid': player_id, 'subtitle': 'off'})
                reapplied = True

            if reapplied:
                self.log(
                    'reapplied streams after initial seek settle (audio=%s sub=%s action=%s)'
                    % (want_audio, want_sub_idx, want_sub_action)
                )

        if changed or reapplied:
            self.notify(self._format_toast(want_audio, want_sub_action, want_sub_idx), cfg=cfg)

    def run(self):
        self.log('service started', force=True)
        while not self.abortRequested():
            if self.waitForAbort(10):
                break
        self.log('service stopped', force=True)


class AutoLangPlayer(xbmc.Player):
    def __init__(self, service):
        super(AutoLangPlayer, self).__init__()
        self.service = service

    def onAVStarted(self):
        if self.isPlayingVideo():
            self.service.trigger_selection()


if __name__ == '__main__':
    AutoLangService().run()
