/* Dominio de agenda y calendario mensual/compacto para TakiWidgets. */
((root) => {
  'use strict';

  function createAgendaModule({ state, transport, api, ui }) {
    const { demo, resize, renderAgenda } = api;
    const { $, make, dateKey, stripIds } = ui;

    function renderCompactCalendar() {
      const host = $('compact-calendar');
      if (!host) return;
      const focused = host.contains(document.activeElement) ? document.activeElement.dataset.date : null;
      const source = document.querySelector('#agenda-panel .calendar');
      if (!source) return;
      const clone = source.cloneNode(true);
      const prev = clone.querySelector('#calendar-prev');
      const next = clone.querySelector('#calendar-next');
      const today = clone.querySelector('#calendar-today');
      stripIds(clone);
      prev.addEventListener('click', () => {
        state.calendarMonth = new Date(state.calendarMonth.getFullYear(), state.calendarMonth.getMonth() - 1, 1);
        renderAgenda();
      });
      next.addEventListener('click', () => {
        state.calendarMonth = new Date(state.calendarMonth.getFullYear(), state.calendarMonth.getMonth() + 1, 1);
        renderAgenda();
      });
      today.addEventListener('click', () => {
        state.selectedDate = null;
        state.calendarMonth = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
        renderAgenda();
      });
      clone.querySelectorAll('.calendar-day').forEach((button) => {
        button.addEventListener('click', () => {
          state.selectedDate = button.dataset.date;
          renderAgenda();
        });
      });
      clone.addEventListener('keydown', (event) => {
        const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
        if (!delta || !event.target.dataset.date) return;
        event.preventDefault();
        const date = new Date(event.target.dataset.date + 'T12:00:00');
        date.setDate(date.getDate() + delta);
        state.calendarMonth = new Date(date.getFullYear(), date.getMonth(), 1);
        renderAgenda();
        host.querySelector(`[data-date="${dateKey(date)}"]`)?.focus();
      });
      host.replaceChildren(clone);
      if (focused) host.querySelector(`[data-date="${focused}"]`)?.focus();
      const list = $('compact-agenda-list');
      list.replaceChildren();
      const visible = state.selectedDate
        ? state.agendaItems.filter((item) => {
          const d = new Date(item.cuando);
          return !Number.isNaN(d.getTime()) && dateKey(d) === state.selectedDate;
        })
        : state.agendaItems;
      if (!visible.length) {
        list.append(make('p', 'compact-agenda-empty', state.selectedDate ? 'Sin recordatorios para este día.' : 'No tienes recordatorios pendientes.'));
      }
      for (const item of visible.slice(0, 2)) {
        list.append(make('p', 'compact-agenda-item', item.mensaje || item.titulo || 'Recordatorio'));
      }
      if (state.card === 'agenda') {
        $('compact-footnote').textContent = demo ? 'Demostración · agenda local ficticia' : 'Agenda local · rueda para cambiar de vista';
      }
      resize();
    }

    function renderCalendar(reminders) {
      state.agendaItems = reminders;
      const now = new Date();
      const day = state.selectedDate ? new Date(state.selectedDate + 'T12:00:00') : now;
      $('calendar-month').textContent = new Intl.DateTimeFormat('es-MX', { month: 'long', year: 'numeric' }).format(day);
      $('calendar-number').textContent = String(day.getDate());
      $('calendar-weekday').textContent = new Intl.DateTimeFormat('es-MX', { weekday: 'long' }).format(day);
      $('calendar-title').textContent = new Intl.DateTimeFormat('es-MX', { month: 'long', year: 'numeric' }).format(state.calendarMonth);
      $('agenda-title').textContent = state.selectedDate ? new Intl.DateTimeFormat('es-MX', { day: 'numeric', month: 'short' }).format(day) : 'Tus próximos momentos';
      $('calendar-today').textContent = state.selectedDate ? 'Ver todos' : 'Hoy';
      const markers = new Set(reminders.map((item) => new Date(item.cuando)).filter((d) => !Number.isNaN(d.getTime())).map(dateKey));
      const grid = $('calendar-days');
      const focused = grid.contains(document.activeElement) ? document.activeElement.dataset.date : null;
      grid.replaceChildren();
      const offset = (state.calendarMonth.getDay() + 6) % 7;
      for (let i = 0; i < offset; i++) {
        const blank = make('span', 'calendar-blank');
        blank.setAttribute('aria-hidden', 'true');
        grid.append(blank);
      }
      const count = new Date(state.calendarMonth.getFullYear(), state.calendarMonth.getMonth() + 1, 0).getDate();
      for (let n = 1; n <= count; n++) {
        const date = new Date(state.calendarMonth.getFullYear(), state.calendarMonth.getMonth(), n, 12);
        const key = dateKey(date);
        const button = make('button', 'calendar-day', n);
        button.type = 'button';
        button.dataset.date = key;
        button.setAttribute('aria-label', new Intl.DateTimeFormat('es-MX', { dateStyle: 'full' }).format(date) + (markers.has(key) ? ', con recordatorios' : ''));
        if (key === dateKey(now)) {
          button.classList.add('is-today');
          button.setAttribute('aria-current', 'date');
        }
        button.classList.toggle('selected', key === state.selectedDate);
        button.classList.toggle('has-reminders', markers.has(key));
        button.setAttribute('aria-pressed', String(key === state.selectedDate));
        button.addEventListener('click', () => {
          state.selectedDate = key;
          renderAgenda();
        });
        grid.append(button);
      }
      if (focused) grid.querySelector(`[data-date="${focused}"]`)?.focus();
      renderCompactCalendar();
      return state.selectedDate
        ? reminders.filter((item) => {
          const d = new Date(item.cuando);
          return !Number.isNaN(d.getTime()) && dateKey(d) === state.selectedDate;
        })
        : reminders;
    }

    function bindCalendarControls() {
      transport.listen($('calendar-prev'), 'click', () => {
        state.calendarMonth = new Date(state.calendarMonth.getFullYear(), state.calendarMonth.getMonth() - 1, 1);
        renderAgenda();
      });
      transport.listen($('calendar-next'), 'click', () => {
        state.calendarMonth = new Date(state.calendarMonth.getFullYear(), state.calendarMonth.getMonth() + 1, 1);
        renderAgenda();
      });
      transport.listen($('calendar-today'), 'click', () => {
        state.selectedDate = null;
        state.calendarMonth = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
        renderAgenda();
      });
      transport.listen($('calendar-days'), 'keydown', (event) => {
        const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
        if (!delta || !event.target.dataset.date) return;
        event.preventDefault();
        const date = new Date(event.target.dataset.date + 'T12:00:00');
        date.setDate(date.getDate() + delta);
        state.calendarMonth = new Date(date.getFullYear(), date.getMonth(), 1);
        renderAgenda();
        $('calendar-days').querySelector(`[data-date="${dateKey(date)}"]`)?.focus();
      });
    }

    return Object.freeze({
      renderCalendar,
      renderCompactCalendar,
      bindCalendarControls,
    });
  }

  const parts = root.__TakiWidgetsParts || (root.__TakiWidgetsParts = {});
  parts.agenda = Object.freeze({ createAgendaModule });
})(typeof globalThis !== 'undefined' ? globalThis : window);
