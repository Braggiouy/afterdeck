(function () {
  'use strict';

  var EARLY = 2 * 60; // seconds before the start when Join becomes available

  function duration(s) {
    var m = Math.max(1, Math.round(s / 60));
    return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h' + (m % 60 ? ' ' + m % 60 + ' min' : '');
  }

  LD.registerWidget({
    type: 'nextmeeting',
    name: 'Next Meeting',
    icon: 'video',
    color: '#30b0c7',
    size: { w: 2, h: 1 },
    refresh: 60,
    permissions: ['calendar'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'row fill next-meet');
      var bar = LD.el('div', 'cal-bar');
      var text = LD.el('div', 'grow next-text');
      var when = LD.el('div', 'next-when ellipsis');
      var title = LD.el('div', 'cal-title ellipsis');
      var button = LD.button('', 'btn next-btn', join);
      var events = [];
      var today = '';
      var skew = 0; // Mac clock minus iPad clock, in ms
      var current = null;

      text.appendChild(when);
      text.appendChild(title);
      root.appendChild(bar);
      root.appendChild(text);
      root.appendChild(button);
      ctx.el.appendChild(root);

      function join() {
        if (!current || button.disabled) { return; }
        ctx.api('POST', '/api/meeting/join', { id: current.id }, function (err, d) {
          LD.toast(err || 'Opening on your Mac' + (d.focus ? ' \u00B7 Focus on' : '') + (d.paused ? ' \u00B7 Music paused' : ''));
        });
      }

      function show() {
        var now = (Date.now() + skew) / 1000;
        current = null;
        LD.each(events, function (e) {
          if (!current && !e.allDay && e.end > now) { current = e; }
        });
        if (!current) {
          bar.style.visibility = 'hidden';
          when.textContent = 'Next Meeting';
          title.textContent = 'No upcoming meetings';
          button.style.display = 'none';
          return;
        }
        var live = current.start - now <= EARLY;
        bar.style.visibility = 'visible';
        bar.style.backgroundColor = current.color || '#0a84ff';
        title.textContent = current.title;
        if (current.start <= now) {
          when.textContent = 'Now \u00B7 ends at ' + current.to;
        } else if (current.day !== today) {
          when.textContent = 'Tomorrow at ' + current.from;
        } else {
          when.textContent = 'In ' + duration(current.start - now) + ' \u00B7 ' + current.from;
        }
        button.style.display = current.link ? '' : 'none';
        button.disabled = !live;
        button.className = 'btn next-btn' + (live ? ' join' : '');
        button.textContent = live ? 'Join' : 'Upcoming';
      }

      var ticker = setInterval(show, 15000);

      return {
        refresh: function (done) {
          ctx.api('GET', '/api/calendar?days=2', null, function (err, data) {
            if (err) {
              when.textContent = 'Next Meeting';
              title.textContent = err;
              button.style.display = 'none';
            } else {
              events = data.events;
              today = data.today;
              skew = data.now * 1000 - Date.now();
              show();
            }
            done();
          });
        },
        destroy: function () { clearInterval(ticker); }
      };
    }
  });
})();
