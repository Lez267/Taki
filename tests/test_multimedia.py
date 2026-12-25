import os
import subprocess
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
from taki import multimedia

class MultimediaTests(unittest.TestCase):
    def test_acentos_y_mas_literales_no_se_pierden(self):
        self.assertEqual(multimedia.limpiar_busqueda('  Álvaro   Díaz  '),'Álvaro Díaz')
        self.assertEqual(multimedia.limpiar_busqueda('C++ tutorial'),'C++ tutorial')

    def test_url_de_video_debe_pertenecer_a_youtube(self):
        self.assertEqual(multimedia.id_youtube('https://www.youtube.com/watch?v=abcDEF12345'),'abcDEF12345')
        self.assertEqual(multimedia.id_youtube('https://youtu.be/abcDEF12345?t=10'),'abcDEF12345')
        for url in ('https://youtube.com.evil/watch?v=abcDEF12345','file:///abcDEF12345','https://youtube.com/watch?v=short','https://youtube.com/results?search_query=x'):
            self.assertIsNone(multimedia.id_youtube(url))

    def test_busqueda_selecciona_solo_video_de_youtube(self):
        with patch('ddgs.DDGS') as search:
            search.return_value.videos.return_value=[{'content':'https://example.com/watch?v=abcDEF12345'}, {'content':'https://youtu.be/abcDEF12345','title':'Álvaro Díaz'}]
            self.assertEqual(multimedia.resolver_video_youtube('Álvaro Díaz'),('abcDEF12345','Álvaro Díaz'))

    def test_mpris_no_pulsa_play_en_spotify_u_otro_video(self):
        commands=[]
        def run(cmd,**kwargs):
            commands.append(cmd)
            return NS(stdout='spotify\nfirefox' if cmd[-1]=='-l' else 'https://open.spotify.com/track/not-youtube',returncode=0)
        with patch.object(multimedia.platform,'system',return_value='Linux'),patch.object(multimedia.shutil,'which',return_value='/usr/bin/playerctl'),patch.object(multimedia.subprocess,'run',side_effect=run):
            self.assertFalse(multimedia.confirmar_reproduccion_youtube('abcDEF12345',espera=0.01))
        self.assertFalse(any(cmd[-1]=='play' for cmd in commands))

    def test_mpris_verifica_el_video_y_confirma_playing(self):
        commands=[];statuses=iter(['Paused','Playing'])
        def run(cmd,**kwargs):
            commands.append(cmd)
            result='firefox' if cmd[-1]=='-l' else 'https://youtube.com/watch?v=abcDEF12345' if cmd[-1]=='xesam:url' else next(statuses) if cmd[-1]=='status' else ''
            return NS(stdout=result,returncode=0)
        with patch.object(multimedia.platform,'system',return_value='Linux'),patch.object(multimedia.shutil,'which',return_value='/usr/bin/playerctl'),patch.object(multimedia.subprocess,'run',side_effect=run):
            self.assertTrue(multimedia.confirmar_reproduccion_youtube('abcDEF12345'))
        self.assertIn(['playerctl','--player','firefox','play'],commands)

    def test_cancelacion_no_envia_play(self):
        with patch.object(multimedia.platform,'system',return_value='Linux'),patch.object(multimedia.shutil,'which',return_value='/usr/bin/playerctl'),patch.object(multimedia.subprocess,'run') as run:
            self.assertFalse(multimedia.confirmar_reproduccion_youtube('abcDEF12345',cancelado=lambda:True))
        run.assert_not_called()

    def test_wayland_no_utiliza_herramientas_de_foco_x11(self):
        with patch.object(multimedia.platform,'system',return_value='Linux'),patch.dict(os.environ,{'XDG_SESSION_TYPE':'wayland'}),patch.object(multimedia.subprocess,'run') as run:
            self.assertFalse(multimedia.traer_navegador_al_frente())
        run.assert_not_called()

    def test_correccion_fonetica_musical_y_favoritos(self):
        self.assertEqual(
            multimedia.corregir_fonetica_musical('la visorab de qué hay', quitar_relleno=True),
            'Bizarrap Khea',
        )
        self.assertEqual(
            multimedia.corregir_fonetica_musical('rusoski malibu', quitar_relleno=True),
            'Rusowsky malibu',
        )
        self.assertEqual(
            multimedia.corregir_fonetica_musical('pon la canción de albaro dias reina', quitar_relleno=True),
            'Álvaro Díaz reina',
        )
        self.assertEqual(
            multimedia.corregir_fonetica_musical('Álvaro Díaz'),
            'Álvaro Díaz',
        )
        # Coincidencia difusa contra artistas favoritos del usuario
        self.assertIn(
            'Nsqk',
            multimedia.corregir_fonetica_musical('nsqk', artistas_favoritos='Álvaro Díaz, Nsqk'),
        )
        self.assertIn(
            'Kidd Voodoo',
            multimedia.corregir_fonetica_musical('kid vodo', artistas_favoritos='Kidd Voodoo, Rusowsky'),
        )

    def test_puntuador_youtube_rechaza_videos_raros_y_prefiere_oficial(self):
        candidatos = [
            {
                'id': 'short123456',
                'url': 'https://www.youtube.com/shorts/short123456',
                'title': 'KHEA BZRP #shorts',
                'channel': 'Random Clips',
                'duration_s': 25,
                'views': 500000,
                'verified_artist': False,
                'verified_channel': False,
            },
            {
                'id': 'react123456',
                'url': 'https://www.youtube.com/watch?v=react123456',
                'title': 'REACCIONANDO A KHEA BZRP Music Sessions #34',
                'channel': 'Streamer',
                'duration_s': 690,
                'views': 3800000,
                'verified_artist': False,
                'verified_channel': True,
            },
            {
                'id': 'slowd123456',
                'url': 'https://www.youtube.com/watch?v=slowd123456',
                'title': 'KHEA BZRP Music Sessions #34 (Slowed + Reverb) 1 hora',
                'channel': 'Aesthetic Edits',
                'duration_s': 3600,
                'views': 900000,
                'verified_artist': False,
                'verified_channel': False,
            },
            {
                'id': 'QAf-SvxZIx0',
                'url': 'https://www.youtube.com/watch?v=QAf-SvxZIx0',
                'title': 'KHEA || BZRP Music Sessions #34/66',
                'channel': 'Bizarrap',
                'duration_s': 206,
                'views': 140000000,
                'verified_artist': True,
                'verified_channel': False,
            },
        ]
        catalogo = {'artista': 'Bizarrap', 'titulo': 'KHEA: Bzrp Music Sessions, Vol. 34/66'}
        mejor = max(
            candidatos,
            key=lambda c: multimedia.puntuar_candidato_youtube(c, 'Bizarrap Khea', catalogo_top=catalogo, es_musica=True),
        )
        self.assertEqual(mejor['id'], 'QAf-SvxZIx0')

    def test_puntuador_youtube_respeta_karaoke_cuando_se_pide(self):
        oficial = {
            'id': 'fJ9rUzIMcZQ',
            'url': 'https://www.youtube.com/watch?v=fJ9rUzIMcZQ',
            'title': 'Queen - Bohemian Rhapsody (Official Video)',
            'channel': 'Queen Official',
            'duration_s': 359,
            'views': 1800000000,
            'verified_artist': True,
            'verified_channel': False,
        }
        karaoke = {
            'id': 'watimPzF6JY',
            'url': 'https://www.youtube.com/watch?v=watimPzF6JY',
            'title': 'Queen - Bohemian Rhapsody (Karaoke Version)',
            'channel': 'Sing King',
            'duration_s': 355,
            'views': 12000000,
            'verified_artist': False,
            'verified_channel': True,
        }
        s_of = multimedia.puntuar_candidato_youtube(oficial, 'bohemian rhapsody karaoke', es_musica=True)
        s_ka = multimedia.puntuar_candidato_youtube(karaoke, 'bohemian rhapsody karaoke', es_musica=True)
        self.assertGreater(s_ka, s_of)

    def test_catalogo_musical_filtra_basura_y_prioriza_favoritos(self):
        deezer_mock = [
            {'titulo': 'Reina Pepiada (Karaoke Version)', 'artista': 'Backing Tracks', 'album': 'Karaoke Hits', 'anio': '', 'duracion_s': 240, 'rank': 500000, 'fuente': 'deezer'},
            {'titulo': 'Reina Pepiada', 'artista': 'Alvaro Díaz', 'album': 'Diaz Antes', 'anio': '', 'duracion_s': 242, 'rank': 460000, 'fuente': 'deezer'},
            {'titulo': 'Reina', 'artista': 'Otro Artista', 'album': 'Otro', 'anio': '', 'duracion_s': 200, 'rank': 120000, 'fuente': 'deezer'},
        ]
        with patch.object(multimedia, '_buscar_deezer', return_value=deezer_mock), patch.object(multimedia, '_buscar_itunes', return_value=[]):
            res = multimedia.buscar_catalogo_musical('albaro dias reina', artistas_favoritos='Álvaro Díaz')
        self.assertTrue(res)
        self.assertEqual(res[0]['artista'], 'Alvaro Díaz')
        self.assertEqual(res[0]['titulo'], 'Reina Pepiada')
        self.assertTrue(all('Karaoke' not in p['titulo'] for p in res))

    def test_resolver_youtube_usa_fallback_youtube_publico_si_ddgs_vacio(self):
        yt_cands = [
            {
                'id': 'Zn37zIBGv5M',
                'url': 'https://www.youtube.com/watch?v=Zn37zIBGv5M',
                'title': 'Álvaro Díaz - Reina Pepiada (Official Video)',
                'channel': 'Álvaro Díaz',
                'duration_s': 245,
                'views': 25000000,
                'verified_artist': True,
                'verified_channel': False,
            }
        ]
        with patch.object(multimedia, 'buscar_catalogo_musical', return_value=[{'artista': 'Álvaro Díaz', 'titulo': 'Reina Pepiada', 'score': 95.0}]), \
             patch.object(multimedia, '_buscar_videos_ddgs', return_value=[]), \
             patch.object(multimedia, '_buscar_videos_youtube_publico', return_value=yt_cands):
            res = multimedia.resolver_video_youtube('albaro dias reina', artistas_favoritos='Álvaro Díaz')
        self.assertEqual(res, ('Zn37zIBGv5M', 'Álvaro Díaz - Reina Pepiada (Official Video)'))

    def test_herramienta_buscar_cancion_en_permisos_y_prompt_whisper(self):
        from taki import permisos
        from taki.oido import Oido
        self.assertIn('buscar_cancion', permisos.SOLO_LECTURA)
        oido = object.__new__(Oido)
        oido.nombre_asistente = 'Taki'
        oido.contexto_musical = 'Álvaro Díaz, Rusowsky'
        prompt = oido._construir_prompt()
        self.assertIn('Taki', prompt)
        self.assertIn('español', prompt)
        self.assertNotIn('Bizarrap', prompt)
        self.assertNotIn('Spotify', prompt)
        self.assertNotIn('Álvaro Díaz', prompt)

    def test_controlar_musica_acepta_alias_y_verifica_reproduccion_con_fallback(self):
        from types import SimpleNamespace
        from taki.acciones import musica

        llamadas = []
        estados = iter(['Paused', 'Paused', 'Playing'])

        def fake_run(cmd, **kwargs):
            llamadas.append(cmd)
            if cmd == ['playerctl', '-l']:
                return SimpleNamespace(returncode=0, stdout='firefox.instance_1_112\n')
            if cmd == ['playerctl', '--player', 'firefox.instance_1_112', 'status']:
                return SimpleNamespace(returncode=0, stdout=next(estados) + '\n')
            return SimpleNamespace(returncode=0, stdout='')

        musica._ULTIMO_PLAYER_ACTIVO = ''
        with patch.object(musica, 'ES_WINDOWS', False), \
             patch.object(musica.shutil, 'which', return_value='/usr/bin/playerctl'), \
             patch.object(musica.time, 'sleep'), \
             patch.object(musica.subprocess, 'run', side_effect=fake_run):
            out = musica.controlar_musica(None, 'play')

        self.assertIn('reproducir', out)
        self.assertIn(['playerctl', '--player', 'firefox.instance_1_112', 'play'], llamadas)
        self.assertIn(['playerctl', '--player', 'firefox.instance_1_112', 'play-pause'], llamadas)

        # Si sigue en pausa tras reintento, informa honestamente en lugar de decir Listo
        def fake_still_paused(cmd, **kwargs):
            if cmd == ['playerctl', '-l']:
                return SimpleNamespace(returncode=0, stdout='firefox.instance_1_112\n')
            if cmd[-1] == 'status':
                return SimpleNamespace(returncode=0, stdout='Paused\n')
            return SimpleNamespace(returncode=0, stdout='')

        with patch.object(musica, 'ES_WINDOWS', False), \
             patch.object(musica.shutil, 'which', return_value='/usr/bin/playerctl'), \
             patch.object(musica.time, 'sleep'), \
             patch.object(musica.subprocess, 'run', side_effect=fake_still_paused):
            out_fail = musica.controlar_musica(None, 'reanudar')

        self.assertIn('siguió en pausa', out_fail)

    def test_controlar_musica_prioriza_reproductor_activo_sobre_chromium_pausado(self):
        from types import SimpleNamespace
        from taki.acciones import musica

        llamadas = []
        estado_players = {
            'chromium.instance324877': 'Paused',
            'firefox.instance_1_112': 'Playing',
        }

        def fake_run(cmd, **kwargs):
            llamadas.append(cmd)
            if cmd == ['playerctl', '-l']:
                return SimpleNamespace(returncode=0, stdout='chromium.instance324877\nfirefox.instance_1_112\n')
            if len(cmd) == 4 and cmd[1] == '--player' and cmd[3] == 'status':
                return SimpleNamespace(returncode=0, stdout=estado_players[cmd[2]] + '\n')
            if len(cmd) == 4 and cmd[1] == '--player' and cmd[3] == 'pause':
                estado_players[cmd[2]] = 'Paused'
                return SimpleNamespace(returncode=0, stdout='')
            if len(cmd) == 4 and cmd[1] == '--player' and cmd[3] == 'play':
                estado_players[cmd[2]] = 'Playing'
                return SimpleNamespace(returncode=0, stdout='')
            return SimpleNamespace(returncode=0, stdout='')

        musica._ULTIMO_PLAYER_ACTIVO = ''
        with patch.object(musica, 'ES_WINDOWS', False), \
             patch.object(musica.shutil, 'which', return_value='/usr/bin/playerctl'), \
             patch.object(musica.time, 'sleep'), \
             patch.object(musica.subprocess, 'run', side_effect=fake_run):
            out_pause = musica.controlar_musica(None, 'pausar')
            self.assertIn('pausar', out_pause)
            self.assertEqual(estado_players['firefox.instance_1_112'], 'Paused')
            self.assertNotIn(['playerctl', '--player', 'chromium.instance324877', 'pause'], llamadas)

            # Al reanudar inmediatamente, vuelve a Firefox y no a Chromium
            out_play = musica.controlar_musica(None, 'reproducir')
            self.assertIn('reproducir', out_play)
            self.assertEqual(estado_players['firefox.instance_1_112'], 'Playing')
            self.assertEqual(estado_players['chromium.instance324877'], 'Paused')

        # Si el navegador está abierto pero bloquea 'next' (video suelto sin playlist), da aviso claro
        def fake_no_next(cmd, **kwargs):
            if cmd == ['playerctl', '-l']:
                return SimpleNamespace(returncode=0, stdout='chromium.instance324877\n')
            if cmd[-1] == 'status':
                return SimpleNamespace(returncode=0, stdout='Stopped\n')
            return SimpleNamespace(returncode=1, stdout='', stderr='No player could handle this command')

        musica._ULTIMO_PLAYER_ACTIVO = ''
        with patch.object(musica, 'ES_WINDOWS', False), \
             patch.object(musica.shutil, 'which', return_value='/usr/bin/playerctl'), \
             patch.object(musica.subprocess, 'run', side_effect=fake_no_next):
            out_next = musica.controlar_musica(None, 'siguiente')
        self.assertIn('playlist', out_next.lower())
        self.assertIn('taki yt', out_next.lower())
