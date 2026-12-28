(function () {
  'use strict';

  var KEEP = 400; // days remembered per habit: enough for a streak of over a year

  /** Days in a row a habit was done, up to today. Not done yet today still counts the run that ended yesterday. */
  LD.habitStreak = function (days, today) {
    var ages = {};
    LD.each(days, function (day) { ages[LD.daysBetween(day, today)] = true; });
    var start = ages[0] ? 0 : 1;
    var n = 0;
    while (ages[start + n]) { n += 1; }
    return n;
  };

  LD.registerWidget({
    type: 'habits',
    name: 'Habits',
    icon: 'flame',
    color: '#ff9f0a',
    size: { w: 2, h: 3 },
    refresh: 60,
    permissions: ['notes'],
    settings: [
      { key: 'habits', label: 'Habits, one per line', type: 'textarea', 'default': 'Drink water\nGo for a walk\nRead' }
    ],
    create: function (ctx) {
      var habits = LD.parseLines(ctx.settings.habits || '').map(function (line) { return line.value; });
      var done = {}; // saved: habit name -> the days it was done, newest first
      var saving = false;
      var root = LD.el('div', 'col fill habits');
      var head = LD.el('div', 'row between');
      var title = LD.el('div', 'rem-title ellipsis', LD.t('Habits'));
      var count = LD.el('div', 'rem-count');
      var list = LD.el('div', 'list grow');
      head.appendChild(title);
      head.appendChild(count);
      root.appendChild(head);
      root.appendChild(list);
      ctx.el.appendChild(root);
      LD.onTap(title, ctx.openSettings);

      function today() { return LD.isoDay(LD.macWall()); }

      function toggle(name) {
        var day = today();
        var days = (done[name] || []).filter(function (d) { return d !== day; });
        if (days.length === (done[name] || []).length) { days.unshift(day); }
        done[name] = days.slice(0, KEEP);
        render();
        saving = true;
        ctx.api('POST', '/api/data?id=' + ctx.id, { value: done }, function (err) {
          saving = false;
          if (err) { LD.toast(err); }
        });
      }

      function render() {
        var day = today();
        var ticked = 0;
        LD.clear(list);
        if (!habits.length) {
          count.textContent = '';
          LD.message(list, LD.t('Add habits in the widget settings'));
          return;
        }
        LD.each(habits, function (name) {
          var days = done[name] || [];
          var isDone = days[0] === day;
          var streak = LD.habitStreak(days, day);
          var row = LD.el('div', 'list-item row rem-item' + (isDone ? ' done' : ''));
          if (isDone) { ticked += 1; }
          var check = LD.el('div', 'rem-check row' + (isDone ? ' done' : ''));
          check.appendChild(LD.icon(isDone ? 'checkCircle' : 'circle', 24));
          row.appendChild(check);
          row.appendChild(LD.itemText(name, streak ? LD.t('Streak: {n}', { n: streak }) : ''));
          LD.onTap(row, function () { toggle(name); });
          list.appendChild(row);
        });
        count.textContent = ticked + '/' + habits.length;
      }

      render();
      return {
        refresh: function (finished) {
          if (saving) {
            finished();
            return;
          }
          ctx.api('GET', '/api/data?id=' + ctx.id, null, function (err, data) {
            if (!err && !saving) { done = data.value || {}; }
            render(); // also moves on to a new day after midnight
            finished();
          });
        }
      };
    }
  });
})();
