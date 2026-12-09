(function () {
  'use strict';

  // Shortcuts-app tile colours.
  var COLORS = [['#ff6b6b', '#e03e52'], ['#5e9bff', '#3a63e0'], ['#ffb347', '#f07b1d'], ['#4cd98a', '#20a35f'],
    ['#b18cff', '#7b4fe0'], ['#5ad8e6', '#1e9fc0']];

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

      function run(macro, tile) {
        ctx.api('POST', '/api/macros/run', { id: macro.id }, function (err) {
          if (err) {
            LD.toast(err);
            return;
          }
          // Brief checkmark, like Shortcuts after a run.
          tile.replaceChild(LD.icon('check', 24), tile.firstChild);
          setTimeout(function () { tile.replaceChild(LD.icon('bolt', 24), tile.firstChild); }, 1500);
        });
      }

      function show(macros) {
        var signature = JSON.stringify(macros);
        if (signature === shown) { return; }
        shown = signature;
        LD.clear(tiles);
        if (!macros.length) {
          tiles.appendChild(LD.el('div', 'widget-msg', 'Add macros to ~/.afterdeck/config.json on the Mac.'));
        }
        LD.each(macros, function (macro, i) {
          var wrap = LD.el('div', 'tile-wrap');
          var c = COLORS[i % COLORS.length];
          var tile = LD.button(LD.icon('bolt', 24), 'tile', function () { run(macro, tile); });
          tile.style.backgroundImage = 'linear-gradient(to bottom right, ' + c[0] + ', ' + c[1] + ')';
          tile.appendChild(LD.el('div', 'tile-name', macro.name));
          wrap.appendChild(tile);
          tiles.appendChild(wrap);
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
