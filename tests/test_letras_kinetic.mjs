import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const lyrics = require('../assets/letras.js');

const {
  PlaybackClock,
  activeLine,
  barLyricState,
  wordProgress,
  normalizePlayerKey,
  resolveOffsetSec,
  computeWordKineticState,
  computeLateralRowLayout,
  computeLineKineticState,
  partitionBalancedChunks,
  selectActiveChunk,
} = lyrics;

// Letra ficticia original creada solo para pruebas unitarias (sin obras protegidas)
const FICTIONAL_WORD_LINES = [
  {
    inicio: 1.0,
    fin: 4.2,
    texto: 'Brisa clara sobre el mar',
    palabras: [
      { texto: 'Brisa ', inicio: 1.0, fin: 1.6 },
      { texto: 'clara ', inicio: 1.6, fin: 2.3 },
      { texto: 'sobre ', inicio: 2.3, fin: 2.9 },
      { texto: 'el ', inicio: 2.9, fin: 3.3 },
      { texto: 'mar', inicio: 3.3, fin: 4.2 },
    ],
    fondo: {
      texto: 'calma azul',
      inicio: 3.2,
      fin: 4.1,
      palabras: [
        { texto: 'calma ', inicio: 3.2, fin: 3.65 },
        { texto: 'azul', inicio: 3.65, fin: 4.1 },
      ],
    },
  },
  {
    inicio: 5.0,
    fin: 8.4,
    texto: 'Cruza lento el horizonte sin perder la calma',
    alineacion: 'fin',
    palabras: [
      { texto: 'Cruza ', inicio: 5.0, fin: 5.5 },
      { texto: 'lento ', inicio: 5.5, fin: 6.0 },
      { texto: 'el ', inicio: 6.0, fin: 6.3 },
      { texto: 'horizonte ', inicio: 6.3, fin: 7.1 },
      { texto: 'sin ', inicio: 7.1, fin: 7.4 },
      { texto: 'perder ', inicio: 7.4, fin: 7.8 },
      { texto: 'la ', inicio: 7.8, fin: 8.0 },
      { texto: 'calma', inicio: 8.0, fin: 8.4 },
    ],
  },
];

const FICTIONAL_LINE_ONLY = [
  { inicio: 2.0, fin: 5.0, texto: 'Luz serena al amanecer', palabras: [] },
  { inicio: 5.5, fin: 8.5, texto: 'Pasos lentos por la ciudad', palabras: [] },
];

test('reproducción, entrada desde la derecha, reacomodo lateral y centrado final', () => {
  const line = FICTIONAL_WORD_LINES[0];
  const widths = [52, 54, 56, 26, 40]; // suma = 228 px
  const containerW = 360;

  // Al terminar de entrar la primera palabra (pos = 1.45), solo palabra 0 está visible y centrada
  const st1 = line.palabras.map((w) => computeWordKineticState(w, line.inicio, 1.45, { intensity: 'media' }));
  assert.equal(st1[0].reveal, 1);
  assert.equal(st1[1].reveal, 0);
  const lay1 = computeLateralRowLayout(widths, st1, containerW, { slidePx: 24 });
  assert.ok(Math.abs(lay1.anchorLeft - (containerW - widths[0]) / 2) < 0.01);

  // Cuando entra la segunda palabra (pos = 2.10), la palabra 0 se desplazó a la izquierda para acomodarla
  const st2 = line.palabras.map((w) => computeWordKineticState(w, line.inicio, 2.10, { intensity: 'media' }));
  assert.equal(st2[0].reveal, 1);
  assert.equal(st2[1].reveal, 1);
  const lay2 = computeLateralRowLayout(widths, st2, containerW, { slidePx: 24 });
  assert.ok(lay2.offsets[0] < lay1.offsets[0], 'La palabra anterior debe desplazarse a la izquierda');
  assert.ok(Math.abs(lay2.anchorLeft - (containerW - (widths[0] + widths[1])) / 2) < 0.01);

  // Al completarse todas las palabras (pos = 3.95), toda la frase termina exactamente centrada
  const stAll = line.palabras.map((w) => computeWordKineticState(w, line.inicio, 3.95, { intensity: 'media' }));
  const layAll = computeLateralRowLayout(widths, stAll, containerW, { slidePx: 24 });
  const totalW = widths.reduce((a, b) => a + b, 0);
  const expectedAnchor = (containerW - totalW) / 2;
  assert.ok(Math.abs(layAll.anchorLeft - expectedAnchor) < 0.01);
  assert.ok(Math.abs(layAll.offsets[0] - expectedAnchor) < 0.01);
  assert.ok(stAll[4].singing, 'La última palabra debe estar resaltándose progresivamente');
  assert.ok(stAll[4].progress > 0.5 && stAll[4].progress < 1);
});

test('duración de entrada adaptada a palabras rápidas para nunca retrasar la letra', () => {
  const fastWord = { texto: 'ya ', inicio: 2.0, fin: 2.12 }; // 120 ms
  const stEnd = computeWordKineticState(fastWord, 2.0, 2.12, { intensity: 'expresiva' });
  assert.equal(stEnd.reveal, 1);
  assert.equal(stEnd.progress, 1);
  assert.equal(stEnd.slideFactor, 0);
});

test('pausa congela el progreso y reanudación + cambio de velocidad siguen el reloj real', () => {
  const clock = new PlaybackClock();
  const wall0 = 1_700_000_000_000;
  clock.sample({ posicion_seg: 2.0, observado_en: wall0 / 1000, estado: 'Playing', velocidad: 1.0, duracion_seg: 60 }, 1000, wall0);
  assert.ok(Math.abs(clock.at(1500) - 2.5) < 0.02);

  // Pausa: congela exactamente en 2.5 s aunque avance el tiempo
  clock.sample({ posicion_seg: 2.5, observado_en: (wall0 + 500) / 1000, estado: 'Paused', velocidad: 1.0, duracion_seg: 60 }, 1500, wall0 + 500);
  assert.equal(clock.at(1500), 2.5);
  assert.equal(clock.at(4000), 2.5);

  // Reanudación con velocidad 1.5x
  clock.sample({ posicion_seg: 2.5, observado_en: (wall0 + 3000) / 1000, estado: 'Playing', velocidad: 1.5, duracion_seg: 60 }, 4000, wall0 + 3000);
  assert.ok(Math.abs(clock.at(5000) - 4.0) < 0.02);
});

test('cambio de pista descarta estado y respuestas tardías no retroceden el reloj', () => {
  const clock = new PlaybackClock();
  const wall0 = 1_700_000_100_000;
  clock.sample({ posicion_seg: 10.0, observado_en: wall0 / 1000, estado: 'Playing', velocidad: 1, duracion_seg: 120 }, 1000, wall0);
  // Respuesta tardía con observado_en anterior debe ser ignorada
  clock.sample({ posicion_seg: 6.0, observado_en: (wall0 - 2000) / 1000, estado: 'Playing', velocidad: 1, duracion_seg: 120 }, 1200, wall0 + 200);
  assert.ok(clock.at(1200) >= 10.1);

  // Cambio de pista limpia completamente el reloj
  clock.reset();
  assert.equal(clock.at(1300), null);

  // Posición no fiable (> 15 s de antigüedad) detiene la progresión
  clock.sample({ posicion_seg: 4.0, observado_en: (wall0 - 20_000) / 1000, estado: 'Playing', velocidad: 1, duracion_seg: 120 }, 1400, wall0);
  assert.equal(clock.at(1400), null);
});

test('salto temporal (seek) muestra estado actual sin reproducir entradas omitidas', () => {
  const line = FICTIONAL_WORD_LINES[0];
  const stJump = line.palabras.map((w) => computeWordKineticState(w, line.inicio, 3.0, { intensity: 'expresiva', instant: true }));
  assert.equal(stJump[0].reveal, 1);
  assert.equal(stJump[0].slideFactor, 0);
  assert.equal(stJump[3].reveal, 1);
  assert.equal(stJump[3].slideFactor, 0);
  assert.equal(stJump[4].reveal, 0);
  assert.equal(stJump[4].opacity, 0);
});

test('frases largas en barra compacta desplazan la ventana sin salirse del contenedor y dueto alinea a la derecha', () => {
  const line = FICTIONAL_WORD_LINES[1];
  const widths = [58, 52, 24, 96, 36, 62, 22, 60]; // suma = 410 px > 220 px
  const states = line.palabras.map((w) => computeWordKineticState(w, line.inicio, 7.6, { intensity: 'media' }));
  const lay = computeLateralRowLayout(widths, states, 220, { alignEnd: true, slidePx: 20 });
  assert.ok(lay.anchorLeft <= 0 && lay.anchorLeft >= 220 - lay.span, 'Debe mantenerse acotado dentro de la barra compacta');

  // Dueto corto alineado a la derecha
  const shortLay = computeLateralRowLayout([50, 50], [{ reveal: 1, slideFactor: 0 }, { reveal: 1, slideFactor: 0 }], 300, { alignEnd: true, slidePx: 20 });
  assert.equal(shortLay.anchorLeft, 200);
});

test('tiempos solo por línea no inventan sincronización por palabra y sin tiempos queda estático', () => {
  assert.equal(activeLine(FICTIONAL_LINE_ONLY, 3.5), 0);
  const barState = barLyricState(FICTIONAL_LINE_ONLY, 3.5);
  assert.equal(barState.words, null);
  const lst = computeLineKineticState(FICTIONAL_LINE_ONLY[0], 3.5, { intensity: 'media' });
  assert.equal(lst.reveal, 1);
  assert.ok(Math.abs(lst.progress - 0.5) < 0.01);

  // Sin tiempos (texto plano): barLyricState no inventa progresión
  const untimed = [{ inicio: null, fin: null, texto: 'Verso sin marcas de tiempo', palabras: [] }];
  assert.equal(activeLine(untimed, 4.0), -1);
  assert.equal(barLyricState(untimed, 4.0).text, '');
});

test('prefers-reduced-motion conserva sincronización y elimina desplazamientos', () => {
  const line = FICTIONAL_WORD_LINES[0];
  const widths = [52, 54, 56, 26, 40];
  const states = line.palabras.map((w) => computeWordKineticState(w, line.inicio, 1.95, { intensity: 'expresiva', reducedMotion: true }));
  for (const st of states) {
    assert.equal(st.slideFactor, 0);
    assert.equal(st.opacity, 1);
  }
  assert.equal(states[0].progress, 1);
  assert.ok(states[1].singing);
  assert.equal(states[2].progress, 0);
  const lay = computeLateralRowLayout(widths, states, 360, { reducedMotion: true, slidePx: 34 });
  assert.equal(lay.anchorLeft, (360 - 228) / 2);
});

test('compensación temporal por reproductor se aplica una sola vez', () => {
  assert.equal(normalizePlayerKey('Google Chrome'), 'chromium');
  assert.equal(normalizePlayerKey('Spotify'), 'spotify');
  assert.equal(normalizePlayerKey('firefox.instance99'), 'firefox');

  const opts = { desfase_ms: 400, desfases_reproductor: { spotify: -200, chromium: 150 } };
  // Para Spotify usa -200 ms (no suma +400 ms global)
  assert.equal(resolveOffsetSec(opts, 'Spotify', 0), -0.2);
  // Para Chrome usa +150 ms + ajuste por pista (+0.5 s)
  assert.ok(Math.abs(resolveOffsetSec(opts, 'Google Chrome', 0.5) - 0.65) < 1e-6);
  // Para un reproductor sin ajuste propio usa el global (+400 ms)
  assert.equal(resolveOffsetSec(opts, 'VLC', 0), 0.4);
});

test('versos largos se parten en bloques equilibrados y cambian al ritmo real', () => {
  // Verso corto: no se parte
  const shortChunks = partitionBalancedChunks([50, 50, 50], 260);
  assert.equal(shortChunks.length, 1);
  assert.equal(shortChunks[0].start, 0);
  assert.equal(shortChunks[0].end, 3);

  // Verso largo de 8 palabras (410 px) en contenedor de 240 px -> 2 bloques equilibrados (4 + 4), no 6 + 2
  const widths = [50, 52, 48, 54, 52, 50, 52, 52];
  const chunks = partitionBalancedChunks(widths, 240);
  assert.equal(chunks.length, 2);
  assert.equal(chunks[0].start, 0);
  assert.equal(chunks[0].end, 4);
  assert.equal(chunks[1].start, 4);
  assert.equal(chunks[1].end, 8);
  assert.ok(chunks[0].width <= 240 && chunks[1].width <= 240);

  // Selección con tiempos por palabra (cambia justo al iniciar la primera palabra del bloque 2)
  const words = FICTIONAL_WORD_LINES[1].palabras; // 8 palabras de 5.0 a 9.2 s; palabra 4 inicia en 7.1 s
  assert.equal(selectActiveChunk(chunks, words, 5.0, 9.2, 5.4), 0);
  assert.equal(selectActiveChunk(chunks, words, 5.0, 9.2, 6.8), 0);
  assert.equal(selectActiveChunk(chunks, words, 5.0, 9.2, 7.15), 1);
  // Seek hacia atrás vuelve inmediatamente al bloque 0
  assert.equal(selectActiveChunk(chunks, words, 5.0, 9.2, 5.6), 0);

  // Selección con tiempos solo por línea (proporcional al peso de cada bloque)
  assert.equal(selectActiveChunk(chunks, null, 10.0, 14.0, 11.2), 0);
  assert.equal(selectActiveChunk(chunks, null, 10.0, 14.0, 12.8), 1);
});
