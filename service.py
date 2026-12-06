# -*- coding: utf-8 -*-
import json
import os
import threading
import time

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


def jsonrpc(method, params=None):
    payload = {'jsonrpc': '2.0', 'id': 1, 'method': method}
    if params is not None:
        payload['params'] = params
    try:
        raw = xbmc.executeJSONRPC(json.dumps(payload))
        return json.loads(raw).get('result')
    except Exception:
        return None


class AutoLangService(xbmc.Monitor):
    def __init__(self):
        super(AutoLangService, self).__init__()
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
        self._lock = threading.Lock()
        self._session_id = 0
        self.player = AutoLangPlayer(self)

    def _load_config(self):
        raw_settings = read_kodi_settings(self.addon)
        return build_config(raw_settings, rules_json_path=self.rules_json_path, log_fn=self.log)

    def onSettingsChanged(self):
        self.addon = xbmcaddon.Addon(ADDON_ID)
        self.config = self._load_config()
        self.resolver.custom_api_key = self.config['tmdb_api_key']
        self.resolver.auto_detect_api_key = self.config['auto_detect_tmdb_key']
        self.log('settings reloaded (source=%s)' % self.config['rules_source'])

    def log(self, msg, force=False):
        debug_enabled = self.config.get('debug_log', False) if hasattr(self, 'config') else False
        if force or debug_enabled:
            xbmc.log('[%s] %s' % (ADDON_ID, msg), xbmc.LOGINFO)

    def notify(self, msg):
        if self.config.get('show_toast', False):
            xbmcgui.Dialog().notification('AutoLang', msg, xbmcgui.NOTIFICATION_INFO, 2500, False)

    def trigger_selection(self):
        # Reload rules.json if user edited it without reopening Kodi settings
        self.config = self._load_config()
        if not self.config.get('enabled', True):
            return
        with self._lock:
            self._session_id += 1
            sid = self._session_id
        t = threading.Thread(target=self._handle_playback, args=(sid,), daemon=True)
        t.start()

    def _is_stale(self, sid):
        return self.abortRequested() or sid != self._session_id or not self.player.isPlayingVideo()

    def _get_video_player_id(self):
        players = jsonrpc('Player.GetActivePlayers') or []
        for p in players:
            if p.get('type') == 'video':
                return p.get('playerid')
        return None

    def _get_player_props(self, player_id):
        return jsonrpc(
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
                res = jsonrpc(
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

                uids = item.get('uniqueid') or {}
                if uids.get('tmdb'):
                    tmdb_id = str(uids['tmdb']).strip()
                if str(uids.get('imdb') or '').lower().startswith('tt'):
                    imdb_id = str(uids['imdb']).strip()
                if uids.get('tvdb'):
                    tvdb_id = str(uids['tvdb']).strip()

                tvshowid = item.get('tvshowid')
                if tvshowid and int(tvshowid) > 0:
                    is_library_item = True
                    show_res = jsonrpc(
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
                    if str(suids.get('imdb') or '').lower().startswith('tt'):
                        imdb_id = str(suids['imdb']).strip()
                    if suids.get('tvdb'):
                        tvdb_id = str(suids['tvdb']).strip()
                    title = str(show.get('originaltitle') or show.get('title') or '').strip()
                    if show.get('year'):
                        year = str(show['year']).strip()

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

        # 3. Kodi VideoInfoTag fallback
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

    def _apply_once(self, player_id, original_lang):
        props = self._get_player_props(player_id)
        if not props:
            return None, None, None

        audiostreams = props.get('audiostreams') or []
        subtitles = props.get('subtitles') or []
        curr_audio = props.get('currentaudiostream') or {}
        curr_sub = props.get('currentsubtitle') or {}
        sub_enabled = bool(props.get('subtitleenabled'))

        self.log(
            'streams detected: audio=%d subs=%d orig_lang=%s rules=%s'
            % (len(audiostreams), len(subtitles), original_lang or 'unknown', self.config['rules_source'])
        )

        # 1. Audio selection
        chosen_audio_idx = curr_audio.get('index')
        chosen_audio_stream = curr_audio
        chosen_audio_lang = normalize_lang(curr_audio.get('language', ''), curr_audio.get('name', ''))

        audio_cfg = self.config['audio']
        if self.config.get('auto_audio', True) and audio_cfg.get('mode') != 'disabled' and audiostreams:
            audio_stream, resolved_lang, audio_reason = select_audio_stream(
                audiostreams,
                original_lang=original_lang,
                audio_config=audio_cfg,
            )
            if audio_stream is not None:
                chosen_audio_idx = audio_stream.get('index')
                chosen_audio_stream = audio_stream
                chosen_audio_lang = resolved_lang or chosen_audio_lang
                if chosen_audio_idx != curr_audio.get('index'):
                    jsonrpc('Player.SetAudioStream', {'playerid': player_id, 'stream': chosen_audio_idx})
                    self.log(
                        'audio -> #%s [%s | %s] (%s)'
                        % (chosen_audio_idx, audio_stream.get('language'), audio_stream.get('name'), audio_reason)
                    )
                    time.sleep(0.35)
                else:
                    self.log(
                        'audio kept #%s [%s | %s] (%s)'
                        % (chosen_audio_idx, audio_stream.get('language'), audio_stream.get('name'), audio_reason)
                    )

        # 2. Conditional subtitle selection
        want_sub_action = None
        chosen_sub_idx = None
        if self.config.get('auto_subs', True):
            effective_lang = chosen_audio_lang or original_lang
            effective_region = (
                classify_stream_region(chosen_audio_stream, effective_lang)
                if chosen_audio_stream and effective_lang
                else ''
            )
            sub_action, sub_stream, sub_reason = select_subtitle_stream(
                subtitles,
                audio_lang=effective_lang,
                subtitle_rules=self.config['subtitle_rules'],
                audio_region=effective_region,
            )
            want_sub_action = sub_action
            if sub_action == 'enable' and sub_stream is not None:
                chosen_sub_idx = sub_stream.get('index')
                if chosen_sub_idx != curr_sub.get('index') or not sub_enabled:
                    jsonrpc(
                        'Player.SetSubtitle',
                        {'playerid': player_id, 'subtitle': chosen_sub_idx, 'enable': True},
                    )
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
                    jsonrpc('Player.SetSubtitle', {'playerid': player_id, 'subtitle': 'off'})
                    self.log('subs -> off (%s, audio=%s)' % (sub_reason, effective_lang))
                else:
                    self.log('subs kept off (%s, audio=%s)' % (sub_reason, effective_lang))
            else:
                self.log('subs unchanged: %s (audio=%s)' % (sub_reason, effective_lang))

        return chosen_audio_idx, want_sub_action, chosen_sub_idx

    def _handle_playback(self, sid):
        init_delay = self.config.get('initial_delay_ms', 800) / 1000.0
        if init_delay > 0:
            time.sleep(init_delay)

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
            time.sleep(0.25)

        if self._is_stale(sid) or player_id is None or not props:
            return

        original_lang = ''
        if self.config['audio'].get('mode') == 'original':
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

        want_audio, want_sub_action, want_sub_idx = self._apply_once(player_id, original_lang)

        verify_delay = self.config.get('verify_delay_ms', 2500) / 1000.0
        if verify_delay <= 0:
            return

        time.sleep(verify_delay)
        if self._is_stale(sid):
            return
        after = self._get_player_props(player_id)
        if not after:
            return
        cur_a = (after.get('currentaudiostream') or {}).get('index')
        cur_s = (after.get('currentsubtitle') or {}).get('index')
        sub_on = bool(after.get('subtitleenabled'))

        reapplied = False
        if want_audio is not None and cur_a != want_audio:
            jsonrpc('Player.SetAudioStream', {'playerid': player_id, 'stream': want_audio})
            reapplied = True
        if want_sub_action == 'enable' and want_sub_idx is not None and (cur_s != want_sub_idx or not sub_on):
            jsonrpc('Player.SetSubtitle', {'playerid': player_id, 'subtitle': want_sub_idx, 'enable': True})
            reapplied = True
        elif want_sub_action == 'disable' and sub_on:
            jsonrpc('Player.SetSubtitle', {'playerid': player_id, 'subtitle': 'off'})
            reapplied = True

        if reapplied:
            self.log(
                'reapplied streams after initial seek settle (audio=%s sub=%s action=%s)'
                % (want_audio, want_sub_idx, want_sub_action)
            )
        elif want_audio is not None or want_sub_action in ('enable', 'disable'):
            sub_label = 'off' if want_sub_action == 'disable' else '#%s' % want_sub_idx
            self.notify('Audio #%s | Sub %s' % (want_audio, sub_label))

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
        self.service.trigger_selection()


if __name__ == '__main__':
    AutoLangService().run()
