(function () {
  'use strict';

  LD.registerWidget({
    type: 'notifications',
    name: 'Notifications',
    icon: 'bell',
    color: '#ff9f0a',
    size: { w: 2, h: 4 },
    refresh: 0, // live
    permissions: ['notifications'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'row between');
      var list = LD.el('div', 'list grow');
      var focusRow = LD.el('div', 'row between notif-focus');
      var focusOn = false;
      var focusReady = false;
      var focus = LD.toggle(false, function (on) {
        if (!focusReady) {
          focus.set(false);
          LD.alert(LD.t('Set Up Focus?'), LD.t('Focus is switched with two Shortcuts on your Mac. Click "Add Shortcut" on both prompts that open there.'), [
            { label: LD.t('Cancel'), style: 'cancel' },
            { label: LD.t('Set Up'), onTap: function () {
              ctx.api('POST', '/api/notifications', { action: 'setup-focus' }, function (err) {
                LD.toast(err || LD.t('Check your Mac'));
              });
            } }
          ]);
          return;
        }
        ctx.api('POST', '/api/notifications', { action: 'focus', on: on }, function (err, d) {
          if (err) {
            LD.toast(err);
            focus.set(focusOn);
          } else {
            show(d);
          }
        });
      });
      var clearButton = LD.button(LD.t('Clear'), 'btn plain', function () {
        ctx.api('POST', '/api/notifications', { action: 'dismiss' }, function (err, d) {
          if (err) { LD.toast(err); } else { show(d); }
        });
      });

      head.appendChild(LD.el('div', 'widget-title', LD.t('Notifications')));
      head.appendChild(clearButton);
      focusRow.appendChild(LD.el('div', null, LD.t('Focus')));
      focusRow.appendChild(focus.el);
      root.appendChild(head);
      root.appendChild(focusRow);
      root.appendChild(list);
      ctx.el.appendChild(root);

      function show(d) {
        if (d.error) { return; }
        focusOn = d.focus;
        focusReady = d.focusReady;
        focus.set(focusOn);
        clearButton.style.visibility = d.items.length ? 'visible' : 'hidden';
        LD.clear(list);
        if (!d.items.length) {
          list.appendChild(LD.el('div', 'widget-msg', LD.t('No Notifications')));
          list.appendChild(LD.el('div', 'widget-hint', LD.t('Meeting reminders, low battery and alerts from your scripts show up here.')));
          return;
        }
        LD.each(d.items, function (n) {
          list.appendChild(LD.notificationCard(n, function () {
            ctx.api('POST', '/api/notifications', { action: 'dismiss', id: n.id }, function (err, data) {
              if (!err) { show(data); }
            });
          }));
        });
      }

      ctx.subscribe('notifications', show);
      return {};
    }
  });
})();
