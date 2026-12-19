(function () {
  'use strict';

  LD.registerWidget({
    type: 'clipboard',
    name: 'Clipboard',
    icon: 'clipboard',
    color: '#5ac8fa',
    size: { w: 2, h: 2 },
    refresh: 0,
    permissions: ['clipboard'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var text = LD.el('textarea', 'grow clip-text');
      var buttons = LD.el('div', 'row clip-buttons');
      text.placeholder = LD.t('Type or paste here, or get the text copied on the Mac');
      buttons.appendChild(LD.button(LD.t('From Mac'), 'btn small grow', fromMac));
      buttons.appendChild(LD.button(LD.t('To Mac'), 'btn small grow', toMac));
      root.appendChild(LD.el('div', 'widget-title', LD.t('Clipboard')));
      root.appendChild(text);
      root.appendChild(buttons);
      ctx.el.appendChild(root);

      function fromMac() {
        ctx.api('GET', '/api/clipboard', null, function (err, data) {
          if (err) {
            LD.toast(err);
            return;
          }
          text.value = data.text;
        });
      }

      function toMac() {
        text.blur();
        ctx.api('POST', '/api/clipboard', { text: text.value }, function (err) {
          LD.toast(err || LD.t('Copied on your Mac'));
        });
      }

      return {};
    }
  });
})();
