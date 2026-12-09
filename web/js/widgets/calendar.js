(function () {
  'use strict';

  var DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

  function parseDay(iso) {
    var p = iso.split('-');
    return new Date(+p[0], +p[1] - 1, +p[2]);
  }

  function dayLabel(iso, today) {
    var diff = Math.round((parseDay(iso) - parseDay(today)) / 86400000);
    if (diff === 0) { return 'Today'; }
    if (diff === 1) { return 'Tomorrow'; }
    return DAYS[parseDay(iso).getDay()];
  }

  function time(hhmm, hour24) {
    if (hour24) { return hhmm; }
    var h = +hhmm.slice(0, 2);
    return (h % 12 || 12) + hhmm.slice(2) + (h < 12 ? ' AM' : ' PM');
  }

  LD.registerWidget({
    type: 'calendar',
    name: 'Calendar',
    size: { w: 2, h: 2 },
    refresh: 60,
    refreshChoices: [30, 60, 300],
    permissions: ['calendar'],
    settings: [
      { key: 'days', label: 'Show', type: 'select', 'default': 2, options: [
        { value: 1, label: 'Today' }, { value: 2, label: '2 Days' }, { value: 7, label: 'Week' }
      ] },
      { key: 'hour24', label: '24-Hour Time', type: 'checkbox', 'default': true }
    ],
    create: function (ctx) {
      var s = ctx.settings;
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'cal-head');
      var weekday = LD.el('div', 'cal-weekday');
      var date = LD.el('div', 'cal-date');
      var list = LD.el('div', 'list grow');
      head.appendChild(weekday);
      head.appendChild(date);
      root.appendChild(head);
      root.appendChild(list);
      ctx.el.appendChild(root);

      function show(d) {
        var today = parseDay(d.today);
        var lastDay = null;
        weekday.textContent = DAYS[today.getDay()].toUpperCase();
        date.textContent = today.getDate();
        LD.clear(list);
        if (!d.events.length) {
          list.appendChild(LD.el('div', 'widget-msg', s.days > 1 ? 'No upcoming events' : 'No more events today'));
          return;
        }
        LD.each(d.events, function (e) {
          if (s.days > 1 && e.day !== lastDay) {
            lastDay = e.day;
            list.appendChild(LD.el('div', 'cal-day', dayLabel(e.day, d.today)));
          }
          var row = LD.el('div', 'row cal-event');
          var bar = LD.el('div', 'cal-bar');
          var text = LD.el('div', 'grow');
          bar.style.backgroundColor = e.color || '#0a84ff';
          text.appendChild(LD.el('div', 'cal-title ellipsis', e.title));
          text.appendChild(LD.el('div', 'cal-time ellipsis',
            e.allDay ? 'All day' : time(e.from, s.hour24) + ' \u2013 ' + time(e.to, s.hour24)));
          row.appendChild(bar);
          row.appendChild(text);
          list.appendChild(row);
        });
      }

      return {
        refresh: function (done) {
          ctx.api('GET', '/api/calendar?days=' + s.days, null, function (err, data) {
            if (err) {
              LD.clear(list);
              list.appendChild(LD.el('div', 'widget-msg', err));
            } else {
              show(data);
            }
            done();
          });
        }
      };
    }
  });
})();
