# -*- coding: utf-8 -*-
import json
import os
import threading
import weakref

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


def _safe_int(val, default=0):
    if isinstance(val, bool) or val is None:
        return default
    try:
        return int(val)
    except (TypeError, ValueError, OverflowError):
        return default


class AutoLangService(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()
        self._session_id = 0
        self._stop_event = threading.Event()
        self._work_event = threading.Event()
        self._cancel_event = threading.Event()
        self._pending_job = None

        addon = xbmcaddon.Addon(ADDON_ID)
        self.profile_dir = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
        del addon
        self.addon_data_dir = xbmcvfs.translatePath('special://profile/addon_data/')
        self.cache_path = os.path.join(self.profile_dir, 'orig_lang_cache.json')
        self.rules_json_path = os.path.join(self.profile_dir, 'rules.json')
        self._rules_json_sig = self._stat_rules_json()
        self.config = self._load_config()

        svc_ref = weakref.ref(self)

        def _resolver_log(msg):
            svc = svc_ref()
            if svc is not None:
                svc.log(msg)

        self.resolver = OriginalLanguageResolver(
            cache_path=self.cache_path,
            addon_data_dir=self.addon_data_dir,
            custom_api_key=self.config['tmdb_api_key'],
            auto_detect_api_key=self.config['auto_detect_tmdb_key'],
            log_fn=_resolver_log,
        )
        self.player = AutoLangPlayer(self)
        self._worker = threading.Thread(
            target=self._worker_loop,
            name='AutoLangWorker',
            daemon=True,
        )

    def _stat_rules_json(self):
        try:
            st = os.stat(self.rules_json_path)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _load_config(self):
        addon = xbmcaddon.Addon(ADDON_ID)
        raw_settings = read_kodi_settings(addon, log_fn=self.log)
        del addon
        self._rules_json_sig = self._stat_rules_json()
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
                self.log('JSON-RPC %s error: %s' % (method, parsed['error']), level=xbmc.LOGWARNING)
                return None
            return parsed.get('result')
        except Exception as exc:
            self.log('JSON-RPC %s exception: %s' % (method, exc), level=xbmc.LOGERROR)
            return None

    def onSettingsChanged(self):
        cfg = self._load_config()
        with self._lock:
            self.config = cfg
            resolver = self.resolver
        if resolver is not None:
            resolver.update_api_config(cfg['tmdb_api_key'], cfg['auto_detect_tmdb_key'])
        self.log('settings reloaded (source=%s)' % cfg['rules_source'])

    def log(self, msg, level=xbmc.LOGINFO, force=False):
        if level >= xbmc.LOGWARNING or force:
            xbmc.log('[%s] %s' % (ADDON_ID, msg), level)
            return
        cfg = self._get_config() if hasattr(self, '_lock') and hasattr(self, 'config') else None
        if isinstance(cfg, dict) and cfg.get('debug_log', False):
            xbmc.log('[%s] %s' % (ADDON_ID, msg), level)

    def notify(self, msg, cfg=None):
        if self._stop_event.is_set() or self.abortRequested():
            return
        active_cfg = cfg if cfg is not None else self._get_config()
        if active_cfg.get('show_toast', False) and msg:
            xbmcgui.Dialog().notification('AutoLang', msg, xbmcgui.NOTIFICATION_INFO, 2500, False)

    def trigger_selection(self):
        with self._lock:
            if self._stop_event.is_set() or not self.config.get('enabled', True):
                return
            self._session_id += 1
            sid = self._session_id
            old_cancel = self._cancel_event
            new_cancel = threading.Event()
            self._cancel_event = new_cancel
            self._pending_job = (sid, new_cancel)
            old_cancel.set()
            self._work_event.set()

    def cancel_selection(self):
        with self._lock:
            self._session_id += 1
            self._pending_job = None
            old_cancel = self._cancel_event
            self._cancel_event = threading.Event()
            old_cancel.set()

    def _wait_or_cancel(self, cancel_event, timeout):
        if self._stop_event.is_set() or self.abortRequested() or cancel_event.is_set():
            return True
        if timeout <= 0:
            return False
        return cancel_event.wait(timeout) or self._stop_event.is_set() or self.abortRequested()

    def _is_stale(self, sid):
        with self._lock:
            current = self._session_id
            player = self.player
        return (
            self._stop_event.is_set()
            or self.abortRequested()
            or sid != current
            or player is None
            or not player.isPlayingVideo()
        )

    def _worker_loop(self):
        while not self._stop_event.is_set() and not self.abortRequested():
            self._work_event.wait(timeout=1.0)
            if self._stop_event.is_set() or self.abortRequested():
                break
            with self._lock:
                self._work_event.clear()
                job = self._pending_job
                self._pending_job = None
            if job is None:
                continue
            sid, cancel_event = job
            try:
                self._handle_playback(sid, cancel_event)
            except Exception as exc:
                self.log('unhandled playback error: %s' % exc, level=xbmc.LOGERROR)

    def _get_video_player_id(self):
        players = self._jsonrpc('Player.GetActivePlayers') or []
        for p in players:
            if isinstance(p, dict) and p.get('type') == 'video':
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
                if _safe_int(item.get('id'), 0) > 0:
                    is_library_item = True
                item_type = str(item.get('type') or '').lower()
                if item_type in ('episode', 'tvshow'):
                    media_type = 'tv'
                elif item_type == 'movie':
                    media_type = 'movie'

                tvshowid = _safe_int(item.get('tvshowid'), 0)
                if tvshowid > 0:
                    is_library_item = True
                    # For episodes, read parent show IDs exclusively so episode uniqueids never leak into /tv/<id>
                    show_res = self._jsonrpc(
                        'VideoLibrary.GetTVShowDetails',
                        {
                            'tvshowid': tvshowid,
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
            except Exception as exc:
                self.log('Player.GetItem metadata extraction failed: %s' % exc)

        # 2. Streaming addons (Fen Light, POV, Umbrella, etc.) set script.trakt.ids; skip for library items
        if not is_library_item:
            try:
                raw_trakt = xbmc.getInfoLabel('Window(10000).Property(script.trakt.ids)')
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
            except Exception as exc:
                self.log('script.trakt.ids extraction failed: %s' % exc)

        # 3. Kodi VideoInfoTag fallback (skip episode uniqueids for library TV items to avoid cross-ID leaks)
        try:
            player = self.player
            if player is not None and player.isPlayingVideo():
                tag = player.getVideoInfoTag()
                if tag:
                    tag_mt = (tag.getMediaType() or '').lower().strip()
                    if tag_mt in ('episode', 'tvshow'):
                        media_type = 'tv'
                    elif tag_mt == 'movie' and not media_type:
                        media_type = 'movie'
                    elif not media_type and (tag.getTVShowTitle() or _safe_int(tag.getSeason(), 0) > 0):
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
        except Exception as exc:
            self.log('VideoInfoTag extraction failed: %s' % exc)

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

    def _apply_once(self, sid, cancel_event, player_id, original_lang, cfg, initial_props=None):
        props = initial_props if initial_props is not None else self._get_player_props(player_id)
        if not props or self._is_stale(sid):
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
                    if self._is_stale(sid):
                        return None, None, None, False
                    res = self._jsonrpc('Player.SetAudioStream', {'playerid': player_id, 'stream': want_audio})
                    if res is not None:
                        audio_changed = True
                        self.log(
                            'audio -> #%s [%s | %s] (%s)'
                            % (want_audio, audio_stream.get('language'), audio_stream.get('name'), audio_reason)
                        )
                        if self._wait_or_cancel(cancel_event, 0.35) or self._is_stale(sid):
                            return want_audio, None, None, audio_changed
                else:
                    self.log(
                        'audio kept #%s [%s | %s] (%s)'
                        % (want_audio, audio_stream.get('language'), audio_stream.get('name'), audio_reason)
                    )

        if self._is_stale(sid):
            return want_audio, None, None, audio_changed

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
                    if self._is_stale(sid):
                        return want_audio, want_sub_action, chosen_sub_idx, audio_changed
                    res = self._jsonrpc(
                        'Player.SetSubtitle',
                        {'playerid': player_id, 'subtitle': chosen_sub_idx, 'enable': True},
                    )
                    if res is not None:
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
                    if self._is_stale(sid):
                        return want_audio, want_sub_action, chosen_sub_idx, audio_changed
                    res = self._jsonrpc('Player.SetSubtitle', {'playerid': player_id, 'subtitle': 'off'})
                    if res is not None:
                        sub_changed = True
                        self.log('subs -> off (%s, audio=%s)' % (sub_reason, effective_lang))
                else:
                    self.log('subs kept off (%s, audio=%s)' % (sub_reason, effective_lang))
            else:
                self.log('subs unchanged: %s (audio=%s)' % (sub_reason, effective_lang))

        return want_audio, want_sub_action, chosen_sub_idx, (audio_changed or sub_changed)

    def _maybe_reload_rules_json(self):
        cfg = self._get_config()
        if cfg.get('use_custom_rules_json', True) and self._stat_rules_json() != self._rules_json_sig:
            new_cfg = self._load_config()
            with self._lock:
                self.config = new_cfg
                resolver = self.resolver
            if resolver is not None:
                resolver.update_api_config(new_cfg['tmdb_api_key'], new_cfg['auto_detect_tmdb_key'])
            return new_cfg
        return cfg

    def _handle_playback(self, sid, cancel_event):
        cfg = self._maybe_reload_rules_json()
        if not cfg.get('enabled', True):
            return

        init_delay = cfg.get('initial_delay_ms', 800) / 1000.0
        if self._wait_or_cancel(cancel_event, init_delay):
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
            if self._wait_or_cancel(cancel_event, 0.25):
                return

        if self._is_stale(sid) or player_id is None or not props:
            return

        original_lang = ''
        ran_tmdb_lookup = False
        if cfg.get('auto_audio', True) and cfg['audio'].get('mode') == 'original':
            media_type, tmdb_id, imdb_id, tvdb_id, title, year = self._collect_media_ids(player_id)
            resolver = self.resolver
            if resolver is not None and (tmdb_id or imdb_id or tvdb_id or title):
                ran_tmdb_lookup = True
                original_lang = resolver.resolve(
                    media_type=media_type,
                    tmdb_id=tmdb_id,
                    imdb_id=imdb_id,
                    tvdb_id=tvdb_id,
                    title=title,
                    year=year,
                    abort_fn=lambda: self._is_stale(sid),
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

        initial_props = None if ran_tmdb_lookup else props
        want_audio, want_sub_action, want_sub_idx, changed = self._apply_once(
            sid, cancel_event, player_id, original_lang, cfg, initial_props=initial_props
        )

        verify_delay = cfg.get('verify_delay_ms', 2500) / 1000.0
        reapplied = False
        if verify_delay > 0:
            if self._wait_or_cancel(cancel_event, verify_delay) or self._is_stale(sid):
                return
            after = self._get_player_props(player_id)
            if not after or self._is_stale(sid):
                return
            cur_a = (after.get('currentaudiostream') or {}).get('index')
            cur_s = (after.get('currentsubtitle') or {}).get('index')
            sub_on = bool(after.get('subtitleenabled'))

            if want_audio is not None and cur_a != want_audio:
                if self._jsonrpc('Player.SetAudioStream', {'playerid': player_id, 'stream': want_audio}) is not None:
                    reapplied = True
            if self._is_stale(sid):
                return
            if want_sub_action == 'enable' and want_sub_idx is not None and (cur_s != want_sub_idx or not sub_on):
                if (
                    self._jsonrpc(
                        'Player.SetSubtitle',
                        {'playerid': player_id, 'subtitle': want_sub_idx, 'enable': True},
                    )
                    is not None
                ):
                    reapplied = True
            elif want_sub_action == 'disable' and sub_on:
                if self._jsonrpc('Player.SetSubtitle', {'playerid': player_id, 'subtitle': 'off'}) is not None:
                    reapplied = True

            if reapplied:
                self.log(
                    'reapplied streams after initial seek settle (audio=%s sub=%s action=%s)'
                    % (want_audio, want_sub_idx, want_sub_action)
                )

        if (changed or reapplied) and not self._is_stale(sid):
            self.notify(self._format_toast(want_audio, want_sub_action, want_sub_idx), cfg=cfg)

    def _shutdown(self):
        self._stop_event.set()
        with self._lock:
            self._session_id += 1
            self._pending_job = None
            self._cancel_event.set()
            self._work_event.set()
        if self._worker.is_alive():
            self._worker.join(timeout=3.0)
        with self._lock:
            self.player = None
            self.resolver = None

    def run(self):
        self.log('service started', force=True)
        self._worker.start()
        try:
            while not self.abortRequested():
                if self.waitForAbort(10):
                    break
        finally:
            self._shutdown()
            self.log('service stopped', force=True)


class AutoLangPlayer(xbmc.Player):
    def __init__(self, service):
        super().__init__()
        self._service_ref = weakref.ref(service)

    def _get_service(self):
        return self._service_ref()

    def onAVStarted(self):
        if self.isPlayingVideo():
            svc = self._get_service()
            if svc is not None:
                svc.trigger_selection()

    def onPlayBackStopped(self):
        svc = self._get_service()
        if svc is not None:
            svc.cancel_selection()

    def onPlayBackEnded(self):
        svc = self._get_service()
        if svc is not None:
            svc.cancel_selection()

    def onPlayBackError(self):
        svc = self._get_service()
        if svc is not None:
            svc.cancel_selection()


if __name__ == '__main__':
    _service = AutoLangService()
    try:
        _service.run()
    finally:
        del _service
