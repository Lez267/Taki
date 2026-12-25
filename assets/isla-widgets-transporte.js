/* Transporte y ciclo de vida de peticiones, temporizadores, rAF y listeners para TakiWidgets. */
((root) => {
  'use strict';

  function createTransport() {
    let disposed = false;
    const seqs = new Map();
    const intervals = new Map();
    const namedTimeouts = new Map();
    const oneShotTimeouts = new Set();
    const namedFrames = new Map();
    const oneShotFrames = new Set();
    const listeners = [];

    function nextSeq(channel) {
      const next = (seqs.get(channel) || 0) + 1;
      seqs.set(channel, next);
      return next;
    }

    function begin(channel) {
      const seq = nextSeq(channel);
      return {
        channel,
        seq,
        isCurrent() {
          return !disposed && seqs.get(channel) === seq;
        },
      };
    }

    function invalidate(channel) {
      nextSeq(channel);
    }

    function setManagedInterval(key, fn, ms) {
      if (disposed) return false;
      clearManagedInterval(key);
      const id = setInterval(() => {
        if (disposed) {
          clearManagedInterval(key);
          return;
        }
        fn();
      }, ms);
      intervals.set(key, id);
      return true;
    }

    function clearManagedInterval(key) {
      const id = intervals.get(key);
      if (id !== undefined) {
        clearInterval(id);
        intervals.delete(key);
      }
    }

    function hasInterval(key) {
      return intervals.has(key);
    }

    function setManagedTimeout(key, fn, ms) {
      if (disposed) return false;
      clearManagedTimeout(key);
      const id = setTimeout(() => {
        namedTimeouts.delete(key);
        if (!disposed) fn();
      }, ms);
      namedTimeouts.set(key, id);
      return true;
    }

    function clearManagedTimeout(key) {
      const id = namedTimeouts.get(key);
      if (id !== undefined) {
        clearTimeout(id);
        namedTimeouts.delete(key);
      }
    }

    function scheduleTimeout(fn, ms) {
      if (disposed) return null;
      const id = setTimeout(() => {
        oneShotTimeouts.delete(id);
        if (!disposed) fn();
      }, ms);
      oneShotTimeouts.add(id);
      return id;
    }

    function requestNamedFrame(key, fn) {
      if (disposed) return false;
      cancelNamedFrame(key);
      const id = requestAnimationFrame((now) => {
        namedFrames.delete(key);
        if (!disposed) fn(now);
      });
      namedFrames.set(key, id);
      return true;
    }

    function cancelNamedFrame(key) {
      const id = namedFrames.get(key);
      if (id !== undefined) {
        cancelAnimationFrame(id);
        namedFrames.delete(key);
      }
    }

    function hasFrame(key) {
      return namedFrames.has(key);
    }

    function scheduleFrame(fn) {
      if (disposed) return null;
      const id = requestAnimationFrame((now) => {
        oneShotFrames.delete(id);
        if (!disposed) fn(now);
      });
      oneShotFrames.add(id);
      return id;
    }

    function listen(target, event, handler, options) {
      if (disposed || !target || typeof target.addEventListener !== 'function') return;
      target.addEventListener(event, handler, options);
      listeners.push({ target, event, handler, options });
    }

    function dispose() {
      if (disposed) return;
      disposed = true;
      for (const channel of seqs.keys()) nextSeq(channel);
      for (const id of intervals.values()) clearInterval(id);
      intervals.clear();
      for (const id of namedTimeouts.values()) clearTimeout(id);
      namedTimeouts.clear();
      for (const id of oneShotTimeouts) clearTimeout(id);
      oneShotTimeouts.clear();
      for (const id of namedFrames.values()) cancelAnimationFrame(id);
      namedFrames.clear();
      for (const id of oneShotFrames) cancelAnimationFrame(id);
      oneShotFrames.clear();
      for (const entry of listeners) {
        try {
          entry.target.removeEventListener(entry.event, entry.handler, entry.options);
        } catch {}
      }
      listeners.length = 0;
    }

    return Object.freeze({
      isDisposed: () => disposed,
      begin,
      invalidate,
      setInterval: setManagedInterval,
      clearInterval: clearManagedInterval,
      hasInterval,
      setTimeout: setManagedTimeout,
      clearTimeout: clearManagedTimeout,
      scheduleTimeout,
      requestFrame: requestNamedFrame,
      cancelFrame: cancelNamedFrame,
      hasFrame,
      scheduleFrame,
      listen,
      dispose,
    });
  }

  const parts = root.__TakiWidgetsParts || (root.__TakiWidgetsParts = {});
  parts.transporte = Object.freeze({ createTransport });
})(typeof globalThis !== 'undefined' ? globalThis : window);
