"""Pruebas de los controladores de aplicación en taki/controladores/.

Comprueba cambios reales de estado (persistencia atómica, cfg, estado_rt, oído,
cerebro, SSE y almacén seguro) y manejo de errores usando dobles únicamente para
proveedores/recursos externos (oido, cerebro, reconexión y red).
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest

from taki.ajustes import Ajustes
from taki.apariencia import Apariencia
from taki.app import aplicar_configuracion_ia as app_aplicar_configuracion_ia
from taki.conexiones import ServicioConexiones
from taki.controladores import (
    aplicar_ajustes,
    aplicar_apariencia,
    aplicar_conexiones,
    aplicar_configuracion_ia,
    aplicar_escritorio,
    aplicar_perfil,
    obtener_estado_ia,
    probar_conexion,
)
from taki.escritorio_config import PreferenciasEscritorio
from taki.personalizacion import PerfilPersonal


class _LockSpy:
    def __init__(self):
        self._lock = threading.RLock()
        self.entradas = 0

    def __enter__(self):
        self.entradas += 1
        self._lock.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self._lock.release()
        return False


class _OidoStub:
    def __init__(self, ocupado: bool = False):
        self.ocupado = ocupado
        self.configuraciones: list[dict] = []
        self.cancelaciones = 0

    def configurar_microfono(self, **kwargs):
        self.configuraciones.append(kwargs)

    def cancelar(self):
        self.cancelaciones += 1


class _CerebroStub:
    def __init__(self):
        self.recargas = 0
        self.reinicios = 0

    def recargar_herramientas(self):
        self.recargas += 1

    def reiniciar(self):
        self.reinicios += 1


class _UiStub:
    def __init__(self, estado: str = "esperando"):
        self._estado = {"estado": estado}
        self.publicaciones: list[tuple[str, dict]] = []

    def publicar(self, estado: str, **extra):
        self._estado["estado"] = estado
        self.publicaciones.append((estado, extra))


class _KeyringMemoria:
    __module__ = "keyring.backends.SecretService"

    def __init__(self):
        self.datos: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, key: str):
        return self.datos.get((service, key))

    def set_password(self, service: str, key: str, value: str):
        self.datos[(service, key)] = value

    def delete_password(self, service: str, key: str):
        self.datos.pop((service, key), None)


class ControladoresConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_aplicar_perfil_persiste_y_sincroniza_cfg_oido_y_cerebro(self):
        perfil = PerfilPersonal(self.dir / "personalizacion.json")
        cfg = SimpleNamespace(
            user_name="",
            nombre_asistente="Taki",
            wake_word="taki",
            trato_usuario="neutro",
            tono="natural",
            respuestas_acciones="completo",
            gustos_musicales="",
            intereses="",
            saludo_inicio="",
            saludar_inicio=True,
        )
        oido = _OidoStub()
        cerebro = _CerebroStub()
        lock = _LockSpy()

        res = aplicar_perfil(
            {
                "nombre_usuario": "Alex",
                "nombre_asistente": "Taki",
                "trato_usuario": "masculino",
                "tono": "cercano",
                "respuestas_acciones": "breve",
                "gustos_musicales": "indie y synthwave",
                "intereses": "arquitectura",
                "saludo_inicio": "Hola Alex.",
                "saludar_inicio": False,
            },
            perfil,
            cfg,
            cerebro,
            lock=lock,
            get_oido=lambda: oido,
        )

        self.assertEqual(res["nombre_usuario"], "Alex")
        self.assertEqual(cfg.user_name, "Alex")
        self.assertEqual(cfg.wake_word, "taki")
        self.assertEqual(cfg.respuestas_acciones, "breve")
        self.assertFalse(cfg.saludar_inicio)
        self.assertEqual(lock.entradas, 1)
        self.assertEqual(cerebro.recargas, 1)
        self.assertEqual(
            oido.configuraciones,
            [{"contexto_musical": "indie y synthwave", "nombre_asistente": "Taki"}],
        )
        self.assertTrue((self.dir / "personalizacion.json").is_file())

    def test_aplicar_perfil_error_validacion_no_toca_runtime(self):
        perfil = PerfilPersonal(self.dir / "personalizacion.json")
        cfg = SimpleNamespace(user_name="Original", nombre_asistente="Taki", wake_word="taki")
        oido = _OidoStub()
        cerebro = _CerebroStub()

        with self.assertRaises(ValueError):
            aplicar_perfil({"trato_usuario": "invalido"}, perfil, cfg, cerebro, get_oido=lambda: oido)

        self.assertEqual(cfg.user_name, "Original")
        self.assertEqual(oido.configuraciones, [])
        self.assertEqual(cerebro.recargas, 0)

    def test_aplicar_apariencia_persiste_y_publica_sse_conservando_estado_activo(self):
        apariencia = Apariencia(self.dir / "apariencia.json")
        ui = _UiStub(estado="musica")

        res = aplicar_apariencia(
            {"estilo": "astryx", "tema": "dark", "transicion_texto": False},
            apariencia,
            get_ui=lambda: ui,
        )

        self.assertEqual(res["estilo"], "astryx")
        self.assertFalse(res["transicion_texto"])
        self.assertEqual(len(ui.publicaciones), 1)
        estado_pub, extra = ui.publicaciones[0]
        self.assertEqual(estado_pub, "musica")
        self.assertEqual(extra["apariencia"]["estilo"], "astryx")

        with self.assertRaises(ValueError):
            aplicar_apariencia({"estilo": "invalido"}, apariencia, get_ui=lambda: ui)
        self.assertEqual(len(ui.publicaciones), 1)

    def test_aplicar_escritorio_sincroniza_activacion_atenuacion_y_microfono(self):
        escritorio = PreferenciasEscritorio(self.dir / "escritorio.json")
        ajustes = Ajustes(self.dir / "ajustes.json")
        estado_rt = {"microfono_apagado": False, "atenuacion_escucha": 20, "confirmacion_rapida": "sonido"}
        oido = _OidoStub(ocupado=False)
        cancelaciones = []
        despertares = []

        # 1. Cambiar activación de 'atajo' (default) -> 'apagado', atenuación y confirmación rápida
        res = aplicar_escritorio(
            {"activacion": "apagado", "atenuacion_escucha": 45, "confirmacion_rapida": "voz"},
            escritorio,
            ajustes,
            estado_rt,
            get_oido=lambda: oido,
            on_cancelar=lambda: cancelaciones.append(1),
            on_despertar=lambda: despertares.append(1),
        )
        self.assertEqual(res["activacion"], "apagado")
        self.assertTrue(estado_rt["microfono_apagado"])
        self.assertTrue(ajustes.activo("solo_atajo"))
        self.assertEqual(estado_rt["atenuacion_escucha"], 45)
        self.assertEqual(estado_rt["confirmacion_rapida"], "voz")
        self.assertEqual(len(cancelaciones), 1)
        self.assertEqual(len(despertares), 1)

        # 2. Cambiar micrófono en espera pasiva -> reconfigura y reabre stream
        aplicar_escritorio(
            {"microfono": "USB Mic", "cancelacion_eco": True},
            escritorio,
            ajustes,
            estado_rt,
            get_oido=lambda: oido,
            on_despertar=lambda: despertares.append(1),
        )
        self.assertEqual(len(oido.configuraciones), 1)
        self.assertEqual(oido.configuraciones[0]["dispositivo"], "USB Mic")
        self.assertTrue(oido.configuraciones[0]["cancelacion_eco"])
        self.assertEqual(oido.cancelaciones, 1)
        self.assertEqual(len(despertares), 2)

        # 3. Si el oído está ocupado grabando, configura sin cancelar el turno en curso
        oido.ocupado = True
        aplicar_escritorio(
            {"microfono": "Otro Mic"},
            escritorio,
            ajustes,
            estado_rt,
            get_oido=lambda: oido,
            on_despertar=lambda: despertares.append(1),
        )
        self.assertEqual(len(oido.configuraciones), 2)
        self.assertEqual(oido.cancelaciones, 1)

        # 4. Dato inválido no modifica estado_rt
        with self.assertRaises(ValueError):
            aplicar_escritorio({"vista": "desconocida"}, escritorio, ajustes, estado_rt)
        self.assertEqual(estado_rt["atenuacion_escucha"], 45)

    def test_aplicar_ajustes_sincroniza_solo_atajo_no_molestar_y_cerebro(self):
        ajustes = Ajustes(self.dir / "ajustes.json")
        escritorio = PreferenciasEscritorio(self.dir / "escritorio.json")
        herramientas = SimpleNamespace(modo_no_molestar=False)
        cerebro = _CerebroStub()
        oido = _OidoStub()
        estado_rt = {"microfono_apagado": True}
        lock = _LockSpy()
        despertares = []

        res = aplicar_ajustes(
            {"solo_atajo": False, "modo_no_molestar": True},
            ajustes,
            escritorio,
            herramientas,
            cerebro,
            estado_rt,
            lock=lock,
            get_oido=lambda: oido,
            on_despertar=lambda: despertares.append(1),
        )

        self.assertFalse(res["valores"]["solo_atajo"])
        self.assertFalse(estado_rt["microfono_apagado"])
        self.assertEqual(escritorio.serializar()["activacion"], "voz")
        self.assertTrue(herramientas.modo_no_molestar)
        self.assertEqual(oido.cancelaciones, 1)
        self.assertEqual(len(despertares), 1)
        self.assertEqual(cerebro.recargas, 1)
        self.assertEqual(lock.entradas, 1)

        # Valor no booleano propaga ValueError sin volver a recargar cerebro ni mutar escritorio
        with self.assertRaises(ValueError):
            aplicar_ajustes(
                {"internet": "no-booleano"},
                ajustes,
                escritorio,
                herramientas,
                cerebro,
                estado_rt,
                lock=lock,
            )
        self.assertEqual(cerebro.recargas, 1)
        self.assertEqual(escritorio.serializar()["activacion"], "voz")

    def test_aplicar_conexiones_y_probar_conexion_protegen_tokens_y_respetan_internet(self):
        cfg = SimpleNamespace(
            discord_token="",
            discord_user_id="",
            telegram_bot_token="",
            telegram_chat_id="",
        )
        kr = _KeyringMemoria()
        servicio = ServicioConexiones(self.dir / "conexiones.json", cfg=cfg, backend=kr)
        ajustes = Ajustes(self.dir / "ajustes.json")
        herramientas = SimpleNamespace(notificador=SimpleNamespace(_discord_dm_channel_id="dm-viejo"))
        reconexiones = []

        estado = aplicar_conexiones(
            {"discord_bot_token": "fake-discord-secret-987654", "discord_user_id": "123456789012345678"},
            servicio,
            herramientas=herramientas,
            get_reconectar=lambda: (lambda: reconexiones.append("ok")),
        )

        self.assertTrue(estado["discord_token_guardado"])
        self.assertNotIn("fake-discord-secret", json.dumps(estado))
        self.assertNotIn("fake-discord-secret", (self.dir / "conexiones.json").read_text(encoding="utf-8"))
        self.assertIsNone(herramientas.notificador._discord_dm_channel_id)
        self.assertEqual(reconexiones, ["ok"])

        # Un error en reconectar() no debe romper el guardado ya persistido
        herramientas.notificador._discord_dm_channel_id = "dm-2"
        def _fallar_reconectar():
            raise RuntimeError("bot temporalmente caído")

        estado2 = aplicar_conexiones(
            {"discord_user_id": "987654321098765432"},
            servicio,
            herramientas=herramientas,
            get_reconectar=lambda: _fallar_reconectar,
        )
        self.assertEqual(estado2["discord_user_id"], "987654321098765432")
        self.assertIsNone(herramientas.notificador._discord_dm_channel_id)

        # Error de validación no limpia caché de DM ni reconecta
        herramientas.notificador._discord_dm_channel_id = "dm-intacto"
        with self.assertRaises(ValueError):
            aplicar_conexiones(
                {"discord_user_id": "no-es-numero"},
                servicio,
                herramientas=herramientas,
                get_reconectar=lambda: (lambda: reconexiones.append("no-debe-correr")),
            )
        self.assertEqual(herramientas.notificador._discord_dm_channel_id, "dm-intacto")
        self.assertEqual(reconexiones, ["ok"])

        # probar_conexion bloquea cuando internet está apagado en Ajustes
        ajustes.actualizar({"internet": False})
        llamadas_probar = []
        servicio.probar = lambda canal: (llamadas_probar.append(canal), {"ok": True, "mensaje": "ok"})[1]
        bloqueado = probar_conexion("discord", servicio, ajustes)
        self.assertFalse(bloqueado["ok"])
        self.assertEqual(llamadas_probar, [])

        # Cuando internet está activo, delega al servicio
        ajustes.actualizar({"internet": True})
        ok = probar_conexion("discord", servicio, ajustes)
        self.assertTrue(ok["ok"])
        self.assertEqual(llamadas_probar, ["discord"])

    def test_reexport_ia_y_estado_sin_secretos(self):
        self.assertIs(app_aplicar_configuracion_ia, aplicar_configuracion_ia)
        cfg = SimpleNamespace(
            ai_provider="gemini",
            gemini_model="gemini-3.5-flash-lite",
            gemini_api_key="secreto-super-privado",
            ollama_model="qwen2.5:7b",
            ollama_url="http://localhost:11434",
        )
        alm = SimpleNamespace(disponible=lambda: True, leer=lambda: "secreto-super-privado")
        estado = obtener_estado_ia(cfg, almacen=alm)
        self.assertTrue(estado["gemini_clave_guardada"])
        self.assertNotIn("secreto-super-privado", json.dumps(estado))


if __name__ == "__main__":
    unittest.main()
