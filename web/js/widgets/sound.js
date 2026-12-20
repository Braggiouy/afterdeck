(function () {
  'use strict';

  LD.registerWidget({
    type: 'sound',
    name: 'Sound Output',
    icon: 'headphones',
    color: '#ff2d55',
    size: { w: 2, h: 2 },
    refresh: 0, // live
    permissions: ['volume'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var list = LD.el('div', 'list grow');
      var isNew = LD.changed();
      root.appendChild(LD.el('div', 'widget-title', LD.t('Sound Output')));
      root.appendChild(list);
      ctx.el.appendChild(root);

      function choose(output) {
        if (output.current) { return; }
        ctx.api('POST', '/api/sound/output', { uid: output.uid }, function (err, data) {
          if (err) { LD.toast(err); } else { show(data); }
        });
      }

      function row(output) {
        var item = LD.el('div', 'list-item row sound-row' + (output.current ? ' current' : ''));
        var icon = LD.el('div', 'sound-icon');
        icon.appendChild(LD.icon(output.kind, 20));
        item.appendChild(icon);
        item.appendChild(LD.el('div', 'grow ellipsis', output.name));
        if (output.current) { item.appendChild(LD.icon('check', 18)); }
        LD.onTap(item, function () { choose(output); });
        return item;
      }

      function show(data) {
        if (data.error) {
          isNew.reset();
          LD.message(list, LD.errorText(data));
          return;
        }
        if (!isNew(data.outputs)) { return; }
        LD.clear(list);
        LD.each(data.outputs, function (output) { list.appendChild(row(output)); });
      }

      ctx.subscribe('outputs', show);
      return {};
    }
  });
})();
