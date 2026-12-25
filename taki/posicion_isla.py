"""Ajuste visual reversible de posición en coordenadas lógicas del monitor."""
def ajustar_posicion(controller):
    c=controller;Core,_,Widgets,*_=c.qt;was_visible=c.island.isVisible()
    dialog=Widgets.QDialog(c.desktop if c.desktop.isVisible() else None);dialog.setWindowTitle('Posición de la isla')
    layout=Widgets.QVBoxLayout(dialog);label=Widgets.QLabel('Ajusta con vista previa. El escritorio puede limitar la posición en Wayland.');label.setWordWrap(True);layout.addWidget(label)
    form=Widgets.QFormLayout();screens=c.app.screens();monitor=Widgets.QComboBox()
    for i,screen in enumerate(screens):monitor.addItem(f'{i+1} · {screen.name()}',i)
    monitor.setCurrentIndex(min(c.options.get('pantalla',0),len(screens)-1));form.addRow('Pantalla',monitor)
    horizontal=Widgets.QSpinBox();vertical=Widgets.QSpinBox()
    for field in (horizontal,vertical):field.setRange(0,32767);field.setSuffix(' px')
    horizontal.setObjectName('position-x');vertical.setObjectName('position-y')
    form.addRow('Desde la izquierda',horizontal);form.addRow('Desde arriba',vertical);layout.addLayout(form)
    manual=[c.options.get('posicion')=='manual']
    def preview():
        area=screens[monitor.currentIndex()].availableGeometry()
        x,y=(horizontal.value(),vertical.value()) if manual[0] else (max(0,(area.width()-c.island.width())//2),12)
        c.island.placement_preview={**c.options,'pantalla':monitor.currentIndex(),'posicion':'manual','posicion_x':x,'posicion_y':y}
        c.show_island();c.island.resize_island(c.island.width(),c.island.height())
    def moved():manual[0]=True;preview()
    if manual[0]:horizontal.setValue(c.options.get('posicion_x',0));vertical.setValue(c.options.get('posicion_y',12))
    else:
        area=screens[monitor.currentIndex()].availableGeometry();horizontal.setValue(max(0,(area.width()-c.island.width())//2));vertical.setValue(12)
    horizontal.valueChanged.connect(moved);vertical.valueChanged.connect(moved);monitor.currentIndexChanged.connect(preview)
    center=Widgets.QPushButton('Centrar arriba');center.setObjectName('position-center')
    def centered():
        area=screens[monitor.currentIndex()].availableGeometry()
        horizontal.blockSignals(True);vertical.blockSignals(True);horizontal.setValue(max(0,(area.width()-c.island.width())//2));vertical.setValue(12);horizontal.blockSignals(False);vertical.blockSignals(False)
        manual[0]=False;preview()
    center.clicked.connect(centered);layout.addWidget(center)
    buttons=Widgets.QDialogButtonBox(Widgets.QDialogButtonBox.StandardButton.Save|Widgets.QDialogButtonBox.StandardButton.Cancel);buttons.button(Widgets.QDialogButtonBox.StandardButton.Save).setText('Guardar posición');buttons.button(Widgets.QDialogButtonBox.StandardButton.Cancel).setText('Cancelar');buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
    preview();accepted=dialog.exec()==Widgets.QDialog.DialogCode.Accepted
    c.island.placement_preview=None
    if accepted:c.update({'pantalla':monitor.currentIndex(),'posicion':'manual' if manual[0] else 'centrada','posicion_x':horizontal.value(),'posicion_y':vertical.value()})
    else:c.island.resize_island(c.island.width(),c.island.height())
    if not was_visible:c.island.hide()
