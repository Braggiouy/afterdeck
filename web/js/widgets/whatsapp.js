(function () {
  'use strict';

  function trim(s) { return s.replace(/^\s+|\s+$/g, ''); }

  // One "Name | +44 7700 900123" per line.
  function parse(text) {
    var chats = [];
    LD.each(text.split('\n'), function (line) {
      var parts = line.split('|');
      if (parts.length > 1 && trim(parts[1])) { chats.push({ name: trim(parts[0]) || trim(parts[1]), phone: trim(parts[1]) }); }
    });
    return chats;
  }

  LD.registerWidget({
    type: 'whatsapp',
    name: 'WhatsApp',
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
      var chats = parse(ctx.settings.chats || '');

      function open(chat) {
        ctx.api('POST', '/api/whatsapp', chat ? { phone: chat.phone } : {}, function (err) {
          LD.toast(err || (chat ? 'Opening ' + chat.name + ' on your Mac' : 'Opening WhatsApp on your Mac'));
        });
      }

      LD.realIcon(logo, { app: 'WhatsApp' });
      head.appendChild(logo);
      head.appendChild(LD.el('div', 'widget-title grow', 'WhatsApp'));
      head.appendChild(LD.button('Open', 'btn small', function () { open(null); }));
      root.appendChild(head);
      root.appendChild(list);
      ctx.el.appendChild(root);

      if (!chats.length) {
        list.appendChild(LD.el('div', 'widget-hint', 'Add favourite chats in this widget\u2019s settings. They open on your Mac.'));
      }
      LD.each(chats, function (chat) {
        var row = LD.button('', 'list-item row wa-chat', function () { open(chat); });
        row.appendChild(LD.el('div', 'wa-avatar row center', chat.name.charAt(0).toUpperCase()));
        row.appendChild(LD.el('div', 'grow ellipsis', chat.name));
        list.appendChild(row);
      });
      return {};
    }
  });
})();
