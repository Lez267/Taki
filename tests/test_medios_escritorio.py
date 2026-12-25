import unittest
from types import SimpleNamespace as N
from unittest.mock import Mock
from urllib.parse import urlsplit
from taki.escritorio import ControlEscritorio

class MediosTests(unittest.TestCase):
    def controller(self,demo=False,yes=True):
        c=object.__new__(ControlEscritorio);c.demo=demo;c.origin=urlsplit('http://127.0.0.1:9000');c.desktop=None
        question=Mock(return_value=1 if yes else 0)
        c.qt=(None,None,N(QMessageBox=N(question=question,StandardButton=N(Yes=1,No=0))),None,N(QWebEnginePermission=N(PermissionType=N(MediaVideoCapture='camera',DesktopVideoCapture='screen'))))
        return c,question
    def permiso(self,origin='http://127.0.0.1:9000',kind='camera'):
        return N(origin=lambda:N(toString=lambda:origin),permissionType=lambda:kind,grant=Mock(),deny=Mock())
    def test_camara_requiere_si_explicito_y_rechaza_demo_otro_origen_y_microfono(self):
        for demo,origin,kind,yes,allowed in [(False,'http://127.0.0.1:9000','camera',True,True),(False,'http://127.0.0.1:9000','camera',False,False),(True,'http://127.0.0.1:9000','camera',True,False),(False,'https://foreign.test','camera',True,False),(False,'http://127.0.0.1:9000','microphone',True,False)]:
            with self.subTest(demo=demo,origin=origin,kind=kind,yes=yes):
                c,q=self.controller(demo,yes);p=self.permiso(origin,kind);c.media_permission(p)
                self.assertEqual(p.grant.called,allowed);self.assertEqual(p.deny.called,not allowed)
    def test_demo_no_ofrece_capturar_pantalla(self):
        c,_=self.controller(True);request=Mock();c.select_media(request);request.cancel.assert_called_once()
