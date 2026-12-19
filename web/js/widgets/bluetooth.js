(function () {
  'use strict';

  /** "85%" for one battery, "Left 80% · Right 75% · Case 60%" for earbuds. */
  function levelText(levels) {
    if (levels.main !== undefined) { return levels.main + '%'; }
    var names = { left: LD.t('Left'), right: LD.t('Right'), 'case': LD.t('Case') };
    var parts = [];
    LD.each(['left', 'right', 'case'], function (part) {
      if (levels[part] !== undefined) { parts.push(names[part] + ' ' + levels[part] + '%'); }
    });
    return parts.length ? parts.join(' · ') : LD.t('No battery level');
  }

  LD.registerWidget({
    type: 'bluetooth',
    name: 'Bluetooth Batteries',
    icon: 'battery',
    color: '#007aff',
    size: { w: 2, h: 2 },
    refresh: 60,
    permissions: ['bluetooth'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var list = LD.el('div', 'list grow');
      var isNew = LD.changed();
      root.appendChild(LD.el('div', 'widget-title', LD.t('Bluetooth Batteries')));
      root.appendChild(list);
      ctx.el.appendChild(root);

      function show(devices) {
        if (!isNew(devices)) { return; }
        if (!devices.length) {
          LD.message(list, LD.t('No Bluetooth devices connected'));
          return;
        }
        LD.clear(list);
        LD.each(devices, function (d) {
          var row = LD.el('div', 'list-item bt-device');
          row.appendChild(LD.el('div', 'ellipsis', d.name));
          row.appendChild(LD.el('div', 'bt-level ellipsis', levelText(d.levels)));
          list.appendChild(row);
        });
      }

      return {
        refresh: function (done) {
          LD.refreshList('/api/bluetooth', list, isNew, function (data) { show(data.devices); }, done);
        }
      };
    }
  });
})();
