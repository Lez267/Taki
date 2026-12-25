/* Async lyrics responses must not restore a track superseded by setMusic(). */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

class Element {
  constructor(tagName) {
    Object.assign(this, {
      tagName, children: [], className: '', attrs: {}, dataset: {},
      textContent: '', listeners: new Map(),
      offsetTop: 0, offsetHeight: 20, clientHeight: 180,
      style: {setProperty() {}}, classList: {toggle() {}},
    });
  }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(key, value) { this.attrs[key] = value; }
  getAttribute(key) { return this.attrs[key]; }
  removeAttribute(key) { delete this.attrs[key]; }
  addEventListener(event, callback) { this.listeners.set(event, callback); }
  removeEventListener(event) { this.listeners.delete(event); }
  dispatch(event) { return this.listeners.get(event)?.({currentTarget: this}); }
}

const flush = () => new Promise(resolve => setImmediate(resolve));
const find = (element, className) => element.className === className
  ? element
  : element.children.map(child => find(child, className)).find(Boolean);
const textContent = element => [element.textContent, ...element.children.map(textContent)].join(' ');

function harness() {
  const document = {
    createElement: tag => new Element(tag),
    createDocumentFragment: () => new Element('fragment'),
    addEventListener() {}, removeEventListener() {},
    hidden: false, activeElement: null,
  };
  const context = {
    document, performance, Date, matchMedia: () => ({matches: true}),
    setInterval: () => 1, clearInterval() {},
    setTimeout: () => 1, clearTimeout() {},
    requestAnimationFrame: () => 1, cancelAnimationFrame() {},
  };
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../assets/letras.js'), 'utf8'), context);
  const host = new Element('host');
  const pending = [];
  const view = context.TakiLyrics.create({
    host, notice() {}, control() {},
    request(url, body) {
      return new Promise(resolve => pending.push({url, body, resolve}));
    },
  });
  return {host, view, pending};
}

const track = title => ({
  titulo: title, artista: 'Autor', reproductor: 'spotify',
  posicion_seg: 2, observado_en: Date.now() / 1000, estado: 'Playing',
});
const lyrics = title => ({
  pista: track(title), tipo: 'linea', estado: 'lista',
  lineas: [{inicio: 0, fin: 10, texto: `Letra ${title}`, palabras: []}],
  opciones: {activo: true, desfase_ms: 0},
});

function assertCurrentTrackB(host) {
  assert.deepEqual({
    heading: find(host, 'lyrics-title').textContent,
    containsOldLyrics: textContent(find(host, 'lyrics-track')).includes('Letra A'),
  }, {heading: 'B', containsOldLyrics: false});
}

test('a late lyrics GET cannot restore track A after setMusic(B)', async () => {
  const {host, view, pending} = harness();
  try {
    view.setMusic(track('A'));
    view.show(true);
    assert.equal(pending.length, 1);
    assert.equal(pending[0].body, undefined);
    view.setMusic(track('B'));
    pending[0].resolve(lyrics('A'));
    await flush();
    assertCurrentTrackB(host);
  } finally {
    view.dispose();
  }
});

test('a late settings POST cannot restore lyrics A after setMusic(B)', async () => {
  const {host, view, pending} = harness();
  try {
    view.setMusic(track('A'));
    view.show(true);
    pending[0].resolve(lyrics('A'));
    await flush();
    view.setOptions({desfase_ms: 1000});
    assert.equal(pending.length, 2);
    assert.equal(pending[1].body.desfase_ms, 1000);
    view.setMusic(track('B'));
    pending[1].resolve({...lyrics('A'), opciones: {activo: true, desfase_ms: 1000}});
    await flush();
    assertCurrentTrackB(host);
  } finally {
    view.dispose();
  }
});
