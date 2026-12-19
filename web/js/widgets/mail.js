(function () {
  'use strict';

  LD.registerWidget({
    type: 'mail',
    name: 'Unread Mail',
    icon: 'envelope',
    color: '#0a84ff',
    size: { w: 2, h: 3 },
    refresh: 60,
    refreshChoices: [30, 60, 300],
    permissions: ['mail'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'row between');
      var count = LD.el('div', 'widget-title');
      var accounts = LD.el('div', 'item-meta ellipsis');
      var list = LD.el('div', 'list grow');
      var isNew = LD.changed();
      head.appendChild(LD.el('div', 'widget-title', LD.t('Unread Mail')));
      head.appendChild(count);
      root.appendChild(head);
      root.appendChild(accounts);
      root.appendChild(list);
      ctx.el.appendChild(root);

      function open(message) {
        ctx.api('POST', '/api/mail/open', { id: message.id }, function (err) {
          LD.toast(err || LD.t('Opening on your Mac'));
          load();
        });
      }

      function row(message, today) {
        var item = LD.el('div', 'list-item');
        var text = LD.el('div', 'item-text');
        var top = LD.el('div', 'row');
        top.appendChild(LD.el('div', 'grow ellipsis mail-sender', message.sender));
        top.appendChild(LD.el('div', 'item-meta', LD.dayTime(message.day, message.time, today)));
        text.appendChild(top);
        text.appendChild(LD.el('div', 'ellipsis', message.subject || LD.t('No subject')));
        text.appendChild(LD.el('div', 'item-meta ellipsis', message.account));
        item.appendChild(text);
        LD.onTap(item, function () { open(message); });
        return item;
      }

      function show(data) {
        if (!isNew(data)) { return; }
        count.textContent = data.running ? data.total : '';
        accounts.textContent = data.running && data.accounts.length > 1 ? data.accounts.map(function (a) {
          return a.name + ' ' + a.unread;
        }).join(' · ') : '';
        if (!data.running) {
          LD.message(list, LD.t('Mail isn\'t open on your Mac'));
        } else if (!data.latest.length) {
          LD.message(list, LD.t('No unread mail'));
        } else {
          LD.clear(list);
          LD.each(data.latest, function (m) { list.appendChild(row(m, data.today)); });
        }
      }

      function load(done) {
        LD.refreshList('/api/mail', list, isNew, show, done);
      }

      return { refresh: load };
    }
  });
})();
