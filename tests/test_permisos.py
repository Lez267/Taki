"""Autorización real entre hilos, sin herramientas ni datos del usuario."""
import inspect
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from taki import permisos


class PermisosTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ruta = Path(self.tmp.name) / 'permisos.json'
        self.eventos = []
        self.pendiente = threading.Event()
        self.llamadas = []
        self.hilos = []

    def crear(self, callback=None, timeout=1):
        def evento(tipo, datos):
            self.eventos.append((tipo, datos))
            if tipo == 'permiso':
                self.pendiente.set()
            if callback:
                callback(tipo, datos)
        gestor = permisos.GestorPermisos(self.ruta, evento, timeout)
        self.addCleanup(gestor.cerrar)
        return gestor

    def herramienta(self, nombre='enviar_aviso_celular'):
        def accion(mensaje: str, opciones: dict = None) -> str:
            """Envía el mensaje indicado."""
            self.llamadas.append((mensaje, opciones))
            return 'hecho'
        accion.__name__ = nombre
        return accion

    def iniciar(self, gestor, funcion=None, *args, **kwargs):
        resultados = []
        funcion = funcion or self.herramienta()
        hilo = threading.Thread(target=lambda: resultados.append(gestor.envolver(funcion)(*args, **kwargs)), daemon=True)
        self.hilos.append(hilo)
        hilo.start()
        return hilo, resultados

    def solicitud(self, gestor):
        self.assertTrue(self.pendiente.wait(1), 'No se publicó la solicitud')
        pendientes = gestor.serializar()['pendientes']
        self.assertEqual(len(pendientes), 1)
        return pendientes[0]

    def terminar(self, hilo):
        hilo.join(1)
        self.assertFalse(hilo.is_alive(), 'La aprobación dejó un hilo bloqueado')

    def test_no_ejecuta_hasta_aprobar_argumentos_exactos_y_no_reutiliza_decision(self):
        gestor = self.crear()
        opciones = {'destinos': ['Ana']}
        hilo, resultados = self.iniciar(gestor, None, 'privado', opciones)
        solicitud = self.solicitud(gestor)
        self.assertEqual(self.llamadas, [])
        self.assertEqual(solicitud['argumentos'], {'mensaje': 'privado', 'opciones': {'destinos': ['Ana']}})
        opciones['destinos'].append('Otro')
        solicitud['argumentos']['destinos'] = 'cambio externo'
        self.assertTrue(gestor.decidir(solicitud['id'], True))
        self.assertFalse(gestor.decidir(solicitud['id'], True))
        self.terminar(hilo)
        self.assertEqual(self.llamadas, [('privado', {'destinos': ['Ana']})])
        self.assertEqual(resultados, ['hecho'])
        self.assertEqual(gestor.serializar()['pendientes'], [])
        self.assertIn('ejecutando', [tipo for tipo, _ in self.eventos])

    def test_denegacion_y_timeout_no_ejecutan(self):
        for timeout, decidir in ((1, True), (0.02, False)):
            with self.subTest(timeout=timeout):
                self.pendiente.clear()
                gestor = self.crear(timeout=timeout)
                hilo, resultados = self.iniciar(gestor, None, 'secreto')
                solicitud = self.solicitud(gestor)
                if decidir:
                    self.assertTrue(gestor.decidir(solicitud['id'], False))
                self.terminar(hilo)
                self.assertIn('permiso denegado', resultados[0])
                self.assertFalse(gestor.decidir(solicitud['id'], True))
        self.assertEqual(self.llamadas, [])

    def test_cancelacion_despierta_y_siguiente_turno_no_resucita_solicitudes(self):
        gestor = self.crear()
        hilo, resultados = self.iniciar(gestor, None, 'secreto')
        solicitud = self.solicitud(gestor)
        gestor.cancelar()
        self.assertTrue(gestor.cancelado)
        gestor.iniciar_turno()
        self.assertFalse(gestor.cancelado)
        self.assertFalse(gestor.decidir(solicitud['id'], True))
        self.terminar(hilo)
        self.assertIn('permiso denegado', resultados[0])
        self.assertEqual(self.llamadas, [])
        self.assertEqual(gestor.envolver(self.herramienta('info_sistema'))('ok'), 'hecho')

    def test_cancelacion_entre_aprobacion_y_ejecucion_bloquea_accion(self):
        gestor = None
        def callback(tipo, datos):
            if tipo == 'permiso':
                gestor.decidir(datos['id'], True)
            if tipo == 'ejecutando':
                gestor.cancelar()
        gestor = self.crear(callback)
        resultado = gestor.envolver(self.herramienta())('privado')
        self.assertIn('permiso denegado', resultado)
        self.assertEqual(self.llamadas, [])

    def test_callback_fallido_cierra_permiso_incluso_si_habia_aprobado(self):
        for falla_en in ('permiso', 'ejecutando'):
            with self.subTest(evento=falla_en):
                gestor = None
                def callback(tipo, datos):
                    if tipo == 'permiso':
                        gestor.decidir(datos['id'], True)
                    if tipo == falla_en:
                        raise RuntimeError('UI cerrada')
                gestor = self.crear(callback)
                self.assertIn('permiso denegado', gestor.envolver(self.herramienta())('privado'))
        self.assertEqual(self.llamadas, [])

    def test_decision_sincrona_desde_callback(self):
        gestor = None
        def callback(tipo, datos):
            if tipo == 'permiso':
                gestor.decidir(datos['id'], False)
        gestor = self.crear(callback)
        self.assertIn('permiso denegado', gestor.envolver(self.herramienta())('privado'))
        self.assertEqual(self.llamadas, [])

    def test_consulta_solo_permite_lecturas_predefinidas(self):
        gestor = self.crear()
        gestor.establecer_modo('consulta')
        for nombre in ('info_sistema', 'leer_notas', 'ver_recuerdos', 'consultar_clima', 'ver_eventos_calendario'):
            self.assertEqual(gestor.envolver(self.herramienta(nombre))('ok'), 'hecho')
        for nombre in ('recordar', 'guardar_nota', 'controlar_volumen', 'abrir_aplicacion', 'leer_documento', 'buscar_archivos', 'desconocida'):
            self.assertIn('permiso denegado', gestor.envolver(self.herramienta(nombre))('bloqueado'))
        self.assertEqual(len(self.llamadas), 5)
        self.assertFalse(any(tipo == 'permiso' for tipo, _ in self.eventos))

    def test_supervisado_permite_acciones_cotidianas_y_pide_sensibles(self):
        gestor = self.crear(timeout=0.01)
        for nombre in ('controlar_volumen', 'controlar_musica', 'abrir_aplicacion', 'guardar_nota', 'crear_recordatorio', 'recordar'):
            self.assertEqual(gestor.envolver(self.herramienta(nombre))('ok'), 'hecho')
        for nombre in ('controlar_energia', 'leer_portapapeles', 'escribir_portapapeles', 'leer_documento', 'buscar_archivos', 'controlar_domotica', 'ejecutar_rutina', 'borrar_nota', 'olvidar', 'eliminar_recordatorio', 'crear_evento_calendario', 'desconocida'):
            self.assertIn('permiso denegado', gestor.envolver(self.herramienta(nombre))('privado'))
        self.assertEqual(len(self.llamadas), 6)

    def test_amplio_no_aprueba_pendiente_y_consulta_lo_cancela(self):
        gestor = self.crear()
        hilo, resultados = self.iniciar(gestor, None, 'privado')
        solicitud = self.solicitud(gestor)
        gestor.establecer_modo('amplio')
        self.assertTrue(hilo.is_alive())
        self.assertEqual(self.llamadas, [])
        gestor.establecer_modo('consulta')
        self.terminar(hilo)
        self.assertIn('permiso denegado', resultados[0])
        self.assertFalse(gestor.decidir(solicitud['id'], True))
        gestor.establecer_modo('amplio')
        self.assertEqual(gestor.envolver(self.herramienta())('ok'), 'hecho')

    def test_solo_persiste_modo_sin_argumentos_ni_historial(self):
        gestor = self.crear(timeout=0.01)
        gestor.establecer_modo('amplio')
        gestor.envolver(self.herramienta())('dato privado')
        self.assertEqual(json.loads(self.ruta.read_text()), {'modo': 'amplio'})
        self.assertEqual(self.crear().serializar()['modo'], 'amplio')
        self.assertEqual(self.crear().serializar()['historial'], [])
        for contenido in ('{roto', '{}', '[]', '{"modo":"administrador"}', '{"modo":null}'):
            self.ruta.write_text(contenido)
            self.assertEqual(self.crear().serializar()['modo'], 'supervisado')

    def test_modo_invalido_o_escritura_fallida_no_cambian_politica(self):
        gestor = self.crear()
        with self.assertRaises(ValueError):
            gestor.establecer_modo('administrador')
        with patch('taki.permisos.escribir_json_atomico', side_effect=OSError('disco lleno')):
            with self.assertRaises(OSError):
                gestor.establecer_modo('amplio')
        self.assertEqual(gestor.serializar()['modo'], 'supervisado')

    def test_firma_documentacion_y_anotaciones_se_conservan(self):
        gestor = self.crear()
        funcion = self.herramienta('info_sistema')
        envuelta = gestor.envolver(funcion)
        self.assertEqual(inspect.signature(envuelta), inspect.signature(funcion))
        self.assertEqual(envuelta.__doc__, funcion.__doc__)
        self.assertEqual(envuelta.__annotations__, funcion.__annotations__)
        self.assertIs(envuelta.__wrapped__, funcion)

    def test_historial_acotado_y_cerrar_impide_futuras_ejecuciones(self):
        gestor = self.crear()
        funcion = gestor.envolver(self.herramienta('info_sistema'))
        for n in range(60):
            funcion(str(n))
        self.assertEqual(len(gestor.serializar()['historial']), 50)
        gestor.cerrar()
        gestor.iniciar_turno()
        self.assertTrue(gestor.cancelado)
        self.assertIn('permiso denegado', funcion('no'))
        self.assertEqual(len(self.llamadas), 60)

    def test_sin_callback_solicitud_sensible_se_deniega_y_cerrar_despierta(self):
        gestor = permisos.GestorPermisos(self.ruta, timeout=0.01)
        self.addCleanup(gestor.cerrar)
        self.assertFalse(gestor.solicitar('desconocida', {}))
        gestor = self.crear()
        hilo, resultados = self.iniciar(gestor, None, 'privado')
        self.solicitud(gestor)
        gestor.cerrar()
        self.terminar(hilo)
        self.assertIn('permiso denegado', resultados[0])
        self.assertEqual(self.llamadas, [])


if __name__ == '__main__':
    unittest.main()

class VigenciaTests(unittest.TestCase):
    def test_cancelar_y_nuevo_turno_no_revalidan_autorizacion_visual_anterior(self):
        with tempfile.TemporaryDirectory() as directory:
            manager=permisos.GestorPermisos(Path(directory)/'permisos.json')
            self.addCleanup(manager.cerrar)
            self.assertTrue(hasattr(manager,'version'))
            version=manager.version
            self.assertTrue(manager.vigente(version,'ver_pantalla_o_camara'))
            manager.cancelar();manager.iniciar_turno()
            self.assertFalse(manager.vigente(version,'ver_pantalla_o_camara'))
            manager.establecer_modo('consulta')
            self.assertFalse(manager.vigente(manager.version,'ver_pantalla_o_camara'))
