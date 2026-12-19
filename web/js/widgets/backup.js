(function () {
  'use strict';

  LD.registerWidget({
    type: 'backup',
    name: 'Time Machine',
    icon: 'timeMachine',
    color: '#30b0c7',
    size: { w: 2, h: 1 },
    refresh: 30,
    permissions: ['backup'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'row');
      var backUp = LD.button(LD.t('Back Up Now'), 'btn small', start);
      var state = LD.el('div', 'backup-state ellipsis');
      head.appendChild(LD.el('div', 'widget-title grow', LD.t('Time Machine')));
      head.appendChild(backUp);
      root.appendChild(head);
      root.appendChild(state);
      ctx.el.appendChild(root);

      function lastText(last, today) {
        if (!last) { return LD.t('No backups yet'); }
        if (last.days >= 7) { return LD.t('Last backup {days} days ago', { days: last.days }); }
        return LD.t('Last backup {day} at {time}', { day: LD.dayLabel(last.day, today), time: LD.clockTime(last.time) });
      }

      function show(s) {
        backUp.disabled = !s.configured || s.running;
        if (!s.configured) {
          state.textContent = LD.t("Time Machine isn't set up on this Mac");
        } else if (s.running) {
          state.textContent = s.percent === null ? LD.t('Backing up…') : LD.t('Backing up… {percent}%', { percent: s.percent });
        } else {
          state.textContent = lastText(s.last, s.today);
        }
      }

      function start() {
        backUp.disabled = true;
        ctx.api('POST', '/api/backup', {}, function (err, s) {
          if (err) {
            LD.toast(err);
            backUp.disabled = false;
          } else {
            LD.toast(LD.t('Backup started'));
            show(s);
          }
        });
      }

      return {
        refresh: function (done) {
          ctx.api('GET', '/api/backup', null, function (err, s) {
            if (err) {
              state.textContent = err;
            } else {
              show(s);
            }
            done();
          });
        }
      };
    }
  });
})();
