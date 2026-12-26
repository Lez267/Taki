"""La isla no debe ampliarse al pellizcar el touchpad ni con Ctrl + rueda; usa exclusivamente la demo."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taki.isla import DemoServer, desktop_modules, run_desktop

ESTADO = ("JSON.stringify({escala: visualViewport.scale, ancho: innerWidth, "
          "conCtrl: window.__ctrl || 0, normales: window.__normal || 0})")
CONTAR = ("addEventListener('wheel', e => { if (e.ctrlKey) window.__ctrl = (window.__ctrl || 0) + 1; "
          "else window.__normal = (window.__normal || 0) + 1; }, {capture: true, passive: true})")


def main():
    qt = desktop_modules()
    Core, Gui, Widgets = qt[:3]
    app = Widgets.QApplication([])
    estados, zoom, fallos = {}, {}, []

    def isla():
        return next(w for w in app.topLevelWidgets() if w.windowTitle() == 'Taki · Isla')

    def leer(nombre):
        ventana = isla()
        zoom[nombre] = ventana.web.zoomFactor()
        ventana.page.runJavaScript(ESTADO, lambda valor: estados.__setitem__(nombre, json.loads(valor)))

    def enviar(evento):
        web = isla().web
        app.sendEvent(web.focusProxy() or web, evento)

    def rueda(modificador):
        web = isla().web
        punto = Core.QPointF(web.width() / 2, 40)
        for _ in range(4):
            enviar(Gui.QWheelEvent(punto, Core.QPointF(web.mapToGlobal(punto)), Core.QPoint(), Core.QPoint(0, 120),
                                   Core.Qt.MouseButton.NoButton, modificador, Core.Qt.ScrollPhase.NoScrollPhase, False))

    def pellizco():
        web = isla().web
        punto = Core.QPointF(web.width() / 2, 40)
        Gesto, Capacidad = Core.Qt.NativeGestureType, Gui.QInputDevice.Capability
        panel = Gui.QPointingDevice('touchpad', 7, Gui.QInputDevice.DeviceType.TouchPad,
                                    Gui.QPointingDevice.PointerType.Finger, Capacidad.Position, 2, 0)
        for tipo, valor in [(Gesto.BeginNativeGesture, 0), *[(Gesto.ZoomNativeGesture, .15)] * 6, (Gesto.EndNativeGesture, 0)]:
            enviar(Gui.QNativeGestureEvent(tipo, panel, 2, punto, punto, Core.QPointF(web.mapToGlobal(punto)),
                                           valor, Core.QPointF()))

    pasos = [(1500, lambda: isla().page.runJavaScript(CONTAR)), (1700, lambda: leer('inicio')),
             (1900, lambda: rueda(Core.Qt.KeyboardModifier.ControlModifier)), (2900, lambda: leer('ctrl')),
             (3100, pellizco), (4100, lambda: leer('pellizco')),
             (4300, lambda: rueda(Core.Qt.KeyboardModifier.NoModifier)), (5100, lambda: leer('normal')), (5500, app.quit)]
    with DemoServer(ROOT / 'assets') as demo:
        for espera, paso in pasos:
            Core.QTimer.singleShot(espera, paso)
        run_desktop(qt, demo.url, 0)

    if set(estados) != {'inicio', 'ctrl', 'pellizco', 'normal'}:
        fallos.append('No se pudieron leer todos los estados')
    else:
        for nombre in ('ctrl', 'pellizco'):
            if (estados[nombre]['escala'], estados[nombre]['ancho'], zoom[nombre]) != (
                    estados['inicio']['escala'], estados['inicio']['ancho'], zoom['inicio']):
                fallos.append(f'La isla cambió de tamaño con {nombre}')
        if not 0 < estados['ctrl']['conCtrl'] < estados['pellizco']['conCtrl']:
            fallos.append('Los gestos de prueba no llegaron a la página')
        if not estados['normal']['normales']:
            fallos.append('La rueda normal dejó de llegar a la página')
    print(json.dumps({'estados': estados, 'zoom': zoom, 'fallos': fallos}, ensure_ascii=False, indent=2))
    return 1 if fallos else 0


if __name__ == '__main__':
    raise SystemExit(main())
