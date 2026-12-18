(function () {
  'use strict';

  LD.registerWidget({
    type: 'quicksettings',
    name: 'Quick Settings',
    icon: 'sun',
    color: '#5856d6',
    size: { w: 2, h: 1 },
    refresh: 30,
    permissions: ['power', 'appearance'],
    settings: [
      { key: 'awakeFor', label: 'Keep Awake For', type: 'select', 'default': 60, options: [
        { value: 60, label: '1 Hour' }, { value: 180, label: '3 Hours' }, { value: 0, label: 'Until Turned Off' }
      ] }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var awakeNote = LD.el('div', 'qs-note ellipsis');
      var darkNote = LD.el('div', 'qs-note ellipsis');
      var awake = LD.toggle(false, function (on) {
        change('/api/awake', { on: on, minutes: ctx.settings.awakeFor }, showAwake, awake);
      });
      var dark = LD.toggle(false, function (on) {
        change('/api/appearance', { dark: on }, showDark, dark);
      });

      function row(label, note, toggle) {
        var r = LD.el('div', 'row between grow qs-row');
        var text = LD.el('div', 'grow');
        text.appendChild(LD.el('div', null, label));
        text.appendChild(note);
        r.appendChild(text);
        r.appendChild(toggle.el);
        root.appendChild(r);
      }

      row(LD.t('Keep Awake'), awakeNote, awake);
      row(LD.t('Dark Mode'), darkNote, dark);
      ctx.el.appendChild(root);

      function showAwake(d) {
        awake.set(d.on);
        if (!d.on) {
          awakeNote.textContent = LD.t('Sleeps as usual');
        } else {
          awakeNote.textContent = d.until ? LD.t('Until {time}', { time: LD.clockTime(d.until) }) : LD.t('Until turned off');
        }
      }

      function showDark(d) {
        dark.set(d.dark);
        darkNote.textContent = '';
      }

      // The switch moves at once; an error puts it back.
      function change(path, body, show, toggle) {
        ctx.api('POST', path, body, function (err, d) {
          if (err) {
            LD.toast(err);
            toggle.set(!toggle.get());
          } else {
            show(d);
          }
        });
      }

      return {
        refresh: function (done) {
          ctx.api('GET', '/api/awake', null, function (err, d) {
            if (err) { awakeNote.textContent = err; } else { showAwake(d); }
            ctx.api('GET', '/api/appearance', null, function (err2, d2) {
              if (err2) { darkNote.textContent = err2; } else { showDark(d2); }
              done();
            });
          });
        }
      };
    }
  });
})();
