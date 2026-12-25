/* Estado compartido por instancia y utilidades puras de DOM/formato para TakiWidgets. */
((root) => {
  'use strict';

  const DEFAULTS = Object.freeze({
    vista: 'esencial',
    paleta: 'noche',
    reloj_24h: false,
    mostrar_musica: true,
  });

  const CARDS = Object.freeze(['reloj', 'clima', 'agenda', 'musica']);

  const NOTCH_TAB_ORDER = Object.freeze([
    'home', 'music', 'chat', 'weather', 'system',
    'notifications', 'timers', 'notes', 'settings',
  ]);

  const NOTCH_TITLES = Object.freeze({
    home: ['Inicio', 'Resumen rápido'],
    music: ['Música', 'Reproductor y letras'],
    chat: ['Chat', 'Conversación en vivo'],
    weather: ['Clima', 'Pronóstico local'],
    system: ['Equipo', 'Monitor en vivo'],
    notifications: ['Avisos', 'Notificaciones'],
    timers: ['Temporizador', 'Cuenta regresiva'],
    notes: ['Notas', 'Apuntes rápidos'],
    settings: ['Ajustes', 'Barra y letras'],
  });

  const $ = (id) => document.getElementById(id);

  function make(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined) el.textContent = String(text);
    return el;
  }

  const dateKey = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

  const numeric = (n, suffix = '') => (typeof n === 'number' && Number.isFinite(n) ? `${Math.round(n)}${suffix}` : '—');

  function stripIds(node) {
    node.removeAttribute('id');
    node.querySelectorAll('[id]').forEach((el) => el.removeAttribute('id'));
    return node;
  }

  function shortCity(raw) {
    const s = String(raw || '').trim();
    if (!s) return 'Tu ciudad';
    return s.split(',')[0].split('·')[0].trim() || s;
  }

  function createState(reducedMotion) {
    const now = new Date();
    let uidCounter = 0;
    return {
      options: { ...DEFAULTS },
      dirty: false,
      appearanceRevision: 0,
      state: 'reposo',
      payload: {},
      tab: 'chat',
      card: 'reloj',
      djSub: 'dj',
      reducedMotion: Boolean(reducedMotion),
      // Notch
      notchOpen: false,
      notchClosing: false,
      notchTab: 'home',
      notchPreview: null,
      notchTimers: [],
      notchOptions: { mostrar_logo: true, mostrar_portada: true },
      notchLiveLyric: {
        text: '',
        mode: 'cancion',
        style: 'simple',
        liveText: '',
        backing: '',
        alignEnd: false,
        chorus: false,
      },
      // Música
      music: null,
      lastMusicKey: '',
      // Clima
      weather: null,
      weatherError: '',
      weatherLoading: false,
      savedCity: '',
      autoCityTried: false,
      weatherMetric: 'temp',
      selectedWeatherDay: 0,
      lastWeatherCity: '',
      // Agenda
      agendaItems: [],
      calendarMonth: new Date(now.getFullYear(), now.getMonth(), 1),
      selectedDate: null,
      // Sistema
      sysData: null,
      sysError: '',
      nextUid(prefix = 'u') {
        uidCounter += 1;
        return `${prefix}${uidCounter}`;
      },
    };
  }

  const parts = root.__TakiWidgetsParts || (root.__TakiWidgetsParts = {});
  parts.estado = Object.freeze({
    DEFAULTS,
    CARDS,
    NOTCH_TAB_ORDER,
    NOTCH_TITLES,
    $,
    make,
    dateKey,
    numeric,
    stripIds,
    shortCity,
    createState,
  });
})(typeof globalThis !== 'undefined' ? globalThis : window);
