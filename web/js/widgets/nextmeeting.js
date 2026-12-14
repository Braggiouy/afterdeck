(function () {
  'use strict';

  var EARLY = 2 * 60; // seconds before the start when Join turns green

  function duration(s) {
    var m = Math.max(1, Math.round(s / 60));
    if (m < 60) { return LD.t('{m} min', { m: m }); }
    return LD.t(m % 60 ? '{h} h {m} min' : '{h} h', { h: Math.floor(m / 60), m: m % 60 });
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
        LD.joinMeeting(current.id);
      }

      function show() {
        var now = (Date.now() + skew) / 1000;
        current = null;
        LD.each(events, function (e) {
          if (!current && !e.allDay && e.end > now) { current = e; }
        });
        if (!current) {
          bar.style.visibility = 'hidden';
          when.textContent = LD.t('Next Meeting');
          title.textContent = LD.t('No upcoming meetings');
          button.style.display = 'none';
          return;
        }
        var live = current.start - now <= EARLY;
        bar.style.visibility = 'visible';
        bar.style.backgroundColor = current.color || '#0a84ff';
        title.textContent = current.title;
        if (current.start <= now) {
          when.textContent = LD.t('Now \u00B7 ends at {time}', { time: LD.clockTime(current.to) });
        } else if (current.day !== today) {
          when.textContent = LD.t('Tomorrow at {time}', { time: LD.clockTime(current.from) });
        } else {
          when.textContent = LD.t('In {duration} \u00B7 {time}', { duration: duration(current.start - now), time: LD.clockTime(current.from) });
        }
        button.style.display = current.link ? '' : 'none';
        button.disabled = current.day !== today; // joinable any time today, not a day early
        button.className = 'btn next-btn' + (live ? ' join' : '');
        button.textContent = LD.t(button.disabled ? 'Upcoming' : 'Join');
      }

      var ticker = setInterval(show, 15000);

      return {
        refresh: function (done) {
          ctx.api('GET', '/api/calendar?days=2', null, function (err, data) {
            if (err) {
              when.textContent = LD.t('Next Meeting');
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
