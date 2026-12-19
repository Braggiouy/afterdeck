(function () {
  'use strict';

  var ONCE = /^(\d{4})-(\d{1,2})-(\d{1,2})$/;
  var YEARLY = /^(\d{1,2})-(\d{1,2})$/;
  var DAY_MS = 86400000;

  function dayNumber(year, month, date) {
    return month >= 1 && month <= 12 && date >= 1 && date <= 31 ? Date.UTC(year, month - 1, date) / DAY_MS : null;
  }

  /** Days from today ('YYYY-MM-DD') until "YYYY-MM-DD", or until the next "MM-DD" for a date that comes every year.
   *  Negative once a one-off date has passed; null for a date it can't read. */
  LD.daysUntil = function (value, today) {
    var t = today.split('-');
    var now = dayNumber(+t[0], +t[1], +t[2]);
    var m = ONCE.exec(value);
    if (m) {
      var day = dayNumber(+m[1], +m[2], +m[3]);
      return day === null ? null : day - now;
    }
    m = YEARLY.exec(value);
    var next = m ? dayNumber(+t[0], +m[1], +m[2]) : null;
    if (next === null) { return null; }
    return next >= now ? next - now : dayNumber(+t[0] + 1, +m[1], +m[2]) - now;
  };

  LD.registerWidget({
    type: 'countdown',
    name: 'Countdowns',
    icon: 'hourglass',
    color: '#ff375f',
    size: { w: 2, h: 2 },
    refresh: 60,
    permissions: [],
    settings: [
      { key: 'dates', label: 'Dates, one per line: Name | 2027-03-14, or Name | 03-14 for every year', type: 'textarea',
        'default': 'New Year | 01-01' }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var list = LD.el('div', 'list grow');
      var shownFor = '';
      root.appendChild(LD.el('div', 'widget-title', LD.t('Countdowns')));
      root.appendChild(list);
      ctx.el.appendChild(root);
      LD.onTap(ctx.el, ctx.openSettings);

      function row(name, meta, count) {
        var item = LD.el('div', 'list-item row');
        var text = LD.el('div', 'grow item-text');
        text.appendChild(LD.el('div', 'ellipsis', name));
        text.appendChild(LD.el('div', 'item-meta ellipsis', meta));
        item.appendChild(text);
        if (count) { item.appendChild(count); }
        return item;
      }

      function count(days) {
        if (days === 0) { return LD.el('div', 'count-today', LD.t('Today')); }
        var box = LD.el('div', 'count');
        box.appendChild(LD.el('div', 'count-num', String(days)));
        box.appendChild(LD.el('div', 'item-meta', LD.t(days === 1 ? 'day' : 'days')));
        return box;
      }

      function render() {
        var today = LD.isoDay(LD.macWall());
        if (today === shownFor) { return; }
        shownFor = today;
        var t = LD.parseDay(today);
        var dates = [];
        var unread = [];
        LD.each(LD.parseLines(ctx.settings.dates || ''), function (line) {
          var days = LD.daysUntil(line.value, today);
          if (days === null) {
            unread.push(line.label);
          } else if (days >= 0) {
            dates.push({ name: line.label, days: days, on: new Date(t.getFullYear(), t.getMonth(), t.getDate() + days) });
          }
        });
        dates.sort(function (a, b) { return a.days - b.days; });
        LD.clear(list);
        LD.each(dates, function (d) {
          list.appendChild(row(d.name, LD.longDate(d.on.getDay(), d.on.getMonth(), d.on.getDate()), count(d.days)));
        });
        LD.each(unread, function (name) {
          list.appendChild(row(name, LD.t('Write the date as 2027-03-14, or 03-14 for every year')));
        });
        if (!list.firstChild) { LD.message(list, LD.t('Tap to add dates')); }
      }

      render();
      return {
        refresh: function (done) {
          render();
          done();
        }
      };
    }
  });
})();
