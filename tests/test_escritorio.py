import sys, unittest
from unittest.mock import patch
from taki.isla import child_command

class EscritorioTests(unittest.TestCase):
    def test_ejecutable_empaquetado_inicia_motor_sin_pedir_python(self):
        with patch.object(sys,'frozen',True,create=True):
            command=child_command(9527,['--unificado'])
        self.assertEqual(command,[sys.executable,'--engine','--ui','--sin-ventana','--puerto','9527','--unificado'])
    def test_segunda_instancia_solo_acepta_comandos_de_vista(self):
        from taki.escritorio import validar_activacion
        self.assertEqual(validar_activacion(b'{"vista":"ambos"}'),{'vista':'ambos'})
        for data in [b'{"comando":"rm"}',b'{"vista":"otro"}',b'[]',b'x'*5000]:
            with self.assertRaises(ValueError):validar_activacion(data)
