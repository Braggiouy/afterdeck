(function () {
  'use strict';

  LD.registerWidget({
    type: 'processes',
    name: 'Running Apps',
    icon: 'apps',
    color: '#636366',
    size: { w: 2, h: 4 },
    refresh: 5,
    refreshChoices: [2, 5, 10],
    permissions: ['processes'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'row between');
      var count = LD.el('div', 'widget-title');
      var list = LD.el('div', 'list grow');
      var shown = ''; // rebuild only on change, so the scroll position survives polling
      head.appendChild(LD.el('div', 'widget-title', LD.t('Running Apps')));
      head.appendChild(count);
      root.appendChild(head);
      root.appendChild(list);
      ctx.el.appendChild(root);

      function quit(app) {
        LD.confirm(LD.t('Force Quit "{name}"?', { name: app.name }), LD.t('You will lose any unsaved changes.'), LD.t('Force Quit'), function () {
          ctx.api('POST', '/api/processes/quit', { pid: app.pid }, function (err, data) {
            LD.toast(err || LD.t('{name} was force quit', { name: data.name }));
            load();
          });
        });
      }

      function show(apps) {
        var signature = JSON.stringify(apps);
        if (signature === shown) { return; }
        shown = signature;
        count.textContent = apps.length;
        LD.clear(list);
        LD.each(apps, function (app) {
          var row = LD.el('div', 'list-item row');
          var icon = LD.el('div', 'app-glyph', app.name.charAt(0).toUpperCase());
          icon.style.backgroundImage = LD.tint(app.name);
          LD.realIcon(icon, { app: app.app });
          row.appendChild(icon);
          row.appendChild(LD.el('div', 'grow ellipsis', app.name));
          row.appendChild(LD.button(LD.t('Quit'), 'btn small danger', function () { quit(app); }));
          list.appendChild(row);
        });
      }

      function load(done) {
        ctx.api('GET', '/api/processes', null, function (err, data) {
          if (err) {
            shown = '';
            LD.message(list, err);
          } else {
            show(data.apps);
          }
          if (done) { done(); }
        });
      }

      return { refresh: load };
    }
  });
})();
