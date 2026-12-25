import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const src = fs.readFileSync(path.join(__dirname, '..', 'assets', 'text-transition.js'), 'utf8');

function loadModule() {
  const ctx = {
    globalThis: {},
    Intl,
    Math,
    Number,
    String,
    Array,
    Object,
    Map,
    Set,
    WeakMap,
    Uint16Array,
    Uint8Array,
    RegExp,
    Boolean,
  };
  ctx.globalThis = ctx;
  vm.runInNewContext(src, ctx);
  return ctx.TakiTextTransition;
}

const mod = loadModule();

test('segmentGraphemes conserva acentos, espacios y emojis compuestos', () => {
  assert.deepEqual(Array.from(mod.segmentGraphemes('Diseño')), ['D', 'i', 's', 'e', 'ñ', 'o']);
  assert.deepEqual(Array.from(mod.segmentGraphemes('Música · DJ')), ['M', 'ú', 's', 'i', 'c', 'a', ' ', '·', ' ', 'D', 'J']);
  const emoji = Array.from(mod.segmentGraphemes('A👩‍🚀B'));
  assert.equal(emoji.length, 3);
  assert.equal(emoji[0], 'A');
  assert.equal(emoji[2], 'B');
});

test('matchGraphemes asocia letras compartidas sin cruzar repeticiones arbitrariamente', () => {
  const from = mod.segmentGraphemes('Diseño');
  const to = mod.segmentGraphemes('Ajustes');
  const res = mod.matchGraphemes(from, to);

  // 's' y 'e' compartidas deben mantener orden relativo (s antes que e)
  const pairs = res.shared.map((p) => `${from[p.from]}:${p.from}->${p.to}`);
  assert.ok(pairs.includes('s:2->3'), `esperaba emparejar s, obtuvo ${pairs.join(', ')}`);
  assert.ok(pairs.includes('e:3->5'), `esperaba emparejar e, obtuvo ${pairs.join(', ')}`);

  // Sin índices duplicados
  const usedFrom = new Set(res.shared.map((p) => p.from));
  const usedTo = new Set(res.shared.map((p) => p.to));
  assert.equal(usedFrom.size, res.shared.length);
  assert.equal(usedTo.size, res.shared.length);

  // Cobertura completa de origen y destino
  assert.equal(res.shared.length + res.exiting.length, from.length);
  assert.equal(res.shared.length + res.entering.length, to.length);
});

test('matchGraphemes mantiene estables letras repetidas como banana -> ananas o Agenda -> Ajustes', () => {
  const from = mod.segmentGraphemes('banana');
  const to = mod.segmentGraphemes('ananas');
  const res = mod.matchGraphemes(from, to);

  // 'anana' (5 letras) debe emparejarse en orden creciente estricto sin cruces
  assert.equal(res.shared.length, 5);
  for (let i = 1; i < res.shared.length; i++) {
    assert.ok(res.shared[i].from > res.shared[i - 1].from);
    assert.ok(res.shared[i].to > res.shared[i - 1].to);
  }
  assert.equal(res.exiting.length, 1);
  assert.equal(res.entering.length, 1);
});

test('matchGraphemes distingue correctamente acentos y espacios', () => {
  const from = mod.segmentGraphemes('Música');
  const to = mod.segmentGraphemes('Clima');
  const res = mod.matchGraphemes(from, to);
  const chars = res.shared.map((p) => p.char);
  assert.ok(chars.includes('i'));
  assert.ok(chars.includes('a'));
  assert.ok(!chars.includes('ú'));
});

test('shouldUseWholeText usa transición de texto completo en scripts complejos o títulos muy largos', () => {
  const shortA = mod.segmentGraphemes('Diseño');
  const shortB = mod.segmentGraphemes('Ajustes');
  assert.equal(mod.shouldUseWholeText('Diseño', 'Ajustes', shortA, shortB), false);

  const longText = 'Configuración avanzada del panel principal de navegación en escritorio';
  const longG = mod.segmentGraphemes(longText);
  assert.equal(mod.shouldUseWholeText('Diseño', longText, shortA, longG), true);

  const arabic = 'مرحبا';
  assert.equal(mod.shouldUseWholeText('Diseño', arabic, shortA, mod.segmentGraphemes(arabic)), true);

  assert.equal(mod.shouldUseWholeText('', 'Notas', [], mod.segmentGraphemes('Notas')), true);
});

test('matchGraphemes maneja texto idéntico con 100% caracteres compartidos y cero salidas/entradas', () => {
  const g = mod.segmentGraphemes('Temporizador');
  const res = mod.matchGraphemes(g, g);
  assert.equal(res.shared.length, g.length);
  assert.equal(res.exiting.length, 0);
  assert.equal(res.entering.length, 0);
  for (const item of res.shared) {
    assert.equal(item.from, item.to);
  }
});

test('matchGraphemes distingue mayúsculas de minúsculas y frases largas usan transición completa', () => {
  const from = mod.segmentGraphemes('Música');
  const to = mod.segmentGraphemes('Clima');
  const res = mod.matchGraphemes(from, to);
  // M mayúscula no debe transformarse bruscamente en m minúscula
  assert.ok(!res.shared.some((p) => p.char === 'm' || p.char === 'M'));
  // Frases de varias palabras (subtítulos) usan transición de bloque limpio
  const subA = 'Conversación en vivo';
  const subB = 'Calendario y recordatorios';
  assert.equal(mod.shouldUseWholeText(subA, subB, mod.segmentGraphemes(subA), mod.segmentGraphemes(subB)), true);
});

