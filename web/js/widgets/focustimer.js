(function () {
  'use strict';

  var PHASES = { work: [LD.N('Focus'), '#ff375f'], rest: [LD.N('Break'), '#30d158'], idle: [LD.N('Ready'), '#ff375f'] };
  var LATE = 60000; // a phase that ended this long ago (the iPad was off) just stops, with no chime and no break

  function minutes(values) {
    return values.map(function (m) { return { value: m, label: LD.t('{n} min', { n: m }) }; });
  }

  LD.registerWidget({
    type: 'focustimer',
    name: 'Focus Timer',
    icon: 'hourglass',
    color: '#ff375f',
    size: { w: 2, h: 2 },
    refresh: 0,
    permissions: ['notes'],
    settings: [
      { key: 'work', label: 'Focus', type: 'select', 'default': 25, options: minutes([15, 25, 30, 45, 50, 60, 90]) },
      { key: 'rest', label: 'Break', type: 'select', 'default': 5, options: minutes([5, 10, 15, 20]) },
      { key: 'focus', label: 'Turn On Mac Focus', type: 'checkbox', 'default': true }
    ],
    create: function (ctx) {
      var s = ctx.settings;
      // Saved, so a reload keeps the session: { phase: 'work', 'rest' or null, end: Mac time in ms, day, done, focusOn }
      var state = { phase: null };
      var compact = ctx.size.h < 2; // one row high: the ring beside the button, and no title
      var root = LD.el('div', 'col fill');
      var middle = LD.el('div', (compact ? 'row' : 'col') + ' grow center');
      var size = compact ? Math.max(48, ctx.el.clientHeight - 84) :
        Math.max(70, Math.min(220, ctx.el.clientWidth - 48, ctx.el.clientHeight - 150));
      var ring = LD.ring(PHASES.work[1], size, '');
      var button = LD.button('', 'btn', toggle);
      ring.el.className = 'ring-cell'; // its own height, centred
      if (!compact) { root.appendChild(LD.el('div', 'widget-title', LD.t('Focus Timer'))); }
      middle.appendChild(ring.el);
      root.appendChild(middle);
      (compact ? middle : root).appendChild(button);
      ctx.el.appendChild(root);

      function today() { return LD.isoDay(LD.macWall()); }

      function save() {
        ctx.api('POST', '/api/data?id=' + ctx.id, { value: state }, function (err) {
          if (err) { LD.toast(err); }
        });
      }

      /** Mac Focus on until the session ends. The agent leaves Focus alone when it was on already, and says so. */
      function focusOn() {
        if (!s.focus) { return; }
        ctx.api('POST', '/api/notifications', { action: 'focus-until', end: state.end / 1000 }, function (err, data) {
          if (err) { return; } // Focus is optional: notifications turned off, or Focus not set up
          state.focusOn = data.focus;
          save();
        });
      }

      function focusOff() {
        if (!state.focusOn) { return; }
        state.focusOn = false;
        ctx.api('POST', '/api/notifications', { action: 'focus', on: false }, function () {});
      }

      function start(phase) {
        state.phase = phase;
        state.end = LD.macNow() + (phase === 'work' ? s.work : s.rest) * 60000;
        if (phase === 'work') { focusOn(); }
        save();
        render();
      }

      function stop() {
        focusOff();
        state.phase = null;
        save();
        render();
      }

      function toggle() {
        if (state.phase) { stop(); } else { start('work'); }
      }

      function finish() {
        var late = LD.macNow() - state.end > LATE;
        var worked = state.phase === 'work';
        state.focusOn = false; // the agent turns it off at the end by itself
        if (worked) {
          if (state.day !== today()) {
            state.day = today();
            state.done = 0;
          }
          state.done += 1;
        }
        if (!late) { LD.chime(); }
        if (worked && !late) {
          start('rest');
        } else {
          stop();
        }
      }

      function render() {
        var phase = state.phase;
        var total = (phase === 'rest' ? s.rest : s.work) * 60000;
        var left = phase ? Math.max(0, state.end - LD.macNow()) : total;
        var secs = Math.ceil(left / 1000);
        var done = state.day === today() ? state.done : 0;
        var shown = PHASES[phase || 'idle'];
        ring.relabel(LD.t(shown[0]), shown[1]);
        ring.set(100 * left / total, Math.floor(secs / 60) + ':' + LD.pad2(secs % 60), done ? LD.t('{n} today', { n: done }) : '');
        button.textContent = LD.t(phase ? 'Stop' : 'Start');
        button.className = (phase ? 'btn' : 'btn primary') + (compact ? ' grow' : '');
      }

      function tick() {
        if (state.phase && LD.macNow() >= state.end) { finish(); } else { render(); }
      }

      ctx.api('GET', '/api/data?id=' + ctx.id, null, function (err, data) {
        if (!err && data.value) { state = data.value; }
        tick();
      });
      render();
      var ticker = setInterval(tick, 1000);
      return { destroy: function () { clearInterval(ticker); } };
    }
  });
})();
