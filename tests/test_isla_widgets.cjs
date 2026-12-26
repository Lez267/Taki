/* Contract, Panorama/Notch scenarios, race safety and lifecycle tests for TakiWidgets. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const ASSETS_DIR = path.join(__dirname, '../assets');
const WIDGET_SCRIPTS = [
  'isla-widgets-transporte.js',
  'isla-widgets-estado.js',
  'isla-widgets-clima.js',
  'isla-widgets-agenda.js',
  'isla-widgets-musica.js',
  'isla-widgets-sistema.js',
  'isla-widgets.js',
];

class FakeClassList {
  constructor(owner) {
    this.owner = owner;
    this.set = new Set();
  }
  _syncFromString(str) {
    this.set = new Set(String(str || '').trim().split(/\s+/).filter(Boolean));
  }
  _toString() {
    return [...this.set].join(' ');
  }
  add(...names) { for (const n of names) if (n) this.set.add(n); }
  remove(...names) { for (const n of names) this.set.delete(n); }
  contains(name) { return this.set.has(name); }
  toggle(name, force) {
    if (force === undefined) {
      if (this.set.has(name)) { this.set.delete(name); return false; }
      this.set.add(name); return true;
    }
    if (force) { this.set.add(name); return true; }
    this.set.delete(name); return false;
  }
}

class FakeStyle {
  constructor() { this._props = new Map(); }
  setProperty(k, v) { this._props.set(k, String(v)); }
  getPropertyValue(k) { return this._props.get(k) || ''; }
}

class FakeElement {
  constructor(tagName, doc, id = '', cls = '') {
    this.tagName = String(tagName || 'div').toUpperCase();
    this._doc = doc;
    this._id = '';
    this.children = [];
    this.childNodes = this.children;
    this.parentNode = null;
    this.attrs = {};
    this.dataset = {};
    this.hidden = false;
    this.inert = false;
    this.value = '';
    this.checked = false;
    this.type = '';
    this.title = '';
    this.src = '';
    this.alt = '';
    this.complete = false;
    this.naturalWidth = 0;
    this.clientWidth = 220;
    this.scrollWidth = 120;
    this.offsetWidth = 80;
    this.offsetLeft = 0;
    this._textContent = '';
    this._innerHTML = '';
    this.style = new FakeStyle();
    this.classList = new FakeClassList(this);
    this._listeners = new Map();
    if (id) this.id = id;
    if (cls) this.className = cls;
  }
  get id() { return this._id; }
  set id(val) {
    if (this._id && this._doc._byId.get(this._id) === this) this._doc._byId.delete(this._id);
    this._id = String(val || '');
    if (this._id) this._doc._byId.set(this._id, this);
  }
  get className() { return this.classList._toString(); }
  set className(val) { this.classList._syncFromString(val); }
  get textContent() {
    if (this.children.length === 0) return this._textContent;
    return this.children.map(c => c.textContent).join('');
  }
  set textContent(val) {
    this._detachChildren();
    this._textContent = String(val ?? '');
    this._innerHTML = '';
  }
  get innerHTML() { return this._innerHTML; }
  set innerHTML(val) {
    this._detachChildren();
    this._innerHTML = String(val ?? '');
    this._textContent = '';
  }
  get isConnected() {
    let cur = this;
    while (cur) {
      if (cur === this._doc.body) return true;
      cur = cur.parentNode;
    }
    return false;
  }
  _detachChildren() {
    for (const c of this.children) {
      if (c && typeof c === 'object') c.parentNode = null;
    }
    this.children = [];
    this.childNodes = this.children;
  }
  _indexTree(node) {
    if (!node || typeof node !== 'object') return;
    if (node._id) this._doc._byId.set(node._id, node);
    if (Array.isArray(node.children)) {
      for (const ch of node.children) this._indexTree(ch);
    }
  }
  append(...nodes) {
    for (const node of nodes) {
      if (node == null) continue;
      if (node.tagName === '#FRAGMENT') {
        for (const ch of [...node.children]) this.append(ch);
        continue;
      }
      const item = typeof node === 'string'
        ? this._doc.createTextNode(node)
        : node;
      if (item.parentNode && item.parentNode !== this) {
        const idx = item.parentNode.children.indexOf(item);
        if (idx >= 0) item.parentNode.children.splice(idx, 1);
      }
      item.parentNode = this;
      this.children.push(item);
      this._indexTree(item);
    }
  }
  replaceChildren(...nodes) {
    this._detachChildren();
    this._textContent = '';
    this._innerHTML = '';
    this.append(...nodes);
  }
  remove() {
    if (!this.parentNode) return;
    const idx = this.parentNode.children.indexOf(this);
    if (idx >= 0) this.parentNode.children.splice(idx, 1);
    this.parentNode = null;
  }
  cloneNode(deep = false) {
    const copy = new FakeElement(this.tagName, this._doc);
    copy._id = this._id;
    copy.className = this.className;
    copy.attrs = { ...this.attrs };
    copy.dataset = { ...this.dataset };
    copy.hidden = this.hidden;
    copy.type = this.type;
    copy._textContent = this._textContent;
    copy._innerHTML = this._innerHTML;
    if (deep) {
      for (const ch of this.children) {
        const cloned = ch.cloneNode ? ch.cloneNode(true) : ch;
        cloned.parentNode = copy;
        copy.children.push(cloned);
      }
    }
    return copy;
  }
  setAttribute(k, v) {
    this.attrs[k] = String(v);
    if (k === 'id') this.id = String(v);
    if (k === 'class') this.className = String(v);
    if (k.startsWith('data-')) {
      const camel = k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
      this.dataset[camel] = String(v);
    }
  }
  getAttribute(k) {
    if (k === 'id') return this._id || null;
    if (k === 'class') return this.className || null;
    return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null;
  }
  removeAttribute(k) {
    delete this.attrs[k];
    if (k === 'id') this.id = '';
  }
  addEventListener(ev, fn) {
    if (!this._listeners.has(ev)) this._listeners.set(ev, new Set());
    this._listeners.get(ev).add(fn);
  }
  removeEventListener(ev, fn) {
    this._listeners.get(ev)?.delete(fn);
  }
  dispatchEvent(evObj) {
    const ev = typeof evObj === 'string' ? { type: evObj } : evObj;
    ev.target = ev.target || this;
    ev.currentTarget = this;
    ev.preventDefault = ev.preventDefault || (() => { ev.defaultPrevented = true; });
    const set = this._listeners.get(ev.type);
    if (set) for (const fn of [...set]) fn(ev);
    return !ev.defaultPrevented;
  }
  click() {
    this.dispatchEvent({ type: 'click', target: this });
  }
  focus() {
    this._doc.activeElement = this;
  }
  blur() {
    if (this._doc.activeElement === this) this._doc.activeElement = null;
  }
  scrollIntoView() {}
  animate() { return { cancel() {} }; }
  getBoundingClientRect() { return { width: 60, height: 20, left: 0, top: 0 }; }
  contains(node) {
    let cur = node;
    while (cur) {
      if (cur === this) return true;
      cur = cur.parentNode;
    }
    return false;
  }
  matches(selector) {
    return selector.split(',').some(part => matchSimpleSelector(this, part.trim()));
  }
  closest(selector) {
    let cur = this;
    while (cur && cur.matches) {
      if (cur.matches(selector)) return cur;
      cur = cur.parentNode;
    }
    return null;
  }
  querySelectorAll(selector) {
    const out = [];
    const walk = (node) => {
      for (const ch of node.children || []) {
        if (ch instanceof FakeElement) {
          if (matchSelectorChain(ch, selector, this)) out.push(ch);
          walk(ch);
        }
      }
    };
    walk(this);
    return out;
  }
  querySelector(selector) {
    return this.querySelectorAll(selector)[0] || null;
  }
}

function matchSimpleSelector(el, sel) {
  if (!sel || !(el instanceof FakeElement)) return false;
  let rest = sel;
  const tagMatch = rest.match(/^[a-zA-Z][a-zA-Z0-9-]*/);
  if (tagMatch) {
    if (el.tagName !== tagMatch[0].toUpperCase()) return false;
    rest = rest.slice(tagMatch[0].length);
  }
  const idMatches = rest.match(/#[a-zA-Z0-9_-]+/g) || [];
  for (const m of idMatches) {
    if (el._id !== m.slice(1)) return false;
    rest = rest.replace(m, '');
  }
  const attrRe = /\[([a-zA-Z0-9_-]+)(?:="([^"]*)"|=([^\]]*))?\]/g;
  let am;
  while ((am = attrRe.exec(rest)) !== null) {
    const [, attr, quoted, bare] = am;
    const expected = quoted !== undefined ? quoted : bare;
    let actual = null;
    if (attr === 'id') actual = el._id || null;
    else if (attr.startsWith('data-')) {
      const camel = attr.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
      actual = Object.prototype.hasOwnProperty.call(el.dataset, camel) ? el.dataset[camel] : el.getAttribute(attr);
    } else {
      actual = el.getAttribute(attr);
    }
    if (expected === undefined) {
      if (actual === null || actual === undefined) return false;
    } else if (String(actual) !== expected) {
      return false;
    }
  }
  rest = rest.replace(attrRe, '');
  const clsMatches = rest.match(/\.[a-zA-Z0-9_-]+/g) || [];
  for (const m of clsMatches) {
    if (!el.classList.contains(m.slice(1))) return false;
  }
  return true;
}

function matchSelectorChain(el, selector, root) {
  return selector.split(',').some((branch) => {
    const parts = branch.trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return false;
    if (!matchSimpleSelector(el, parts[parts.length - 1])) return false;
    let idx = parts.length - 2;
    let cur = el.parentNode;
    while (idx >= 0 && cur && cur !== root.parentNode) {
      if (cur instanceof FakeElement && matchSimpleSelector(cur, parts[idx])) idx--;
      cur = cur.parentNode;
    }
    return idx < 0;
  });
}

function createFakeDom() {
  const doc = {
    _byId: new Map(),
    _listeners: new Map(),
    hidden: false,
    activeElement: null,
    createElement(tag) { return new FakeElement(tag, doc); },
    createElementNS(_ns, tag) { return new FakeElement(tag, doc); },
    createDocumentFragment() { return new FakeElement('#FRAGMENT', doc); },
    createTextNode(text) {
      return { tagName: '#TEXT', textContent: String(text ?? ''), parentNode: null, children: [] };
    },
    getElementById(id) { return doc._byId.get(id) || null; },
    querySelector(sel) { return doc.body.querySelector(sel); },
    querySelectorAll(sel) { return doc.body.querySelectorAll(sel); },
    addEventListener(ev, fn) {
      if (!doc._listeners.has(ev)) doc._listeners.set(ev, new Set());
      doc._listeners.get(ev).add(fn);
    },
    removeEventListener(ev, fn) {
      doc._listeners.get(ev)?.delete(fn);
    },
    dispatchEvent(evObj) {
      const ev = typeof evObj === 'string' ? { type: evObj } : evObj;
      const set = doc._listeners.get(ev.type);
      if (set) for (const fn of [...set]) fn(ev);
    },
    listenerCount(ev) {
      return doc._listeners.get(ev)?.size || 0;
    },
  };
  doc.body = new FakeElement('body', doc);

  const el = (tag, id = '', cls = '', attrs = {}) => {
    const node = new FakeElement(tag, doc, id, cls);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    return node;
  };

  const island = el('main', 'island', 'island');
  doc.body.append(island);

  // Notch bar
  const notchBar = el('section', 'notch-bar', 'notch-bar');
  const notchToggle = el('button', 'notch-bar-toggle');
  notchToggle.append(
    el('span', 'notch-avatar'),
    el('img', 'notch-bar-art'),
    el('span', 'notch-bar-main'),
    el('span', 'notch-bar-eq'),
    el('span', 'notch-bar-meta')
  );
  notchBar.append(notchToggle, el('button', 'notch-bar-mic'));
  island.append(notchBar);

  // Notch shelf
  const notchShelf = el('section', 'notch-shelf', 'notch-shelf');
  const shelfHead = el('div', '', 'notch-shelf-head');
  const shelfNav = el('div', '', 'notch-shelf-nav');
  for (const name of ['home', 'music', 'chat', 'weather', 'system']) {
    shelfNav.append(el('button', '', 'notch-pill', { 'data-notch-tab': name }));
  }
  const shelfTools = el('div', '', 'notch-shelf-tools');
  for (const name of ['notifications', 'timers', 'notes', 'settings']) {
    shelfTools.append(el('button', '', 'notch-tool', { 'data-notch-tab': name }));
  }
  shelfTools.append(
    el('span', 'notch-battery', 'notch-battery'),
    el('button', 'notch-shelf-mic'),
    el('button', 'notch-shelf-expand'),
    el('button', 'notch-shelf-close')
  );
  shelfHead.append(shelfNav, shelfTools);
  notchShelf.append(
    shelfHead,
    el('span', 'notch-section-title'),
    el('span', 'notch-section-hint')
  );
  const viewHome = el('div', 'notch-view-home');
  viewHome.append(el('div', 'notch-media'), el('div', 'notch-agenda'));
  notchShelf.append(
    viewHome,
    el('div', 'notch-view-music'),
    el('div', 'notch-view-chat'),
    el('div', 'notch-view-weather'),
    el('div', 'notch-view-system'),
    el('div', 'notch-view-notifications'),
    el('div', 'notch-view-timers'),
    el('div', 'notch-view-notes'),
    el('div', 'notch-view-settings')
  );
  island.append(notchShelf);

  // Island header
  const head = el('header', '', 'island-head');
  const avatarBtn = el('button', 'avatar-button');
  const orb = el('svg', '', 'orb');
  orb.append(el('circle', 'orb-grad'));
  avatarBtn.append(orb);
  const clockFace = el('div', 'clock-face');
  clockFace.append(el('time', 'clock-time'), el('span', 'clock-period'), el('span', 'clock-date'));
  const widgetCtx = el('div', 'widget-context');
  widgetCtx.append(el('span', 'widget-eyebrow'), el('strong', 'widget-title'), el('p', 'widget-detail'));
  head.append(avatarBtn, clockFace, widgetCtx, el('span', 'state-text'), el('span', 'panorama-lyric'), el('button', 'voice-button'));
  island.append(head);

  // Compact deck & nav
  const deck = el('section', 'compact-deck');
  deck.append(
    el('span', 'compact-avatar'),
    el('span', 'compact-page-name'),
    el('span', 'compact-demo'),
    el('span', 'compact-status'),
    el('button', 'compact-voice'),
    el('button', 'compact-expand'),
    el('div', 'compact-weather'),
    el('div', 'compact-calendar'),
    el('div', 'compact-agenda-list'),
    el('div', 'compact-music'),
    el('p', 'compact-footnote')
  );
  const nav = el('nav', 'compact-navigation');
  for (const name of ['reloj', 'clima', 'agenda', 'musica']) {
    nav.append(el('button', '', 'nav-dot', { 'data-card': name }));
  }
  nav.append(el('button', 'compact-open'));
  island.append(deck, nav);

  // Expanded panels: appearance, agenda, weather, system, dj, tools
  const appForm = el('form', 'appearance-form');
  appForm.append(
    el('select', 'appearance-view'),
    el('select', 'appearance-palette'),
    el('input', 'appearance-24h'),
    el('input', 'appearance-music'),
    el('button', 'appearance-save')
  );
  const agendaPanel = el('section', 'agenda-panel');
  const cal = el('div', '', 'calendar');
  cal.append(
    el('span', 'calendar-month'),
    el('span', 'calendar-number'),
    el('span', 'calendar-weekday'),
    el('span', 'calendar-title'),
    el('button', 'calendar-prev'),
    el('button', 'calendar-next'),
    el('button', 'calendar-today'),
    el('div', 'calendar-days')
  );
  agendaPanel.append(el('h2', 'agenda-title'), cal);

  const weatherForm = el('form', 'weather-form');
  weatherForm.append(el('input', 'weather-city-input'), el('button', 'weather-search-button'));
  const weatherSun = el('div', 'weather-sun');
  weatherSun.append(el('span', '', 'sun-symbol'));
  const weatherPanel = el('section', 'weather-panel');
  weatherPanel.append(
    weatherForm,
    el('p', 'weather-status'),
    el('div', 'weather-card'),
    el('h2', 'weather-city'),
    el('p', 'weather-condition'),
    el('strong', 'weather-temperature'),
    el('p', 'weather-range'),
    el('span', 'weather-wind'),
    el('span', 'weather-humidity'),
    el('span', 'weather-icon'),
    el('div', 'weather-hours'),
    weatherSun,
    el('span', 'weather-sunrise'),
    el('span', 'weather-sunset'),
    el('span', 'weather-uv'),
    el('span', 'weather-pressure'),
    el('span', 'weather-daylight'),
    el('div', 'weather-bento'),
    el('p', 'weather-attribution')
  );

  const djPanel = el('section', 'dj-panel');
  djPanel.append(
    el('button', '', 'dj-sub-btn', { 'data-dj-sub': 'dj' }),
    el('button', '', 'dj-sub-btn', { 'data-dj-sub': 'lyrics' }),
    el('div', 'dj-sub-main'),
    el('div', 'dj-sub-lyrics')
  );

  island.append(appForm, agendaPanel, weatherPanel, el('section', 'system-panel'), djPanel, el('section', 'tools-panel'));
  return { document: doc, island };
}

function createTimerRegistry() {
  let nextId = 1;
  const intervals = new Map();
  const timeouts = new Map();
  const rafs = new Map();
  return {
    intervals,
    timeouts,
    rafs,
    setInterval(fn, ms) { const id = nextId++; intervals.set(id, { fn, ms }); return id; },
    clearInterval(id) { intervals.delete(id); },
    setTimeout(fn, ms) { const id = nextId++; timeouts.set(id, { fn, ms }); return id; },
    clearTimeout(id) { timeouts.delete(id); },
    requestAnimationFrame(fn) { const id = nextId++; rafs.set(id, fn); return id; },
    cancelAnimationFrame(id) { rafs.delete(id); },
    stepRafs(ts = 1016) {
      for (const [id, fn] of [...rafs.entries()]) {
        rafs.delete(id);
        fn(ts);
      }
    },
    flushTimeouts() {
      for (const [id, entry] of [...timeouts.entries()]) {
        timeouts.delete(id);
        entry.fn();
      }
    },
    runIntervals() {
      for (const [, entry] of [...intervals.entries()]) entry.fn();
    },
  };
}

function createHarness(opts = {}) {
  const { document, island } = createFakeDom();
  const timers = createTimerRegistry();
  const pending = [];
  const calls = { resize: 0, renderAgenda: 0, refreshAgenda: 0, expand: [], showTab: [], notices: [] };
  let messages = opts.messages || [];

  const lyricsMock = {
    calls: [],
    setMusic(m) { this.calls.push(['setMusic', m]); },
    show(v) { this.calls.push(['show', v]); },
    mountTo(el) { this.calls.push(['mountTo', el?.id || null]); },
    setBarActive(v) { this.calls.push(['setBarActive', v]); },
    syncOptions(v) { this.calls.push(['syncOptions', v]); },
    setDemoData(t, l) { this.calls.push(['setDemoData', t, l]); },
    dispose() { this.calls.push(['dispose']); },
  };
  const toolsMock = {
    calls: [],
    show(tab, host) { this.calls.push(['show', tab, host?.id || null]); },
    dispose() { this.calls.push(['dispose']); },
  };

  const context = {
    document,
    Intl,
    Date,
    Math,
    Number,
    String,
    Array,
    Object,
    Set,
    Map,
    WeakMap,
    Promise,
    JSON,
    encodeURIComponent,
    queueMicrotask,
    performance: { now: () => 1000 },
    matchMedia: () => ({ matches: Boolean(opts.reducedMotion) }),
    setInterval: timers.setInterval,
    clearInterval: timers.clearInterval,
    setTimeout: timers.setTimeout,
    clearTimeout: timers.clearTimeout,
    requestAnimationFrame: timers.requestAnimationFrame,
    cancelAnimationFrame: timers.cancelAnimationFrame,
    CustomEvent: class CustomEvent { constructor(type, init) { this.type = type; this.detail = init?.detail; } },
    dispatchEvent() {},
    TakiLyrics: { create(cfg) { lyricsMock.cfg = cfg; return lyricsMock; } },
    TakiNotchTools: { create(cfg) { toolsMock.cfg = cfg; return toolsMock; } },
  };
  context.window = context;
  context.globalThis = context;
  vm.createContext(context);

  for (const name of WIDGET_SCRIPTS) {
    const file = path.join(ASSETS_DIR, name);
    if (fs.existsSync(file)) {
      vm.runInContext(fs.readFileSync(file, 'utf8'), context, { filename: name });
    }
  }

  const request = opts.request || ((url, body) => new Promise((resolve, reject) => {
    pending.push({ url, body, resolve, reject });
  }));

  const widgets = context.TakiWidgets.create({
    demo: Boolean(opts.demo),
    island,
    request,
    action(_name, fn) { return Promise.resolve().then(fn); },
    notice(msg, isErr) { calls.notices.push({ msg, isErr: Boolean(isErr) }); },
    resize() { calls.resize++; },
    renderAgenda() { calls.renderAgenda++; },
    refreshAgenda() { calls.refreshAgenda++; },
    expand(v) { calls.expand.push(v); island.classList.toggle('expanded', Boolean(v)); },
    showTab(t) { calls.showTab.push(t); },
    sendQuickMessage: opts.sendQuickMessage || (async () => true),
    getMessages: () => messages,
  });

  return {
    context,
    document,
    island,
    timers,
    pending,
    calls,
    lyricsMock,
    toolsMock,
    widgets,
    setMessages(next) { messages = next; },
  };
}

const flush = () => new Promise(r => setImmediate(r));

const sampleWeather = (city, temp = 21) => ({
  ciudad: city,
  temperatura: temp,
  sensacion: temp - 1,
  humedad: 55,
  viento: 11,
  codigo: 1,
  es_dia: true,
  maxima: temp + 4,
  minima: temp - 5,
  actualizado: '2026-12-24T14:00',
  amanecer: '2026-12-24T07:00',
  atardecer: '2026-12-24T18:10',
  duracion_dia: 40200,
  uv: 4,
  presion: 1015,
  horas: [{ hora: '2026-12-24T14:00', temperatura: temp, codigo: 1, es_dia: true, lluvia: 10, viento: 11 }],
  dias: [{ fecha: '2026-12-24', codigo: 1, maxima: temp + 4, minima: temp - 5, lluvia_prob: 10 }],
});

const sampleSystem = (cpuPct = 32) => ({
  cpu: { porcentaje: cpuPct, nucleos_logicos: 8, nucleos_fisicos: 4, frecuencia_mhz: 3200, temperatura_c: 55, historial: [20, 25, cpuPct] },
  ram: { porcentaje: 48, usado_gb: 7.7, total_gb: 16, disponible_gb: 8.3 },
  disco: { porcentaje: 60, usado_gb: 300, total_gb: 500, libre_gb: 200, ruta: '/', temperatura_c: 40 },
  gpu: { disponible: false },
  bateria: { presente: true, porcentaje: 84, cargando: false, minutos_restantes: 190, aviso_bajo_pct: 15 },
  equipo: { sistema: 'Linux', tiempo_encendido: '2h 10m', actualizado: '14:00:00' },
});

const sampleTrack = (title = 'Brisa Nocturna', estado = 'Playing') => ({
  titulo: title,
  artista: 'Artista Ficticio',
  reproductor: 'spotify',
  estado,
  portada_rev: '',
});

test('public contract of window.TakiWidgets.create(api)', () => {
  const h = createHarness({ demo: true });
  try {
    assert.ok(Object.isFrozen(h.context.TakiWidgets));
    assert.equal(typeof h.context.TakiWidgets.create, 'function');
    for (const method of [
      'closeNotch', 'messagesChanged', 'load', 'tabChanged',
      'stateChanged', 'renderCalendar', 'expansionChanged', 'dispose',
    ]) {
      assert.equal(typeof h.widgets[method], 'function', `missing method ${method}`);
    }
    assert.equal(h.widgets.collapsedWidth, 304);
    assert.equal(h.widgets.notchOpen, false);
    assert.ok(h.context.TakiAudio && typeof h.context.TakiAudio.playing === 'boolean');
    assert.ok(h.context.TakiDemoLyrics && typeof h.context.TakiDemoLyrics.setState === 'function');

    // Panorama width
    h.context.TakiDemoLyrics.setState({ vista: 'panorama' });
    assert.equal(h.widgets.collapsedWidth, 396);

    // Notch closed / lyric / open widths
    h.context.TakiDemoLyrics.setState({ vista: 'notch', notchOpen: false });
    assert.equal(h.widgets.collapsedWidth, 268);
    assert.equal(h.widgets.notchOpen, false);

    h.island.classList.add('has-notch-lyric');
    assert.equal(h.widgets.collapsedWidth, 348);

    h.context.TakiDemoLyrics.setState({ vista: 'notch', notchOpen: true });
    assert.equal(h.widgets.collapsedWidth, 548);
    assert.equal(h.widgets.notchOpen, true);
  } finally {
    h.widgets.dispose();
  }
});

test('panorama navigation, calendar filtering and notch chat/close scenarios', async () => {
  const routes = {
    '/apariencia': { vista: 'panorama', paleta: 'aurora', reloj_24h: true, mostrar_musica: true },
    '/musica': { pista: sampleTrack('Estrella Polar', 'Playing') },
    '/clima': { datos: sampleWeather('Monterrey', 24), cargando: false, error: '' },
    '/sistema': sampleSystem(41),
    '/musica/espectro': { activo: true, bandas: Array(12).fill(0.5), beat: 0.4 },
  };
  const h = createHarness({
    request: async (url) => routes[url] || {},
  });
  try {
    await h.widgets.load();
    assert.equal(h.island.dataset.vista, 'panorama');
    assert.equal(h.island.dataset.paleta, 'aurora');
    assert.equal(h.context.TakiAudio.playing, true);

    // Switch panorama cards via stateChanged
    h.widgets.stateChanged({}, 'clima');
    assert.equal(h.island.dataset.card, 'clima');
    assert.equal(h.document.getElementById('compact-page-name').textContent, 'El clima');
    assert.ok(h.document.getElementById('compact-weather').textContent.includes('Monterrey'));

    // Calendar rendering & day filtering
    const remA = { cuando: '2026-12-24T10:00:00', mensaje: 'Revisar entrega' };
    const remB = { cuando: '2026-12-25T12:00:00', mensaje: 'Descanso' };
    const all = h.widgets.renderCalendar([remA, remB]);
    assert.equal(all.length, 2);
    const dayBtn = h.document.getElementById('calendar-days').querySelector('[data-date="2026-12-24"]');
    assert.ok(dayBtn);
    dayBtn.click();
    const filtered = h.widgets.renderCalendar([remA, remB]);
    assert.equal(filtered.length, 1);
    assert.equal(filtered[0].mensaje, 'Revisar entrega');

    // Switch to Notch via appearance form, open shelf, switch to chat & system, then close
    h.document.getElementById('appearance-view').value = 'notch';
    h.document.getElementById('appearance-palette').value = 'noche';
    h.document.getElementById('appearance-form').dispatchEvent({ type: 'input' });
    assert.equal(h.island.dataset.vista, 'notch');

    h.document.getElementById('notch-bar-toggle').click();
    assert.equal(h.widgets.notchOpen, true);

    h.setMessages([{ rol: 'assistant', texto: 'Hola desde el Notch ficticio' }]);
    h.document.querySelector('#notch-shelf [data-notch-tab="chat"]').click();
    h.widgets.messagesChanged();
    assert.ok(h.document.getElementById('notch-chat-reply').textContent.includes('Hola desde el Notch ficticio'));

    h.document.querySelector('#notch-shelf [data-notch-tab="system"]').click();
    assert.ok(h.document.getElementById('notch-view-system').textContent.includes('41%'));

    h.widgets.closeNotch();
    assert.equal(h.widgets.notchOpen, false);
    // Reopening Notch starts back on 'home'
    h.document.getElementById('notch-bar-toggle').click();
    assert.equal(h.island.dataset.notchTab, 'home');
    h.widgets.closeNotch();
  } finally {
    h.widgets.dispose();
  }
});

test('late responses resolved after dispose() are discarded and schedule no timers', async () => {
  const h = createHarness();
  const loadPromise = h.widgets.load();
  await flush();
  assert.equal(h.pending.length, 1);
  assert.equal(h.pending[0].url, '/apariencia');

  // Trigger weather & system reads while active
  h.widgets.tabChanged('weather');
  h.island.classList.add('expanded');
  h.widgets.tabChanged('system');
  await flush();
  const weatherReq = h.pending.find(p => p.url === '/clima');
  const sysReq = h.pending.find(p => p.url === '/sistema');
  assert.ok(weatherReq && sysReq);

  // Dispose BEFORE any request resolves
  h.widgets.dispose();
  assert.equal(h.timers.intervals.size, 0, 'dispose must clear all intervals');
  assert.equal(h.timers.timeouts.size, 0, 'dispose must clear all timeouts');
  assert.equal(h.timers.rafs.size, 0, 'dispose must clear all rAFs');
  assert.equal(h.document.listenerCount('visibilitychange'), 0, 'dispose must remove visibilitychange listener');

  // Resolve all late responses after dispose()
  h.pending[0].resolve({ vista: 'notch', paleta: 'ocaso', reloj_24h: true, mostrar_musica: true });
  weatherReq.resolve({ datos: sampleWeather('Ciudad Tardia', 30), cargando: true, error: '' });
  sysReq.resolve(sampleSystem(95));
  await loadPromise;
  await flush();

  // No DOM mutation, no follow-up requests, no newly scheduled timers
  assert.equal(h.island.dataset.vista, 'esencial', 'late /apariencia must not mutate vista after dispose');
  assert.equal(h.document.getElementById('weather-city').textContent, '', 'late /clima must not render after dispose');
  assert.equal(h.document.getElementById('system-panel').textContent, '', 'late /sistema must not render after dispose');
  assert.equal(h.pending.length, 3, 'late load() must not issue follow-up requests after dispose');
  assert.equal(h.timers.timeouts.size, 0, 'late /clima with cargando=true must not reschedule timeout after dispose');
  assert.equal(h.timers.intervals.size, 0, 'no intervals may restart after dispose');
});

test('simultaneous weather requests: older slow GET /clima cannot overwrite newer search', async () => {
  const h = createHarness();
  try {
    h.widgets.tabChanged('weather');
    await flush();
    const slowGet = h.pending.find(p => p.url === '/clima' && !p.body);
    assert.ok(slowGet);

    // User searches for Guadalajara while initial GET is still in flight
    h.document.getElementById('weather-city-input').value = 'Guadalajara';
    h.document.getElementById('weather-form').dispatchEvent({ type: 'submit' });
    await flush();
    const fastPost = h.pending.find(p => p.url === '/clima' && p.body?.ciudad === 'Guadalajara');
    assert.ok(fastPost);

    // Newer search resolves FIRST
    fastPost.resolve({ datos: sampleWeather('Guadalajara', 26), cargando: false, error: '' });
    await flush();
    assert.equal(h.document.getElementById('weather-city').textContent, 'Guadalajara');

    // Older slow GET resolves SECOND — must be discarded!
    slowGet.resolve({ datos: sampleWeather('Ciudad Vieja', 12), cargando: false, error: '' });
    await flush();
    assert.equal(h.document.getElementById('weather-city').textContent, 'Guadalajara', 'older /clima must not overwrite newer search');
  } finally {
    h.widgets.dispose();
  }
});

test('system panel names the components and says when a sensor is missing', async () => {
  const h = createHarness();
  try {
    h.island.classList.add('expanded');
    h.widgets.tabChanged('system');
    await flush();
    const data = sampleSystem(22);
    Object.assign(data.cpu, { nombre: 'Intel Core i5-13450HX', nucleos_fisicos: 10, temperatura_c: null });
    Object.assign(data.ram, { tipo: 'DDR5', velocidad_mts: 4800, modulos: 1, ranuras: 2 });
    Object.assign(data.disco, { modelo: 'Micron 2400', tipo: 'SSD NVMe' });
    data.gpu = { disponible: false, dedicada: true, nombre: 'NVIDIA GeForce RTX 5050 Laptop GPU', porcentaje: null, vram_total_gb: 8, otras: ['Intel UHD Graphics'] };
    Object.assign(data.equipo, { modelo: 'LENOVO LOQ 15IRX10', sistema: 'Windows 11 Home 24H2' });
    h.pending.find(p => p.url === '/sistema').resolve(data);
    await flush();
    const text = h.document.getElementById('system-panel').textContent;
    for (const expected of ['Intel Core i5-13450HX', '10 núcleos', 'DDR5 · 4800 MT/s · 1 módulo de 2 ranuras', 'SSD NVMe · Micron 2400',
      'NVIDIA GeForce RTX 5050 Laptop GPU', 'Dedicada', 'VRAM 8 GB', 'También: Intel UHD Graphics', 'LENOVO LOQ 15IRX10 · Windows 11 Home 24H2'])
      assert.ok(text.includes(expected), `falta: ${expected}`);
    assert.ok(!text.includes('Integrada') && !text.includes('undefined') && !text.includes('null'));
  } finally {
    h.widgets.dispose();
  }
});

test('simultaneous system requests: older poll cannot overwrite newer manual refresh', async () => {
  const h = createHarness();
  try {
    h.island.classList.add('expanded');
    h.widgets.tabChanged('system');
    await flush();
    const slowPoll = h.pending.find(p => p.url === '/sistema');
    assert.ok(slowPoll);

    // Render initial empty panel or trigger a second manual read by rendering then clicking refresh
    slowPoll.resolve(sampleSystem(22));
    await flush();
    assert.ok(h.document.getElementById('system-panel').textContent.includes('22%'));

    // Start poll (req #2) and immediately click manual refresh (req #3)
    h.timers.runIntervals();
    await flush();
    const req2 = h.pending.filter(p => p.url === '/sistema')[1];
    assert.ok(req2);

    const refreshBtn = h.document.getElementById('system-panel').querySelector('.sys-refresh');
    assert.ok(refreshBtn);
    refreshBtn.click();
    await flush();
    const req3 = h.pending.filter(p => p.url === '/sistema')[2];
    assert.ok(req3);

    // Manual refresh (req #3) finishes first with 77%
    req3.resolve(sampleSystem(77));
    await flush();
    assert.ok(h.document.getElementById('system-panel').textContent.includes('77%'));

    // Stale poll (req #2) finishes second with 15% — must be ignored!
    req2.resolve(sampleSystem(15));
    await flush();
    assert.ok(h.document.getElementById('system-panel').textContent.includes('77%'), 'stale /sistema must not overwrite newer reading');
  } finally {
    h.widgets.dispose();
  }
});

test('hiding document, closing notch and disposing clean up polling intervals, timeouts and rAFs', async () => {
  const h = createHarness({
    request: async (url) => {
      if (url === '/apariencia') return { vista: 'notch', paleta: 'noche', reloj_24h: false, mostrar_musica: true };
      if (url === '/musica') return { pista: sampleTrack('Olas', 'Playing') };
      if (url === '/musica/espectro') return { activo: true, bandas: Array(12).fill(0.6), beat: 0.5 };
      if (url === '/sistema') return sampleSystem(35);
      if (url === '/clima') return { datos: sampleWeather('Puebla', 19), cargando: false, error: '' };
      return {};
    },
  });
  await h.widgets.load();
  await flush();

  // Flush any one-shot layout rAFs so only active loop rAFs remain
  h.timers.stepRafs();
  assert.ok(h.timers.rafs.size > 0, 'spectrum rAF should be active while playing');

  // Open notch -> system tab starts system polling interval
  h.document.getElementById('notch-bar-toggle').click();
  h.document.querySelector('#notch-shelf [data-notch-tab="system"]').click();
  await flush();
  const activeIntervalsWhileVisible = h.timers.intervals.size;
  assert.ok(activeIntervalsWhileVisible >= 5, 'clock, music, notchSys, spectrum, system intervals should be active');

  // Hide document -> spectrum & system polling must stop immediately
  h.document.hidden = true;
  h.document.dispatchEvent({ type: 'visibilitychange' });
  assert.equal(h.timers.rafs.size, 0, 'spectrum rAF must stop when document is hidden');
  assert.ok(h.timers.intervals.size < activeIntervalsWhileVisible, 'spectrum & system intervals must stop when hidden');

  // Show again, then close notch -> system interval stops
  h.document.hidden = false;
  h.document.dispatchEvent({ type: 'visibilitychange' });
  const beforeClose = h.timers.intervals.size;
  h.widgets.closeNotch();
  assert.ok(h.timers.intervals.size < beforeClose, 'closing notch must stop system polling');

  // Dispose -> zero intervals, zero timeouts, zero rAFs, zero visibilitychange listeners
  h.widgets.dispose();
  assert.equal(h.timers.intervals.size, 0);
  assert.equal(h.timers.timeouts.size, 0);
  assert.equal(h.timers.rafs.size, 0);
  assert.equal(h.document.listenerCount('visibilitychange'), 0);

  // Firing visibilitychange after dispose must not restart anything
  h.document.dispatchEvent({ type: 'visibilitychange' });
  assert.equal(h.timers.intervals.size, 0);
  assert.equal(h.timers.rafs.size, 0);
});
