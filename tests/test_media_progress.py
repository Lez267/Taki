"""Media clock and cover safety regressions; no real media/network dependencies."""
import asyncio
from email.message import Message
import tempfile
from pathlib import Path
import sys
from datetime import datetime, timedelta, timezone
from io import BytesIO
import threading
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from PIL import Image
from taki.reproductores import MonitorMusica, Pista, Reproductores


def png(tamano=(2, 2), color='navy'):
    salida = BytesIO()
    Image.new('RGB', tamano, color).save(salida, 'PNG')
    return salida.getvalue()


class MprisFixture:
    def __init__(self):
        self.commands = []
        self.state = 'Playing'
        self.position = '32.75'
        self.title = 'Una canción'
        self.cover = ''

    def __call__(self, args):
        self.commands.append(args)
        if args == ['playerctl', '-l']:
            return 'firefox\nspotify'
        if args[0] == 'busctl' and args[-1] == 'Rate':
            return 'd 1.25'
        player = args[2]
        field = args[-1]
        if field == 'status': return self.state
        if field == 'position': return self.position if player == 'spotify' else '99'
        return {'xesam:title': self.title, 'xesam:artist': 'Artista',
                'xesam:album': 'Álbum' if player == 'spotify' else '',
                'mpris:length': '180000000', 'mpris:artUrl': self.cover}.get(field, '')


class MediaProgressTests(unittest.TestCase):
    def test_selected_player_position_rate_and_sample_timestamp_are_serialized(self):
        fixture = MprisFixture()
        media = Reproductores(sistema='Linux', ejecutar=fixture)
        with patch('taki.reproductores.time.time', return_value=1000.0), patch('taki.reproductores.shutil.which', return_value='/usr/bin/busctl'):
            pista = media.actual()
        self.assertEqual(pista.reproductor, 'spotify')
        self.assertEqual(pista.serializar()['posicion_seg'], 32.75)
        self.assertEqual(pista.serializar()['observado_en'], 1000.0)
        self.assertEqual(pista.serializar()['velocidad'], 1.25)
        self.assertEqual(pista.duracion_seg, 180)
        rate_commands = [cmd for cmd in fixture.commands if cmd[-1] == 'Rate']
        self.assertEqual([cmd[3] for cmd in rate_commands], ['org.mpris.MediaPlayer2.spotify'])
        self.assertFalse(any(cmd[-1] == 'rate' for cmd in fixture.commands))
        self.assertFalse(any(cmd[2] == 'firefox' and cmd[-1] in ('position', 'rate')
                             for cmd in fixture.commands if len(cmd) > 2))

    def test_mpris_groups_metadata_to_keep_frequent_clock_refresh_inexpensive(self):
        fixture = MprisFixture()
        def run(args):
            if '--format' in args:
                fixture.commands.append(args)
                return '␟'.join(['Una canción', 'Artista', 'Álbum', '180000000', '', 'https://open.spotify.com/track/a'])
            return fixture(args)
        media = Reproductores(sistema='Linux', ejecutar=run)
        pista = media.actual()
        self.assertEqual((pista.titulo, pista.artista, pista.duracion_seg), ('Una canción', 'Artista', 180))
        self.assertEqual(pista.posicion_seg, 32.75)
        self.assertEqual(len([c for c in fixture.commands if 'metadata' in c]), 2)
        self.assertFalse(any(c[-1] in ('xesam:title', 'xesam:artist', 'mpris:length') for c in fixture.commands))

    def test_on_demand_monitor_refreshes_pause_and_seek_on_six_hundred_ms_polls(self):
        class Media:
            reads = 0
            pista = Pista('Canción', 'Artista', 'spotify', 'Playing', posicion_seg=30, observado_en=1000)
            def actual(self, **kwargs):
                self.reads += 1
                return self.pista
        media = Media(); monitor = MonitorMusica(media)
        now = [100.0]
        with patch('time.monotonic', side_effect=lambda: now[0]):
            monitor.consultar(); monitor._thread.join(1)
            self.assertEqual(monitor._pista['posicion_seg'], 30)
            media.pista = Pista('Canción', 'Artista', 'spotify', 'Paused', posicion_seg=31, observado_en=1000.6)
            now[0] = 100.6
            monitor.consultar(); monitor._thread.join(1)
            self.assertEqual((monitor._pista['estado'], monitor._pista['posicion_seg']), ('Paused', 31))
            media.pista = Pista('Canción', 'Artista', 'spotify', 'Playing', posicion_seg=5, observado_en=1001.2)
            now[0] = 101.2
            monitor.consultar(); monitor._thread.join(1)
            self.assertEqual(monitor._pista['posicion_seg'], 5)
            now[0] = 999.0
            self.assertEqual(media.reads, 3)  # Advancing time alone never schedules a read.
        monitor.cerrar()

    def test_pause_and_backward_seek_replace_clock_without_extrapolating(self):
        fixture = MprisFixture()
        media = Reproductores(sistema='Linux', ejecutar=fixture)
        media.actual()
        fixture.state, fixture.position = 'Paused', '8.5'
        pista = media.actual(incluir_pausado=True)
        self.assertEqual((pista.estado, pista.posicion_seg), ('Paused', 8.5))
        self.assertIsNone(media.actual())

    def test_missing_or_invalid_position_does_not_invent_a_clock(self):
        fixture = MprisFixture()
        media = Reproductores(sistema='Linux', ejecutar=fixture)
        for value in ('', 'nan', 'inf', '-1', 'unsupported'):
            fixture.position = value
            with self.subTest(value=value):
                pista = media.actual()
                self.assertIsNone(pista.posicion_seg)
                self.assertIsNone(pista.observado_en)

    def test_monitor_serializes_clock_and_reads_cover_outside_its_lock(self):
        pista = Pista('Canción', 'Artista', 'spotify', 'Paused',
                      posicion_seg=17, observado_en=1234, velocidad=1)
        monitor = None
        class Media:
            def actual(self, **kwargs): return pista
            def portada_local(self):
                self_lock_free = monitor._lock.acquire(blocking=False)
                if self_lock_free: monitor._lock.release()
                if not self_lock_free: raise AssertionError('cover read under monitor lock')
                return None
        monitor = MonitorMusica(Media())
        monitor._leer()
        self.assertEqual(monitor._pista['posicion_seg'], 17)
        self.assertEqual(monitor._pista['observado_en'], 1234)

    def test_windows_timeline_normalizes_start_and_samples_current_position(self):
        class Session:
            source_app_user_model_id = 'Spotify.exe'
            def get_playback_info(self): return NS(playback_status=4, playback_rate=1.5)
            async def try_get_media_properties_async(self):
                return NS(title='Canción', artist='Artista', album_title='Álbum', thumbnail=None)
            def get_timeline_properties(self):
                return NS(start_time=timedelta(seconds=10), end_time=timedelta(seconds=200),
                          position=timedelta(seconds=35),
                          last_updated_time=datetime(2026, 1, 1, tzinfo=timezone.utc))
        with patch('taki.reproductores.time.time', return_value=1767225602.0):
            pista = asyncio.run(Reproductores.leer_windows(NS(get_sessions=lambda: [Session()]), 4))
        self.assertEqual((pista.duracion_seg, pista.posicion_seg, pista.velocidad), (190, 28, 1.5))
        self.assertEqual(pista.observado_en, 1767225602)

    def test_windows_paused_state_and_missing_timeline_are_retained(self):
        class Session:
            source_app_user_model_id = 'Spotify.exe'
            def get_playback_info(self): return NS(playback_status=5)
            async def try_get_media_properties_async(self):
                return NS(title='Canción', artist='Artista', album_title='Álbum')
        pista = asyncio.run(Reproductores.leer_windows(NS(get_sessions=lambda: [Session()]), 5))
        self.assertEqual(pista.estado, 'Paused')
        self.assertIsNone(pista.posicion_seg)
        self.assertIsNone(pista.observado_en)


    def test_windows_paused_timeline_uses_read_timestamp_without_advancing(self):
        class Session:
            source_app_user_model_id = 'Spotify.exe'
            def get_playback_info(self): return NS(playback_status=5, playback_rate=2)
            async def try_get_media_properties_async(self):
                return NS(title='Canción', artist='Artista', album_title='')
            def get_timeline_properties(self):
                return NS(start_time=timedelta(0), end_time=timedelta(seconds=200),
                          position=timedelta(seconds=12),
                          last_updated_time=datetime(2026, 1, 1, tzinfo=timezone.utc))
        with patch('taki.reproductores.time.time', return_value=1767225700.0):
            pista = asyncio.run(Reproductores.leer_windows(NS(get_sessions=lambda: [Session()]), 5))
        self.assertEqual((pista.posicion_seg, pista.observado_en), (12, 1767225700))

    def test_windows_actual_paused_keeps_duration_instead_of_missing_attribute(self):
        class Session:
            source_app_user_model_id = 'Spotify.exe'
            def get_playback_info(self): return NS(playback_status=5)
            async def try_get_media_properties_async(self):
                return NS(title='Canción', artist='Artista', album_title='Álbum', thumbnail=None)
            def get_timeline_properties(self):
                return NS(start_time=timedelta(0), end_time=timedelta(seconds=180),
                          position=timedelta(seconds=10), last_updated_time=None)
        class Manager:
            @staticmethod
            async def request_async(): return NS(get_sessions=lambda: [Session()])
        modules = {'winrt': NS(), 'winrt.windows': NS(), 'winrt.windows.media': NS(),
                   'winrt.windows.media.control': NS(
                       GlobalSystemMediaTransportControlsSessionManager=Manager,
                       GlobalSystemMediaTransportControlsSessionPlaybackStatus=NS(PLAYING=4, PAUSED=5))}
        with patch.dict(sys.modules, modules):
            pista = Reproductores(sistema='Windows').actual(incluir_pausado=True)
        self.assertEqual((pista.estado, pista.duracion_seg, pista.posicion_seg), ('Paused', 180, 10))

    def test_thumbnail_failure_does_not_discard_metadata(self):
        class Session:
            source_app_user_model_id = 'Spotify.exe'
            def get_playback_info(self): return NS(playback_status=4)
            async def try_get_media_properties_async(self):
                return NS(title='Canción', artist='Artista', album_title='', thumbnail=object())
        class Manager:
            @staticmethod
            async def request_async(): return NS(get_sessions=lambda: [Session()])
        async def timeout(_): raise asyncio.TimeoutError()
        modules = {'winrt': NS(), 'winrt.windows': NS(), 'winrt.windows.media': NS(),
                   'winrt.windows.media.control': NS(
                       GlobalSystemMediaTransportControlsSessionManager=Manager,
                       GlobalSystemMediaTransportControlsSessionPlaybackStatus=NS(PLAYING=4, PAUSED=5))}
        with patch.dict(sys.modules, modules), patch.object(Reproductores, '_thumbnail_windows', side_effect=timeout):
            pista = Reproductores(sistema='Windows').actual()
        self.assertEqual(pista.titulo, 'Canción')


class CoverTests(unittest.TestCase):
    def test_trusted_https_image_is_validated_and_returned_from_cache_only(self):
        fixture = MprisFixture(); fixture.cover = 'https://i.scdn.co/image/abc'
        media = Reproductores(sistema='Linux', ejecutar=fixture)
        entered, release = threading.Event(), threading.Event()
        def fetch(url):
            entered.set(); release.wait(2)
            return media._validar_portada(png())
        with patch.object(media, '_descargar_portada', side_effect=fetch):
            media.actual()
            self.assertTrue(entered.wait(1))
            self.assertIsNone(media.portada_local())
            worker = media._portada_thread
            release.set(); worker.join(2)
        cached = media.portada_local()
        self.assertEqual(cached[1], 'image/png')
        self.assertTrue(cached[0].startswith(b'\x89PNG'))

    def test_old_download_cannot_reappear_after_song_changes_without_art(self):
        fixture = MprisFixture(); fixture.cover = 'https://i.scdn.co/image/abc'
        media = Reproductores(sistema='Linux', ejecutar=fixture)
        entered, release = threading.Event(), threading.Event()
        def fetch(url):
            entered.set(); release.wait(2)
            return media._validar_portada(png())
        with patch.object(media, '_descargar_portada', side_effect=fetch):
            media.actual(); self.assertTrue(entered.wait(1))
            fixture.title, fixture.cover = 'Otra canción', ''
            media.actual(); worker = media._portada_thread
            release.set(); worker.join(2)
        self.assertIsNone(media.portada_local())

    def test_overlapping_metadata_read_cannot_restore_old_song_cover(self):
        fixture = MprisFixture(); fixture.cover = 'https://i.scdn.co/image/old'
        entered, release = threading.Event(), threading.Event()
        def run(args):
            if threading.current_thread().name == 'older-reader' and args[-1] == 'position':
                entered.set(); release.wait(2)
                return '12'
            return fixture(args)
        media = Reproductores(sistema='Linux', ejecutar=run)
        with patch.object(media, '_descargar_portada', return_value=media._validar_portada(png())):
            older = threading.Thread(target=media.actual, name='older-reader')
            older.start(); self.assertTrue(entered.wait(1))
            fixture.title, fixture.cover = 'Canción nueva', ''
            media.actual()
            release.set(); older.join(2)
            worker = media._portada_thread
            if worker: worker.join(2)
        self.assertIsNone(media.portada_local())

    def test_monitor_does_not_associate_current_cover_with_an_older_track(self):
        media = Reproductores(sistema='Linux')
        current = Pista('Nueva', 'Artista', 'spotify', 'Playing')
        older = Pista('Anterior', 'Artista', 'spotify', 'Playing')
        with media._media_lock:
            media._seleccionar_portada_locked(current, '', media._validar_portada(png()))
        with patch.object(media, 'actual', return_value=older):
            monitor = MonitorMusica(media); monitor._leer()
        self.assertEqual(monitor._pista['portada_rev'], '')

    def test_remote_urls_reject_lan_credentials_ports_and_suffix_tricks(self):
        media = Reproductores()
        for url in ('http://i.scdn.co/image/a', 'https://127.0.0.1/a',
                    'https://i.scdn.co.evil/a', 'https://i.scdn.co@localhost/a',
                    'https://user@i.scdn.co/a', 'https://i.scdn.co:444/a',
                    'https://localhost/a', 'file:///tmp/a', 'https://i.scdn.co/a#frag'):
            with self.subTest(url=url), patch('urllib.request.OpenerDirector.open') as opened:
                self.assertIsNone(media._descargar_portada(url))
                opened.assert_not_called()

    def test_download_ignores_claimed_mime_and_validates_actual_image_and_size(self):
        media = Reproductores()
        class Response(BytesIO):
            status = 200
            headers = {'Content-Type': 'image/png'}
            def geturl(self): return 'https://i.scdn.co/image/a'
        for raw in (b'<html>not an image</html>', b'x' * (2 * 1024 * 1024 + 1)):
            with self.subTest(size=len(raw)), patch('urllib.request.OpenerDirector.open', return_value=Response(raw)):
                self.assertIsNone(media._descargar_portada('https://i.scdn.co/image/a'))
        with patch('urllib.request.OpenerDirector.open', return_value=Response(png())):
            self.assertEqual(media._descargar_portada('https://i.scdn.co/image/a')[1], 'image/png')

    def test_redirect_handler_does_not_follow_redirect_to_lan(self):
        from urllib.response import addinfourl
        requests = []
        def https_open(handler, request):
            requests.append(request.full_url)
            headers = Message(); headers['Location'] = 'http://127.0.0.1/private'
            response = addinfourl(BytesIO(), headers, request.full_url, 302)
            response.msg = 'Found'
            return response
        with patch('urllib.request.HTTPSHandler.https_open', new=https_open):
            self.assertIsNone(Reproductores._descargar_portada('https://i.scdn.co/image/a'))
        self.assertEqual(requests, ['https://i.scdn.co/image/a'])


    def test_local_images_are_validated_by_content_and_symlinks_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cover.data'
            path.write_bytes(png())
            result = Reproductores._leer_portada_archivo(path.as_uri())
            self.assertEqual(result[1], 'image/png')
            link = Path(directory) / 'link.png'; link.symlink_to(path)
            self.assertIsNone(Reproductores._leer_portada_archivo(link.as_uri()))
            path.write_bytes(b'not a PNG')
            self.assertIsNone(Reproductores._leer_portada_archivo(path.as_uri()))

    def test_windows_thumbnail_has_bounded_read_and_closes_stream(self):
        raw = png()
        class Stream:
            size = len(raw)
            closed = False
            def close(self): self.closed = True
        stream = Stream()
        class Thumbnail:
            async def open_read_async(self): return stream
        class Reader:
            def __init__(self, source): self.source = source
            async def load_async(self, size): return size
            def read_bytes(self, buffer): buffer[:] = raw
            def close(self): self.source.close()
        modules = {'winrt': NS(), 'winrt.windows': NS(), 'winrt.windows.storage': NS(),
                   'winrt.windows.storage.streams': NS(DataReader=Reader)}
        with patch.dict(sys.modules, modules):
            result = asyncio.run(Reproductores._thumbnail_windows(Thumbnail()))
            self.assertEqual(result[1], 'image/png')
            self.assertTrue(stream.closed)
            stream.size = 2 * 1024 * 1024 + 1
            self.assertIsNone(asyncio.run(Reproductores._thumbnail_windows(Thumbnail())))

    def test_api_cover_matching_rejects_wrong_song_by_same_artist(self):
        self.assertEqual(Reproductores._coincidencia_portada('Loca (Remix)', 'KHEA, Duki & Cazzu', 'WACHA', ['KHEA x DUKI', 'KHEA']), 0.0)
        self.assertGreaterEqual(Reproductores._coincidencia_portada('WACHA', 'KHEA', 'WACHA', ['KHEA x DUKI', 'KHEA']), 6.0)
        self.assertGreaterEqual(Reproductores._coincidencia_portada('Pininfarina (Remix)', 'Rei, Neo Pistea & Duki', 'Pininfarina (Remix)', ['Rei, Neo Pistea, DUKI', 'Rei']), 6.0)


class WindowsCoverTests(unittest.TestCase):
    """GSMTC siempre entrega una imagen: en YouTube es el fotograma del video, no la carátula del disco."""

    def setUp(self):
        self.internet = True
        self.media = Reproductores(sistema='Windows', permitir_api_portada=lambda: self.internet)
        self.miniatura = self.media._validar_portada(png((16, 9), 'red'))
        self.caratula = self.media._validar_portada(png((4, 4), 'green'))

    def publicar(self, pista, imagen):
        with self.media._media_lock:
            self.media._seleccionar_portada_locked(pista, '', imagen)
            hilo = self.media._portada_thread
        if hilo:
            hilo.join(2)

    def test_album_cover_replaces_browser_video_thumbnail(self):
        pista = Pista('Canción', 'Artista', 'Chrome', 'Playing')
        entrada, seguir = threading.Event(), threading.Event()
        def buscar(_):
            entrada.set(); seguir.wait(2)
            return self.caratula
        with patch.object(self.media, '_buscar_portada_api', side_effect=buscar) as api:
            with self.media._media_lock:
                self.media._seleccionar_portada_locked(pista, '', self.miniatura)
            self.assertTrue(entrada.wait(1))
            self.assertEqual(self.media.portada_local(), self.miniatura)  # Mientras busca, se ve la miniatura.
            hilo = self.media._portada_thread
            seguir.set(); hilo.join(2)
            self.assertEqual(self.media.portada_local(), self.caratula)
            self.publicar(pista, self.miniatura)  # La siguiente lectura no la vuelve a cambiar.
        self.assertEqual(self.media.portada_local(), self.caratula)
        api.assert_called_once()

    def test_thumbnail_is_kept_when_no_album_cover_is_found(self):
        with patch.object(self.media, '_buscar_portada_api', return_value=None):
            self.publicar(Pista('Canción', 'Artista', 'MSEdge', 'Playing'), self.miniatura)
        self.assertEqual(self.media.portada_local(), self.miniatura)

    def test_square_cover_from_a_music_app_is_not_replaced(self):
        with patch.object(self.media, '_buscar_portada_api') as api:
            self.publicar(Pista('Canción', 'Artista', 'Spotify.exe', 'Playing'), self.caratula)
        self.assertEqual(self.media.portada_local(), self.caratula)
        api.assert_not_called()

    def test_firefox_code_is_searched_with_browser_title_rules(self):
        with patch.object(self.media, '_buscar_portada_api', return_value=self.caratula) as api:
            self.publicar(Pista('Canción (Official Video)', 'Artista', '308046B0AF4A39CB', 'Playing'), self.miniatura)
        self.assertEqual(api.call_args.args[0].reproductor, 'youtube')
        self.assertEqual(self.media.portada_local(), self.caratula)

    def test_no_search_without_internet_permission_and_new_song_starts_clean(self):
        self.internet = False
        with patch.object(self.media, '_buscar_portada_api', return_value=self.caratula) as api:
            self.publicar(Pista('Canción', 'Artista', 'Chrome', 'Playing'), self.miniatura)
            api.assert_not_called()
            self.assertEqual(self.media.portada_local(), self.miniatura)
            self.internet = True
            self.publicar(Pista('Canción', 'Artista', 'Chrome', 'Playing'), self.miniatura)
            self.assertEqual(self.media.portada_local(), self.caratula)
            self.internet = False
            self.publicar(Pista('Otra', 'Artista', 'Chrome', 'Playing'), self.miniatura)
        self.assertEqual(self.media.portada_local(), self.miniatura)


if __name__ == '__main__':
    unittest.main()
