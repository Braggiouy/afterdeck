(function () {
  'use strict';

  LD.registerWidget({
    type: 'macros',
    name: 'Macros',
    size: { w: 2, h: 2 },
    refresh: 60,
    permissions: ['macros'],
    settings: [],
    create: function (ctx) {
      var tiles = LD.el('div', 'tiles fill');
      var shown = '';
      ctx.el.appendChild(tiles);

      function show(macros) {
        var signature = JSON.stringify(macros);
        if (signature === shown) { return; }
        shown = signature;
        LD.clear(tiles);
        if (!macros.length) {
          tiles.appendChild(LD.el('div', 'widget-msg', 'Add macros to ~/.afterdeck/config.json on the Mac.'));
        }
        LD.each(macros, function (macro, i) {
          tiles.appendChild(LD.actionTile(macro.name, i, function (done) {
            ctx.api('POST', '/api/macros/run', { id: macro.id }, done);
          }));
        });
      }

      return {
        refresh: function (done) {
          ctx.api('GET', '/api/macros', null, function (err, data) {
            if (!err) { show(data.macros); }
            done();
          });
        }
      };
    }
  });
})();
