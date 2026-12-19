(function () {
  'use strict';

  LD.registerWidget({
    type: 'downloads',
    name: 'Downloads',
    icon: 'arrowDown',
    color: '#007aff',
    size: { w: 2, h: 3 },
    refresh: 30,
    permissions: ['downloads'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var list = LD.el('div', 'list grow');
      var isNew = LD.changed();
      root.appendChild(LD.el('div', 'widget-title', LD.t('Downloads')));
      root.appendChild(list);
      ctx.el.appendChild(root);

      function act(path, file) {
        ctx.api('POST', path, { name: file.name }, function (err) {
          LD.toast(err || LD.t('Opening on your Mac'));
          if (err) { load(); }
        });
      }

      function row(file, today) {
        var item = LD.el('div', 'list-item row');
        var text = LD.el('div', 'grow item-text');
        var meta = [LD.dayTime(file.day, file.time, today)];
        if (file.size !== null) { meta.unshift(LD.formatBytes(file.size)); }
        text.appendChild(LD.el('div', 'ellipsis', file.name));
        text.appendChild(LD.el('div', 'item-meta ellipsis', meta.join(' · ')));
        item.appendChild(text);
        // Apps, installers and scripts would run, so they are only shown in Finder.
        if (!file.runnable) { LD.onTap(text, function () { act('/api/downloads/open', file); }); }
        item.appendChild(LD.button(LD.t('Show'), 'btn small', function () { act('/api/downloads/reveal', file); }));
        return item;
      }

      function show(data) {
        if (!isNew(data.files)) { return; }
        if (!data.files.length) {
          LD.message(list, LD.t('Nothing in Downloads'));
          return;
        }
        LD.clear(list);
        LD.each(data.files, function (file) { list.appendChild(row(file, data.today)); });
      }

      function load(done) {
        LD.refreshList('/api/downloads', list, isNew, show, done);
      }

      return { refresh: load };
    }
  });
})();
