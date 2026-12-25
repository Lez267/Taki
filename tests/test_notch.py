import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from taki.notch import ServicioNotch, _notificaciones_dbus
from taki.herramientas import Herramientas


class NotchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / 'notch.json'
        self.ahora = 1000.0
        self.avisos = []
        self._condicion_avisos = threading.Condition()
        self.s = ServicioNotch(self.ruta, self.recibir_aviso, reloj=lambda: self.ahora, iniciar=False)

    def recibir_aviso(self, mensaje):
        with self._condicion_avisos:
            self.avisos.append(mensaje)
            self._condicion_avisos.notify_all()

    def esperar_avisos(self, cantidad):
        with self._condicion_avisos:
            self.assertTrue(self._condicion_avisos.wait_for(lambda: len(self.avisos) >= cantidad, 1))

    def tearDown(self):
        self.s.cerrar()
        self.tmp.cleanup()

    def crear(self, segundos=60, etiqueta='Café'):
        estado = self.s.accion({'accion': 'crear_temporizador', 'segundos': segundos, 'etiqueta': etiqueta})
        return estado['temporizador_id']

    def test_pausar_y_reanudar_preserva_tiempo_y_vence_una_vez(self):
        ident = self.crear()
        self.ahora += 20
        estado = self.s.accion({'accion': 'pausar_temporizador', 'id': ident})
        self.assertEqual(estado['temporizadores'][0]['restante'], 40)
        self.ahora += 200
        self.assertEqual(self.s.estado()['temporizadores'][0]['restante'], 40)
        self.s.accion({'accion': 'reanudar_temporizador', 'id': ident})
        self.ahora += 40
        estado = self.s.estado()
        self.assertEqual(estado['temporizadores'][0]['estado'], 'terminado')
        self.assertEqual(len(estado['avisos']), 1)
        self.esperar_avisos(1)
        self.assertIn('Café', self.avisos[0])
        self.s.estado()
        self.assertEqual(len(self.avisos), 1)

    def test_restaurar_deadline_y_pausa_sin_duplicar_vencimientos(self):
        ident = self.crear(30)
        self.crear(45, 'Pausa')
        self.s.accion({'accion': 'pausar_temporizador', 'id': self.s.estado()['temporizadores'][1]['id']})
        self.s.cerrar()
        self.ahora += 60
        self.s = ServicioNotch(self.ruta, self.recibir_aviso, reloj=lambda: self.ahora, iniciar=False)
        estado = self.s.estado()
        self.assertEqual(estado['temporizadores'][0]['id'], ident)
        self.assertEqual(estado['temporizadores'][0]['estado'], 'terminado')
        self.assertEqual(estado['temporizadores'][1]['restante'], 45)
        self.esperar_avisos(1)
        self.s.cerrar()
        self.s = ServicioNotch(self.ruta, self.recibir_aviso, reloj=lambda: self.ahora, iniciar=False)
        self.s.estado()
        self.assertEqual(len(self.avisos), 1)

    def test_cancelar_no_alerta_y_acciones_invalidas_no_mutan(self):
        ident = self.crear(1)
        self.s.accion({'accion': 'cancelar_temporizador', 'id': ident})
        self.ahora += 100
        self.assertEqual(self.s.estado()['temporizadores'][0]['estado'], 'cancelado')
        self.assertEqual(self.avisos, [])
        for segundos in (0, 86401, True, 'abc', float('nan'), 1.5):
            with self.subTest(segundos=segundos), self.assertRaises(ValueError):
                self.crear(segundos)
        with self.assertRaises(ValueError):
            self.s.accion({'accion': 'desconocida'})
        with self.assertRaises(ValueError):
            self.s.accion({'accion': 'pausar_temporizador', 'id': 'inexistente'})

    def test_opciones_persisten_y_actualizacion_es_atomica(self):
        self.assertEqual(self.s.estado()['opciones'], dict(mostrar_logo=True, mostrar_portada=True, notificaciones_taki=True,
            notificaciones_apps=False, previsualizar=True, privado=False))
        self.s.actualizar({'privado': True, 'mostrar_logo': False, 'mostrar_portada': False})
        with self.assertRaises(ValueError):
            self.s.actualizar({'privado': False, 'mostrar_logo': 'sí'})
        self.assertTrue(self.s.estado()['opciones']['privado'])
        datos = json.loads(self.ruta.read_text())
        self.assertFalse(datos['opciones']['mostrar_logo'])
        self.assertFalse(datos['opciones']['mostrar_portada'])

    def test_bandeja_acotada_multilinea_deshabilitar_y_descartar_local(self):
        self.assertIsNone(self.s.publicar('App', 'Privado', 'Otra app'))
        self.s.actualizar({'notificaciones_apps': True})
        ident = self.s.publicar('Correo', 'línea uno\nlínea dos', 'Correo')
        self.assertEqual(self.s.estado()['avisos'][0]['cuerpo'], 'línea uno\nlínea dos')
        self.s.accion({'accion': 'descartar_aviso', 'id': ident})
        self.assertEqual(self.s.estado()['avisos'], [])
        for i in range(55):
            self.s.publicar(str(i), 'a' * 20000)
        self.assertEqual(len(self.s.estado()['avisos']), 50)
        self.assertLessEqual(len(self.s.estado()['avisos'][0]['cuerpo']), 16384)
        self.s.actualizar({'notificaciones_taki': False})
        self.assertIsNone(self.s.publicar('Silencio', 'Texto'))
        self.s.accion({'accion': 'vaciar_avisos'})
        self.assertEqual(self.s.estado()['avisos'], [])

    def test_callback_roto_no_repite_alarma(self):
        self.s.on_aviso = lambda _: (_ for _ in ()).throw(RuntimeError('cerrado'))
        self.crear(1)
        self.ahora += 2
        registrado = threading.Event()
        with patch('taki.notch._LOG.exception', side_effect=lambda *a: registrado.set()):
            self.assertEqual(len(self.s.estado()['avisos']), 1)
            self.assertTrue(registrado.wait(1))
        self.assertEqual(len(self.s.estado()['avisos']), 1)

    def test_windows_informa_limitacion_real_y_tests_no_inician_monitor(self):
        with patch('taki.notch.platform.system', return_value='Windows'), patch('taki.notch.subprocess.Popen') as abrir:
            with ServicioNotch(self.ruta, iniciar=False) as servicio:
                servicio.actualizar({'notificaciones_apps': True})
                cap = servicio.estado()['capacidades']['notificaciones_apps']
                self.assertFalse(cap['disponible'])
                self.assertIn('identidad', cap['detalle'].lower())
            abrir.assert_not_called()

    def test_herramienta_delega_al_servicio_compartido(self):
        h = object.__new__(Herramientas)
        h.servicio_notch = self.s
        self.assertIn('puesto', h.poner_temporizador(120, 'Té'))
        self.assertEqual(self.s.estado()['temporizadores'][0]['etiqueta'], 'Té')
        self.assertIn('24 horas', h.poner_temporizador(0))

    def test_parser_dbus_respeta_multilinea_comillas_y_no_mezcla_otras_llamadas(self):
        lineas = '''method call time=1 sender=:1 -> destination=org.freedesktop.Notifications member=Notify
   string "Correo"
   uint32 0
   string "icon"
   string "Una \\"cita\\""
   string "Línea 1
Línea 2\\nFin"
   array [
   ]
method call time=2 sender=:1 -> destination=otra member=Otro
   string "Ignorar"
method call time=3 sender=:1 -> destination=org.freedesktop.Notifications member=Notify
   string "Música"
   uint32 0
   string ""
   string "Título"
   string "Cuerpo"
'''.splitlines(keepends=True)
        self.assertEqual(list(_notificaciones_dbus(lineas)), [('Correo', 'Una "cita"', 'Línea 1\nLínea 2\nFin'), ('Música', 'Título', 'Cuerpo')])

    def test_fallo_de_disco_no_crea_temporizador_fantasma_ni_pierde_alarma(self):
        ident = self.crear(1)
        with patch('taki.notch.escribir_json_atomico', side_effect=OSError('sin espacio')):
            with self.assertRaises(OSError):
                self.crear(30)
            self.assertEqual(len(self.s.estado()['temporizadores']), 1)
            self.ahora += 2
            with self.assertRaises(OSError):
                self.s.estado()
            self.assertEqual(self.avisos, [])
        estado = self.s.estado()
        self.assertEqual(estado['temporizadores'][0]['id'], ident)
        self.assertEqual(len(estado['avisos']), 1)
        self.esperar_avisos(1)
        self.assertEqual(len(self.avisos), 1)

    def test_cerrar_preserva_pendientes_y_rechaza_mutaciones(self):
        self.crear(20)
        self.s.cerrar()
        self.s.cerrar()
        self.ahora += 30
        self.assertEqual(self.s.estado()['temporizadores'][0]['estado'], 'activo')
        with self.assertRaises(ValueError):
            self.crear()
        self.assertIsNone(self.s.publicar('Cerrado', 'No se publica'))

    def test_json_corrupto_arranca_con_opciones_seguras(self):
        self.s.cerrar()
        self.ruta.write_text('{malformado')
        self.s = ServicioNotch(self.ruta, iniciar=False)
        self.assertEqual(self.s.estado()['avisos'], [])
        self.assertFalse(self.s.estado()['opciones']['notificaciones_apps'])

    def test_control_por_voz_resuelve_etiqueta_unica_y_evitar_ambiguedad(self):
        h = object.__new__(Herramientas)
        h.servicio_notch = self.s
        ident = self.crear(30, 'Café')
        self.assertIn('Café', h.ver_temporizadores())
        self.assertIn('pausado', h.pausar_temporizador('Café'))
        self.assertEqual(self.s.estado()['temporizadores'][0]['estado'], 'pausado')
        self.assertIn('reanudado', h.reanudar_temporizador(ident))
        self.crear(45, 'Café')
        self.assertIn('varios', h.cancelar_temporizador('Café'))
        self.assertIn('cancelado', h.cancelar_temporizador(ident))
        self.assertIn('cancelado', h.cancelar_temporizador('Café'))
        self.assertIn('No hay', h.ver_temporizadores())
        h.servicio_notch = None
        self.assertIn('no está disponible', h.pausar_temporizador('Café'))

    def test_herramienta_sin_servicio_conserva_temporizador_original(self):
        h = object.__new__(Herramientas)
        h._timers = []
        h.on_aviso = self.avisos.append
        from types import SimpleNamespace
        h.notificador = SimpleNamespace(esta_configurado=lambda: False)
        with patch('taki.herramientas.threading.Timer') as Timer:
            self.assertIn('puesto', h.poner_temporizador(5, 'Respaldo'))
            self.assertEqual(len(h._timers), 1)
            Timer.call_args.args[1]()
        self.assertEqual(self.avisos, ['Atención: terminó tu temporizador de Respaldo.'])

    def test_voz_bloqueada_no_bloquea_estado_ni_otros_vencimientos(self):
        entro = threading.Event()
        liberar = threading.Event()
        devolvio = threading.Event()
        respuestas = []
        def voz(mensaje):
            entro.set()
            liberar.wait()
        self.s.on_aviso = voz
        self.crear(1, 'Primero')
        self.crear(2, 'Segundo')
        self.ahora += 1
        def consultar():
            respuestas.append(self.s.estado())
            devolvio.set()
        consulta = threading.Thread(target=consultar)
        consulta.start()
        try:
            self.assertTrue(entro.wait(1), 'La alarma debe arrancar en el worker')
            self.assertTrue(devolvio.wait(.5), 'estado no puede esperar a la voz')
            self.ahora += 1
            estado = self.s.estado()
            self.assertTrue(all(t['estado'] == 'terminado' for t in estado['temporizadores']))
            self.assertEqual(len(json.loads(self.ruta.read_text())['avisos']), 2)
            cerro = threading.Event()
            cierre = threading.Thread(target=lambda: (self.s.cerrar(), cerro.set()))
            cierre.start()
            self.assertTrue(cerro.wait(.5), 'cerrar no puede esperar indefinidamente a la voz')
            cierre.join(1)
        finally:
            liberar.set()
            consulta.join(1)

    def test_cola_llena_preserva_excedente_y_emite_en_orden_sin_concurrencia(self):
        entro = threading.Event()
        liberar = threading.Event()
        completado = threading.Event()
        voces = []
        hilos = set()
        def voz(mensaje):
            hilos.add(threading.get_ident())
            voces.append(mensaje)
            if len(voces) == 1:
                entro.set()
                liberar.wait()
            if len(voces) == 53:
                completado.set()
        self.s.on_aviso = voz
        self.crear(1, '0')
        self.ahora += 1
        self.s.estado()
        self.assertTrue(entro.wait(1))
        try:
            for i in range(1, 51):
                self.crear(1, str(i))
            self.ahora += 1
            self.s.estado()
            for i in (51, 52):
                self.crear(1, str(i))
            self.ahora += 1
            estado = self.s.estado()
            self.assertTrue(all(t['estado'] == 'terminado' for t in estado['temporizadores']))
            datos = json.loads(self.ruta.read_text())
            self.assertEqual(sum(t.get('aviso_pendiente', False) for t in datos['temporizadores']), 2)
            liberar.set()
            self.assertTrue(completado.wait(2))
            self.assertEqual(len(hilos), 1)
            self.assertEqual(voces, [f'Atención: terminó tu temporizador de {i}.' for i in range(53)])
            self.assertFalse(any(t.get('aviso_pendiente') for t in self.s.estado()['temporizadores']))
        finally:
            liberar.set()

    def test_cerrar_recupera_alarmas_en_cola_sin_repetir_la_que_ya_sono(self):
        entro = threading.Event()
        liberar = threading.Event()
        def voz(mensaje):
            self.recibir_aviso(mensaje)
            entro.set()
            liberar.wait()
        self.s.on_aviso = voz
        self.crear(1, 'Primero')
        self.crear(1, 'Segundo')
        self.ahora += 1
        self.s.estado()
        self.assertTrue(entro.wait(1))
        try:
            self.s.cerrar()
            self.s = ServicioNotch(self.ruta, self.recibir_aviso, reloj=lambda: self.ahora, iniciar=False)
            self.s.estado()
            self.esperar_avisos(2)
            self.assertEqual(self.avisos, ['Atención: terminó tu temporizador de Primero.',
                                        'Atención: terminó tu temporizador de Segundo.'])
        finally:
            liberar.set()
