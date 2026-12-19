(function () {
  'use strict';

  LD.registerWidget({
    type: 'drives',
    name: 'Drives',
    icon: 'eject',
    color: '#ff9f0a',
    size: { w: 2, h: 2 },
    refresh: 30,
    permissions: ['drives'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var list = LD.el('div', 'list grow');
      var isNew = LD.changed();
      root.appendChild(LD.el('div', 'widget-title', LD.t('Drives')));
      root.appendChild(list);
      ctx.el.appendChild(root);

      function eject(drive, button) {
        button.disabled = true;
        ctx.api('POST', '/api/drives/eject', { name: drive.name }, function (err) {
          LD.toast(err || LD.t('{name} was ejected', { name: drive.name }));
          load();
        });
      }

      function row(drive) {
        var item = LD.el('div', 'list-item row');
        var text = LD.el('div', 'grow item-text');
        var bar = LD.el('div', 'drive-bar');
        var fill = LD.el('div', 'drive-fill');
        fill.style.width = (drive.total ? Math.round((drive.total - drive.free) / drive.total * 100) : 0) + '%';
        bar.appendChild(fill);
        text.appendChild(LD.el('div', 'ellipsis', drive.name));
        text.appendChild(bar);
        text.appendChild(LD.el('div', 'item-meta ellipsis',
          LD.t('{free} free of {total}', { free: LD.formatBytes(drive.free), total: LD.formatBytes(drive.total) })));
        item.appendChild(text);
        if (drive.ejectable) {
          var button = LD.button(LD.icon('eject', 18), 'btn small', function () { eject(drive, button); });
          item.appendChild(button);
        }
        return item;
      }

      function show(data) {
        if (!isNew(data.drives)) { return; }
        LD.clear(list);
        LD.each(data.drives, function (drive) { list.appendChild(row(drive)); });
      }

      function load(done) {
        LD.refreshList('/api/drives', list, isNew, show, done);
      }

      return { refresh: load };
    }
  });
})();
