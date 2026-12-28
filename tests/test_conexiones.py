"""Pruebas de conexiones seguras (Discord / Telegram): secretos solo en keyring, nunca en JSON."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest
from urllib.request import Request, urlopen

from taki.conexiones import ServicioConexiones
from taki.ui import TakiUI


class FakeKeyring:
    __module__ = "keyring.backends.SecretService"

    def __init__(self):
        self.store = {}

    def get_password(self, service, account):
        return self.store.get((service, account))

    def set_password(self, service, account, password):
        self.store[(service, account)] = password

    def delete_password(self, service, account):
        self.store.pop((service, account), None)


class FakeResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, _n=-1):
        return self._raw


class ConexionesTests(unittest.TestCase):
    def test_tokens_solo_en_keyring_y_nunca_en_json_ni_estado(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "conexiones.json"
            kr = FakeKeyring()
            cfg = NS(discord_bot_token="", discord_user_id="", telegram_bot_token="", telegram_chat_id="")
            svc = ServicioConexiones(ruta, cfg=cfg, backend=kr)
            st = svc.actualizar({
                "discord_bot_token": "dc-secret-token-123",
                "discord_user_id": "123456789012345678",
                "telegram_bot_token": "999999:tg-secret-abc",
                "telegram_chat_id": "-1001234567",
            })
            self.assertTrue(st["discord_activo"])
            self.assertTrue(st["telegram_activo"])
            self.assertTrue(st["discord_token_guardado"])
            self.assertTrue(st["telegram_token_guardado"])
            # Los secretos nunca aparecen en estado() ni en conexiones.json
            self.assertNotIn("dc-secret-token-123", json.dumps(st))
            self.assertNotIn("tg-secret-abc", json.dumps(st))
            disk = ruta.read_text(encoding="utf-8")
            self.assertNotIn("dc-secret-token-123", disk)
            self.assertNotIn("tg-secret-abc", disk)
            self.assertEqual(cfg.discord_bot_token, "dc-secret-token-123")
            self.assertEqual(cfg.telegram_bot_token, "999999:tg-secret-abc")

            # Recargar en nueva instancia recupera tokens desde keyring
            cfg2 = NS(discord_bot_token="", discord_user_id="", telegram_bot_token="", telegram_chat_id="")
            svc2 = ServicioConexiones(ruta, cfg=cfg2, backend=kr)
            self.assertEqual(cfg2.discord_bot_token, "dc-secret-token-123")
            self.assertEqual(cfg2.telegram_chat_id, "-1001234567")

            # Borrar token lo quita del keyring y desactiva canal
            st_del = svc2.actualizar({"borrar_discord_token": True})
            self.assertFalse(st_del["discord_token_guardado"])
            self.assertFalse(st_del["discord_activo"])

    def test_valida_ids_y_rechaza_campos_desconocidos(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = ServicioConexiones(Path(tmp) / "conexiones.json", backend=FakeKeyring())
            for bad in (
                {"discord_user_id": "abc"},
                {"telegram_chat_id": "no-num"},
                {"discord_bot_token": "con espacios"},
                {"otro": "x"},
                {"borrar_discord_token": "si"},
            ):
                with self.assertRaises(ValueError):
                    svc.actualizar(bad)

    def test_probar_discord_y_telegram_sin_red_real(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = ServicioConexiones(Path(tmp) / "conexiones.json", backend=FakeKeyring())
            svc.actualizar({
                "discord_bot_token": "dc-tok",
                "discord_user_id": "12345678",
                "telegram_bot_token": "123:tg-tok",
                "telegram_chat_id": "87654321",
            })
            llamadas = []

            def fake_urlopen(req, timeout=6):
                llamadas.append(req.full_url)
                if req.full_url.endswith("/users/@me"):
                    return FakeResponse({"username": "TakiBot"})
                if req.full_url.endswith("/users/@me/channels"):
                    return FakeResponse({"id": "dm-42"})
                if "/channels/dm-42/messages" in req.full_url:
                    return FakeResponse({"id": "msg-1"})
                if req.full_url.endswith("/getMe"):
                    return FakeResponse({"ok": True, "result": {"username": "taki_tg_bot"}})
                if req.full_url.endswith("/sendMessage"):
                    return FakeResponse({"ok": True})
                raise AssertionError(req.full_url)

            r_dc = svc.probar("discord", urlopen=fake_urlopen)
            r_tg = svc.probar("telegram", urlopen=fake_urlopen)
            self.assertTrue(r_dc["ok"])
            self.assertIn("TakiBot", r_dc["mensaje"])
            self.assertTrue(r_tg["ok"])
            self.assertIn("@taki_tg_bot", r_tg["mensaje"])

    def test_endpoints_http_conexiones(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = ServicioConexiones(Path(tmp) / "conexiones.json", backend=FakeKeyring())
            ui = TakiUI(
                meta="test",
                on_texto=lambda _: None,
                on_callar=lambda: None,
                puerto=0,
                get_conexiones=svc.estado,
                on_conexiones=svc.actualizar,
                on_probar_conexiones=lambda canal: {"ok": True, "mensaje": f"OK {canal}"},
            )
            ui.iniciar(False)
            self.addCleanup(ui.cerrar)

            with urlopen(Request(f"{ui.url}/conexiones", headers={"X-Taki-Isla-Token": ui.clave}), timeout=5) as r:
                self.assertFalse(json.loads(r.read())["discord_activo"])

            req = Request(
                f"{ui.url}/conexiones",
                data=json.dumps({"discord_bot_token": "tok-123", "discord_user_id": "123456789"}).encode(),
                headers={"Content-Type": "application/json", "Origin": ui.url, "X-Taki-Isla-Token": ui.clave},
                method="POST",
            )
            with urlopen(req, timeout=5) as r:
                body = json.loads(r.read())
                self.assertTrue(body["discord_activo"])
                self.assertNotIn("tok-123", json.dumps(body))

            req_test = Request(
                f"{ui.url}/conexiones/probar",
                data=json.dumps({"canal": "discord"}).encode(),
                headers={"Content-Type": "application/json", "Origin": ui.url, "X-Taki-Isla-Token": ui.clave},
                method="POST",
            )
            with urlopen(req_test, timeout=5) as r:
                self.assertEqual(json.loads(r.read()), {"ok": True, "mensaje": "OK discord"})


if __name__ == "__main__":
    unittest.main()
