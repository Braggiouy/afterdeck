(function () {
  'use strict';

  var TAP_MS = 250; // a touch this short that didn't move is a click
  var TAP_SLOP = 8;
  var DOUBLE_MS = 400; // a second tap this soon is a double click
  var KEYS = [['esc', 'escape'], ['tab', 'tab'], ['\u2190', 'left'], ['\u2191', 'up'], ['\u2193', 'down'], ['\u2192', 'right']];

  /** Where the fingers are, on average: a finger landing or lifting moves it, so each change starts afresh. */
  function centre(touches) {
    var x = 0;
    var y = 0;
    for (var i = 0; i < touches.length; i += 1) {
      x += touches[i].pageX;
      y += touches[i].pageY;
    }
    return { x: x / touches.length, y: y / touches.length };
  }

  LD.registerWidget({
    type: 'trackpad',
    name: 'Trackpad',
    icon: 'trackpad',
    color: '#5e5ce6',
    size: { w: 3, h: 3 },
    refresh: 0,
    permissions: ['trackpad'],
    settings: [
      { key: 'speed', label: 'Pointer Speed', type: 'select', 'default': 2, options: [
        { value: 1, label: 'Slow' }, { value: 2, label: 'Normal' }, { value: 3, label: 'Fast' }
      ] }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var pad = LD.el('div', 'trackpad grow col center');
      var hint = LD.el('div', 'trackpad-hint', LD.t('One finger moves, two scroll. Tap to click, tap with two fingers for a right click.'));
      var keys = LD.el('div', 'row trackpad-keys');
      var input = LD.el('input', 'grow trackpad-input');
      var moves = { move: [0, 0], scroll: [0, 0] };
      var clicks = [];
      var busy = false;
      var typing = [];
      var typingBusy = false;
      var touch = null;
      var lastTap = 0;
      var lastError = null;

      input.type = 'text';
      input.placeholder = LD.t('Type on the Mac');
      input.setAttribute('autocapitalize', 'off');
      input.setAttribute('autocorrect', 'off');
      input.setAttribute('spellcheck', 'false');
      pad.appendChild(hint);
      keys.appendChild(input);
      LD.each(ctx.size.w < 3 ? KEYS.slice(0, 2) : KEYS, function (k) { // the arrows need three columns
        keys.appendChild(LD.button(k[0], 'btn small', function () { type({ key: k[1] }); }));
      });
      root.appendChild(pad);
      root.appendChild(keys);
      ctx.el.appendChild(root);

      function answered(err) {
        if (err && err !== lastError) {
          LD.toast(err);
          hint.textContent = err; // the Accessibility setting to turn on, when that's what is missing
        }
        lastError = err;
      }

      // One request at a time: moves and scrolls add up meanwhile, so a slow network just makes bigger steps.
      function flush() {
        if (busy) { return; }
        var body = null;
        LD.each(['move', 'scroll'], function (kind) {
          var d = moves[kind];
          if (!body && (Math.round(d[0]) || Math.round(d[1]))) {
            body = { action: kind, dx: Math.round(d[0]), dy: Math.round(d[1]) };
            moves[kind] = [0, 0];
          }
        });
        body = body || clicks.shift();
        if (!body) { return; }
        busy = true;
        ctx.api('POST', '/api/trackpad', body, function (err) {
          busy = false;
          answered(err);
          flush();
        });
      }

      function type(item) {
        var last = typing[typing.length - 1];
        if (item.text && last && last.text) { last.text += item.text; } else { typing.push(item); }
        sendTyping();
      }

      function sendTyping() {
        if (typingBusy || !typing.length) { return; }
        typingBusy = true;
        ctx.api('POST', '/api/keyboard', typing.shift(), function (err) {
          typingBusy = false;
          answered(err);
          sendTyping();
        });
      }

      function tap(fingers) {
        var now = Date.now();
        var double = fingers === 1 && now - lastTap < DOUBLE_MS;
        lastTap = double ? 0 : now;
        clicks.push({ action: 'click', button: fingers > 1 ? 'right' : 'left', count: double ? 2 : 1 });
        flush();
      }

      // Touches stay here: no page swipes, no scrolling the dashboard.
      pad.addEventListener('touchstart', function (e) {
        e.preventDefault();
        e.stopPropagation();
        if (document.activeElement === input) { input.blur(); }
        var at = centre(e.touches);
        if (!touch) {
          touch = { start: Date.now(), fingers: 0, moved: false, ox: at.x, oy: at.y };
        }
        touch.fingers = Math.max(touch.fingers, e.touches.length);
        touch.x = at.x;
        touch.y = at.y;
      }, false);

      pad.addEventListener('touchmove', function (e) {
        e.preventDefault();
        if (!touch) { return; }
        var at = centre(e.touches);
        var dx = at.x - touch.x;
        var dy = at.y - touch.y;
        touch.x = at.x;
        touch.y = at.y;
        if (!touch.moved && Math.abs(at.x - touch.ox) < TAP_SLOP && Math.abs(at.y - touch.oy) < TAP_SLOP) { return; }
        touch.moved = true;
        if (e.touches.length > 1) {
          moves.scroll[0] += dx;
          moves.scroll[1] += dy;
        } else {
          // Faster swipes go further, as on a Mac trackpad.
          var gain = ctx.settings.speed * (0.6 + Math.min(Math.sqrt(dx * dx + dy * dy), 40) / 20);
          moves.move[0] += dx * gain;
          moves.move[1] += dy * gain;
        }
        flush();
      }, false);

      function end(e) {
        e.preventDefault();
        if (!touch) { return; }
        if (e.touches.length) {
          var at = centre(e.touches);
          touch.x = at.x;
          touch.y = at.y;
          return;
        }
        if (!touch.moved && Date.now() - touch.start < TAP_MS) { tap(touch.fingers); }
        touch = null;
      }
      pad.addEventListener('touchend', end, false);
      pad.addEventListener('touchcancel', end, false);

      input.addEventListener('input', function () {
        if (input.value) { type({ text: input.value }); }
        input.value = '';
      }, false);
      input.addEventListener('keydown', function (e) {
        var key = { 8: 'delete', 13: 'return' }[e.keyCode];
        if (key && !input.value) {
          e.preventDefault();
          type({ key: key });
        }
      }, false);

      return {};
    }
  });
})();
