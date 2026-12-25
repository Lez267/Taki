"""El hilo de recordatorios debe sobrevivir a fallos y no perder avisos."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from taki.acciones import comun, proactividad


class RecordatoriosTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ruta = Path(tmp.name) / "recordatorios.json"
        self.valores = {"confirmar_recordatorios": False, "proactivo": False, "celular": True, "modo_no_molestar": False}
        self.c = SimpleNamespace(
            cfg=SimpleNamespace(recordatorios_path=self.ruta), ajustes=SimpleNamespace(activo=self.valores.__getitem__),
            _datos_lock=threading.RLock(), _leer_json_lista=comun._leer_json_lista,
            _guardar_json_lista=comun._guardar_json_lista, modo_no_molestar=False, on_aviso=Mock(),
            notificador=Mock(**{"esta_configurado.return_value": False}), _avisar_proactivo=Mock())
        parche = patch.object(proactividad, "_registrar_fallo")
        self.registro = parche.start()
        self.addCleanup(parche.stop)

    def guardar(self, *mensajes, **extra):
        vencido = (datetime.now() - timedelta(minutes=1)).isoformat()
        self.ruta.write_text(json.dumps([{"id": i, "cuando": vencido, "mensaje": m, **extra} for i, m in enumerate(mensajes)]))

    def guardados(self):
        return [r["mensaje"] for r in json.loads(self.ruta.read_text(encoding="utf-8"))]

    def vueltas(self, n):
        self.c._stop_event = Mock(**{"wait.side_effect": [False] * n + [True]})
        proactividad._loop_recordatorios(self.c)

    def test_un_aviso_fallido_no_detiene_los_demas_y_se_reintenta(self):
        self.guardar("uno", "dos")
        self.c.on_aviso.side_effect = [OSError("disco"), None, None]
        self.vueltas(2)
        self.assertEqual([c.args[0] for c in self.c.on_aviso.call_args_list],
                         ["Recordatorio: uno", "Recordatorio: dos", "Recordatorio: uno"])
        self.assertEqual(self.guardados(), [])

    def test_un_fallo_permanente_deja_de_insistir_sin_borrar(self):
        self.guardar("uno")
        self.c.on_aviso.side_effect = OSError("disco")
        self.vueltas(10)
        self.assertEqual(self.c.on_aviso.call_count, proactividad.MAX_FALLOS_AVISO)
        self.assertEqual(self.guardados(), ["uno"])

    def test_si_no_se_puede_guardar_el_hilo_sigue_y_avisa_despues(self):
        self.guardar("uno")
        real, llamadas = comun._guardar_json_lista, []

        def guardar(*args):
            llamadas.append(1)
            if len(llamadas) == 1:
                raise OSError("disco lleno")
            real(*args)

        self.c._guardar_json_lista = guardar
        self.vueltas(2)
        self.c.on_aviso.assert_called_once_with("Recordatorio: uno")

    def test_no_molestar_aplaza_en_vez_de_borrar(self):
        self.guardar("uno")
        self.valores["modo_no_molestar"] = True
        self.vueltas(2)
        self.c.on_aviso.assert_not_called()
        self.assertEqual(self.guardados(), ["uno"])
        self.valores["modo_no_molestar"] = False
        self.vueltas(1)
        self.c.on_aviso.assert_called_once_with("Recordatorio: uno")
        self.assertEqual(self.guardados(), [])

    def test_no_molestar_sigue_avisando_al_celular(self):
        self.guardar("uno")
        self.valores["modo_no_molestar"] = True
        self.c.notificador.esta_configurado.return_value = True
        with patch.object(proactividad.threading, "Thread") as hilo:
            self.vueltas(1)
        hilo.assert_called_once()
        self.c.on_aviso.assert_not_called()
        self.assertEqual(self.guardados(), [])

    def test_recordatorio_sin_mensaje_no_rompe_el_ciclo(self):
        self.guardar(None, "dos")
        self.vueltas(1)
        self.assertEqual(self.c.on_aviso.call_count, 2)


if __name__ == "__main__":
    unittest.main()
