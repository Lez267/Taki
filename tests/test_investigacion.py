"""Pruebas unitarias para lectura segura de enlaces (YouTube/web) e investigación avanzada."""
from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from taki import investigacion, multimedia, permisos


class InvestigacionTests(unittest.TestCase):
    def test_validar_url_publica_bloquea_ssrf_y_esquemas_invalidos(self):
        bloqueadas = [
            "",
            "file:///etc/passwd",
            "ftp://example.com/a",
            "http://localhost:8765/estado",
            "http://127.0.0.1/admin",
            "http://192.168.1.1/router",
            "http://10.0.0.1/secret",
            "http://169.254.169.254/latest/meta-data",
            "http://mi-pc.local/datos",
        ]
        for url in bloqueadas:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    investigacion.validar_url_publica(url)

    def test_validar_url_publica_acepta_dominio_con_ip_publica(self):
        fake_dns = [(2, 1, 6, "", ("142.250.72.142", 443))]
        with patch("taki.investigacion.socket.getaddrinfo", return_value=fake_dns):
            self.assertEqual(
                investigacion.validar_url_publica("https://youtu.be/dQw4w9WgXcQ"),
                "https://youtu.be/dQw4w9WgXcQ",
            )

    def test_validar_url_publica_bloquea_dns_privado(self):
        fake_dns = [(2, 1, 6, "", ("192.168.0.50", 443))]
        with patch("taki.investigacion.socket.getaddrinfo", return_value=fake_dns):
            with self.assertRaises(ValueError):
                investigacion.validar_url_publica("https://interno.ejemplo.com")

    def test_leer_enlace_web_extrae_titulo_y_articulo_sin_scripts(self):
        html_doc = """
        <html>
          <head>
            <title>Título de prueba</title>
            <meta property="og:title" content="Artículo Principal">
            <meta name="description" content="Resumen breve del artículo.">
            <style>body { color: red; }</style>
            <script>console.log("no debe aparecer");</script>
          </head>
          <body>
            <nav>Inicio | Acerca | Contacto</nav>
            <article>
              <h1>Artículo Principal</h1>
              <p>Este es el contenido real del artículo con datos verificados sobre tecnología y ciencia moderna para evaluar la extracción limpia de párrafos completos en Taki.</p>
              <p>Además contiene una segunda línea con información importante que debe conservarse íntegra al resumir o responder.</p>
            </article>
            <footer>Pie de página legal</footer>
          </body>
        </html>
        """
        with (
            patch("taki.investigacion.validar_url_publica", side_effect=lambda u: u),
            patch("taki.investigacion._http_get_text", return_value=(html_doc, "https://ejemplo.org/post")),
        ):
            salida = investigacion.leer_enlace("https://ejemplo.org/post")

        self.assertIn("Artículo Principal", salida)
        self.assertIn("contenido real del artículo", salida)
        self.assertNotIn("no debe aparecer", salida)
        self.assertNotIn("Pie de página legal", salida)

    def test_leer_enlace_youtube_extrae_metadatos_y_subtitulos(self):
        oembed = json.dumps({"title": "KHEA || BZRP Music Sessions #34", "author_name": "Bizarrap"})
        pr = {
            "videoDetails": {
                "title": "KHEA || BZRP Music Sessions #34",
                "author": "Bizarrap",
                "lengthSeconds": "195",
                "shortDescription": "Session oficial grabada en estudio.",
            },
            "captions": {
                "playerCaptionsTracklistRenderer": {
                    "captionTracks": [
                        {"languageCode": "es", "baseUrl": "https://www.youtube.com/api/timedtext?v=abc12345678&lang=es"}
                    ]
                }
            },
        }
        watch_html = f"<html><script>var ytInitialPlayerResponse = {json.dumps(pr)};</script></html>"
        captions_xml = "<transcript><text start='0'>Hola a todos</text><text start='2'>esta es la sesión</text></transcript>"

        def fake_get(url, **kwargs):
            if "oembed" in url:
                return oembed, url
            if "timedtext" in url:
                return captions_xml, url
            return watch_html, url

        with (
            patch("taki.investigacion.validar_url_publica", side_effect=lambda u: u),
            patch("taki.investigacion._http_get_text", side_effect=fake_get),
        ):
            salida = investigacion.leer_enlace("https://youtu.be/abc12345678")

        self.assertIn("KHEA || BZRP Music Sessions #34", salida)
        self.assertIn("Bizarrap", salida)
        self.assertIn("3:15", salida)
        self.assertIn("Session oficial grabada en estudio.", salida)
        self.assertIn("Hola a todos esta es la sesión", salida)

    def test_reproducir_youtube_acepta_url_directa_sin_buscar_en_ddgs(self):
        with (
            patch("taki.multimedia.resolver_video_youtube") as mock_resolver,
            patch("taki.investigacion.obtener_info_youtube", return_value={"titulo": "Pininfarina", "canal": "Rei"}),
            patch("taki.multimedia.abrir_url", return_value=(True, True)) as mock_abrir,
            patch("taki.multimedia.confirmar_reproduccion_youtube", return_value=True),
        ):
            res = multimedia.reproducir_youtube("https://youtu.be/dQw4w9WgXcQ")

        mock_resolver.assert_not_called()
        mock_abrir.assert_called_once()
        self.assertIn("v=dQw4w9WgXcQ", mock_abrir.call_args[0][0])
        self.assertIn("Pininfarina", res)

    def test_investigar_internet_prioriza_google_search_de_gemini(self):
        with patch(
            "taki.investigacion._investigar_con_gemini_google",
            return_value="Investigación (Google Search):\nDato verificado.\n\nFuentes consultadas:\n- Sitio: https://ejemplo.com",
        ) as mock_google:
            res = investigacion.investigar_internet("último álbum de Álvaro Díaz", gemini_api_key="fake-key", gemini_model="gemini-2.5-flash")

        mock_google.assert_called_once()
        self.assertIn("Google Search", res)
        self.assertIn("Dato verificado", res)

    def test_investigar_internet_con_url_delega_a_leer_enlace(self):
        with patch("taki.investigacion.leer_enlace", return_value="Contenido de https://ejemplo.com") as mock_leer:
            res = investigacion.investigar_internet("investiga este enlace https://ejemplo.com/guia")
        mock_leer.assert_called_once_with("https://ejemplo.com/guia")
        self.assertIn("Contenido de", res)

    def test_permisos_incluye_herramientas_lectura_en_solo_lectura(self):
        self.assertIn("leer_enlace", permisos.SOLO_LECTURA)
        self.assertIn("investigar_internet", permisos.SOLO_LECTURA)


if __name__ == "__main__":
    unittest.main()
