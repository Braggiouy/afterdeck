(function () {
  'use strict';

  LD.registerWidget({
    type: 'shortcuts',
    name: 'Shortcuts',
    icon: 'layers',
    color: '#bf5af2',
    size: { w: 2, h: 2 },
    refresh: 60,
    permissions: ['shortcuts'],
    settings: [],
    create: function (ctx) {
      var tiles = LD.el('div', 'tiles fill');
      var shown = '';
      ctx.el.appendChild(tiles);

      function show(data) {
        var signature = JSON.stringify(data.shortcuts);
        if (signature === shown) { return; }
        shown = signature;
        LD.clear(tiles);
        if (!data.shortcuts.length) {
          tiles.appendChild(LD.el('div', 'widget-msg',
            LD.t('In the Shortcuts app on your Mac, put the Shortcuts you want here in a folder named \u201C{folder}\u201D.', { folder: data.folder })));
        }
        LD.each(data.shortcuts, function (s, i) {
          tiles.appendChild(LD.actionTile(s.name, i, function (done) {
            ctx.api('POST', '/api/shortcuts/run', { id: s.id }, done);
          }));
        });
      }

      return {
        refresh: function (done) {
          ctx.api('GET', '/api/shortcuts', null, function (err, data) {
            if (err) {
              shown = '';
              LD.message(tiles, err);
            } else {
              show(data);
            }
            done();
          });
        }
      };
    }
  });
})();
