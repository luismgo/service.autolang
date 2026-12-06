# -*- coding: utf-8 -*-
import gc
import importlib
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
import weakref


def _install_kodi_mocks(profile_dir, settings_map=None, jsonrpc_handler=None, info_labels=None):
    settings_map = dict(settings_map or {})
    info_labels = dict(info_labels or {})
    logs = []
    notifications = []

    xbmc = types.ModuleType('xbmc')
    xbmc.LOGDEBUG = 0
    xbmc.LOGINFO = 1
    xbmc.LOGWARNING = 2
    xbmc.LOGERROR = 3

    class FakeMonitor:
        def __init__(self):
            self._aborted = threading.Event()

        def abortRequested(self):
            return self._aborted.is_set()

        def waitForAbort(self, timeout=0):
            return self._aborted.wait(timeout)

        def trigger_abort(self):
            self._aborted.set()

    class FakePlayer:
        def __init__(self):
            self._playing_video = True
            self._video_tag = None

        def isPlayingVideo(self):
            return self._playing_video

        def getVideoInfoTag(self):
            return self._video_tag

    xbmc.Monitor = FakeMonitor
    xbmc.Player = FakePlayer
    xbmc.log = lambda msg, level=xbmc.LOGINFO: logs.append((level, msg))
    xbmc.getInfoLabel = lambda key: info_labels.get(key, '')

    def _exec_rpc(raw_payload):
        payload = json.loads(raw_payload)
        if jsonrpc_handler is not None:
            res = jsonrpc_handler(payload['method'], payload.get('params'))
            return json.dumps(res)
        return json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': {}})

    xbmc.executeJSONRPC = _exec_rpc

    xbmcaddon = types.ModuleType('xbmcaddon')

    class FakeAddon:
        def __init__(self, addon_id=''):
            self.addon_id = addon_id

        def getAddonInfo(self, key):
            if key == 'profile':
                return profile_dir
            return ''

        def getSettingBool(self, key):
            return bool(settings_map[key])

        def getSettingInt(self, key):
            return int(settings_map[key])

        def getSettingString(self, key):
            return str(settings_map[key])

    xbmcaddon.Addon = FakeAddon

    xbmcgui = types.ModuleType('xbmcgui')
    xbmcgui.NOTIFICATION_INFO = 'info'

    class FakeDialog:
        def notification(self, heading, message, icon='', duration=0, sound=True):
            notifications.append((heading, message))

    xbmcgui.Dialog = FakeDialog

    xbmcvfs = types.ModuleType('xbmcvfs')
    xbmcvfs.translatePath = lambda path: path

    saved = {}
    for name, mod in (
        ('xbmc', xbmc),
        ('xbmcaddon', xbmcaddon),
        ('xbmcgui', xbmcgui),
        ('xbmcvfs', xbmcvfs),
    ):
        saved[name] = sys.modules.get(name)
        sys.modules[name] = mod

    if 'service' in sys.modules:
        svc_mod = importlib.reload(sys.modules['service'])
    else:
        svc_mod = importlib.import_module('service')

    return svc_mod, saved, logs, notifications


def _restore_kodi_mocks(saved):
    for name, mod in saved.items():
        if mod is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = mod
    sys.modules.pop('service', None)


class TestAutoLangService(unittest.TestCase):
    def test_no_circular_reference_leak_on_shutdown(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            svc_mod, saved, _, _ = _install_kodi_mocks(tmpdir, settings_map={'enabled': True})
            try:
                svc = svc_mod.AutoLangService()
                svc_ref = weakref.ref(svc)
                player_ref = weakref.ref(svc.player)
                resolver_ref = weakref.ref(svc.resolver)

                # Start service in a thread, then abort and join
                t = threading.Thread(target=svc.run)
                t.start()
                time.sleep(0.05)
                svc.trigger_abort()
                t.join(timeout=3.0)
                self.assertFalse(t.is_alive())
                self.assertIsNone(svc.player)
                self.assertIsNone(svc.resolver)

                del svc
                gc.collect()
                self.assertIsNone(svc_ref())
                self.assertIsNone(player_ref())
                self.assertIsNone(resolver_ref())
            finally:
                _restore_kodi_mocks(saved)

    def test_single_worker_cancels_previous_session_on_rapid_zapping(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            calls = []
            applied_event = threading.Event()

            def rpc(method, params):
                calls.append((method, params))
                if method == 'Player.GetActivePlayers':
                    return {'result': [{'playerid': 1, 'type': 'video'}]}
                if method == 'Player.GetProperties':
                    return {
                        'result': {
                            'audiostreams': [
                                {'index': 0, 'language': 'en', 'name': 'English'},
                                {'index': 1, 'language': 'ja', 'name': 'Japanese'},
                            ],
                            'currentaudiostream': {'index': 0, 'language': 'en', 'name': 'English'},
                            'subtitles': [
                                {'index': 0, 'language': 'es-419', 'name': 'Spanish Latin America'},
                            ],
                            'currentsubtitle': {},
                            'subtitleenabled': False,
                        }
                    }
                if method == 'Player.SetSubtitle':
                    applied_event.set()
                    return {'result': 'OK'}
                return {'result': 'OK'}

            settings = {
                'enabled': True,
                'auto_audio': True,
                'auto_subs': True,
                'audio_mode': 'preferred',
                'audio_preferred_languages': 'ja',
                'sub_default_action': 'select',
                'sub_default_languages': 'es-419,en',
                'initial_delay_ms': 100,
                'verify_delay_ms': 0,
                'show_toast': True,
            }
            svc_mod, saved, _, notifications = _install_kodi_mocks(tmpdir, settings_map=settings, jsonrpc_handler=rpc)
            try:
                svc = svc_mod.AutoLangService()
                t = threading.Thread(target=svc.run)
                t.start()
                try:
                    # Trigger two sessions rapidly; first should cancel before applying
                    svc.player.onAVStarted()
                    time.sleep(0.02)
                    svc.player.onAVStarted()
                    self.assertTrue(applied_event.wait(timeout=3.0))
                    time.sleep(0.05)

                    audio_sets = [c for c in calls if c[0] == 'Player.SetAudioStream']
                    sub_sets = [c for c in calls if c[0] == 'Player.SetSubtitle']
                    self.assertEqual(len(audio_sets), 1)
                    self.assertEqual(audio_sets[0][1]['stream'], 1)
                    self.assertEqual(len(sub_sets), 1)
                    self.assertEqual(sub_sets[0][1]['subtitle'], 0)
                    self.assertEqual(len(notifications), 1)
                finally:
                    svc.trigger_abort()
                    t.join(timeout=3.0)
            finally:
                _restore_kodi_mocks(saved)

    def test_playback_stopped_cancels_inflight_selection(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            calls = []

            def rpc(method, params):
                calls.append(method)
                return {'result': []}

            settings = {
                'enabled': True,
                'initial_delay_ms': 2000,
                'verify_delay_ms': 0,
            }
            svc_mod, saved, _, _ = _install_kodi_mocks(tmpdir, settings_map=settings, jsonrpc_handler=rpc)
            try:
                svc = svc_mod.AutoLangService()
                t = threading.Thread(target=svc.run)
                t.start()
                try:
                    svc.player.onAVStarted()
                    time.sleep(0.05)
                    svc.player._playing_video = False
                    svc.player.onPlayBackStopped()
                    time.sleep(0.1)
                    # Should have woken up immediately and not polled RPC
                    self.assertEqual(calls, [])
                finally:
                    svc.trigger_abort()
                    t.join(timeout=3.0)
            finally:
                _restore_kodi_mocks(saved)

    def test_collect_media_ids_library_episode_and_streaming_addon(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            def rpc_episode(method, params):
                if method == 'Player.GetItem':
                    return {
                        'result': {
                            'item': {
                                'id': 'bad_int',
                                'type': 'episode',
                                'tvshowid': 42,
                                'title': 'Pilot',
                                'uniqueid': {'tmdb': '999999'},
                            }
                        }
                    }
                if method == 'VideoLibrary.GetTVShowDetails':
                    return {
                        'result': {
                            'tvshowdetails': {
                                'title': 'Dark',
                                'originaltitle': 'Dark',
                                'year': 2017,
                                'uniqueid': {'tmdb': '70523', 'imdb': 'tt5753856', 'tvdb': '334824'},
                            }
                        }
                    }
                return {'result': {}}

            trakt = {'Window(10000).Property(script.trakt.ids)': json.dumps({'tmdb': '11111', 'imdb': 'tt0000001'})}
            svc_mod, saved, _, _ = _install_kodi_mocks(tmpdir, jsonrpc_handler=rpc_episode, info_labels=trakt)
            try:
                svc = svc_mod.AutoLangService()
                mt, tmdb, imdb, tvdb, title, year = svc._collect_media_ids(player_id=1)
                self.assertEqual((mt, tmdb, imdb, tvdb, title, year), ('tv', '70523', 'tt5753856', '334824', 'Dark', '2017'))
            finally:
                _restore_kodi_mocks(saved)

            # Streaming addon (not in library): reads script.trakt.ids via xbmc.getInfoLabel
            def rpc_stream(method, params):
                if method == 'Player.GetItem':
                    return {'result': {'item': {'type': 'unknown', 'title': 'Stream'}}}
                return {'result': {}}

            svc_mod, saved, _, _ = _install_kodi_mocks(tmpdir, jsonrpc_handler=rpc_stream, info_labels=trakt)
            try:
                svc = svc_mod.AutoLangService()
                mt, tmdb, imdb, tvdb, title, year = svc._collect_media_ids(player_id=1)
                self.assertEqual(tmdb, '11111')
                self.assertEqual(imdb, 'tt0000001')
            finally:
                _restore_kodi_mocks(saved)

    def test_failed_jsonrpc_does_not_report_changed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            def rpc_fail(method, params):
                if method == 'Player.SetAudioStream':
                    return {'error': {'code': -1, 'message': 'failed'}}
                if method == 'Player.SetSubtitle':
                    return {'error': {'code': -1, 'message': 'failed'}}
                return {'result': {}}

            svc_mod, saved, logs, _ = _install_kodi_mocks(tmpdir, jsonrpc_handler=rpc_fail)
            try:
                svc = svc_mod.AutoLangService()
                cancel = threading.Event()
                props = {
                    'audiostreams': [
                        {'index': 0, 'language': 'en', 'name': 'English'},
                        {'index': 1, 'language': 'ja', 'name': 'Japanese'},
                    ],
                    'currentaudiostream': {'index': 0, 'language': 'en', 'name': 'English'},
                    'subtitles': [{'index': 0, 'language': 'en', 'name': 'English'}],
                    'currentsubtitle': {},
                    'subtitleenabled': False,
                }
                _, _, _, changed = svc._apply_once(0, cancel, 1, 'ja', svc._get_config(), initial_props=props)
                self.assertFalse(changed)
                # Warnings should be logged even with debug_log=False
                self.assertTrue(any(level == 2 and 'JSON-RPC' in msg for level, msg in logs))
            finally:
                _restore_kodi_mocks(saved)


if __name__ == '__main__':
    unittest.main()
