(function () {
  'use strict';

  LD.registerWidget({
    type: 'whatsapp',
    name: 'WhatsApp',
    icon: 'chat',
    color: '#25d366',
    size: { w: 2, h: 2 },
    refresh: 0,
    permissions: ['whatsapp'],
    settings: [
      { key: 'chats', label: 'Favourite chats, one per line: Name | Phone number with country code', type: 'textarea', 'default': '' }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'row wa-head');
      var logo = LD.el('div', 'wa-logo row center', 'W');
      var list = LD.el('div', 'list grow');
      var chats = LD.parseLines(ctx.settings.chats || ''); // one "Name | +44 7700 900123" per line

      function open(chat) {
        ctx.api('POST', '/api/whatsapp', chat ? { phone: chat.value } : {}, function (err) {
          LD.toast(err || (chat ? LD.t('Opening {name} on your Mac', { name: chat.label }) : LD.t('Opening WhatsApp on your Mac')));
        });
      }

      LD.realIcon(logo, { app: 'WhatsApp' });
      head.appendChild(logo);
      head.appendChild(LD.el('div', 'widget-title grow', 'WhatsApp'));
      head.appendChild(LD.button(LD.t('Open'), 'btn small', function () { open(null); }));
      root.appendChild(head);
      root.appendChild(list);
      ctx.el.appendChild(root);

      if (!chats.length) {
        list.appendChild(LD.el('div', 'widget-hint', LD.t('Add favourite chats in this widget\u2019s settings. They open on your Mac.')));
      }
      LD.each(chats, function (chat) {
        var row = LD.button('', 'list-item row wa-chat', function () { open(chat); });
        row.appendChild(LD.el('div', 'wa-avatar row center', chat.label.charAt(0).toUpperCase()));
        row.appendChild(LD.el('div', 'grow ellipsis', chat.label));
        list.appendChild(row);
      });
      return {};
    }
  });
})();
