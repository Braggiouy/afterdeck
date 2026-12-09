(function () {
  'use strict';

  function usageText(u) {
    return u ? LD.formatBytes(u.used) + ' of ' + LD.formatBytes(u.total) : '';
  }

  function pct(n) { return typeof n === 'number' ? Math.round(n) + '%' : '\u2013'; }

  LD.registerWidget({
    type: 'stats',
    name: 'System Stats',
    size: { w: 2, h: 4 },
    refresh: 0, // live
    permissions: ['stats'],
    settings: [
      { key: 'topCount', label: 'Top Processes', type: 'select', 'default': 5, options: [
        { value: 0, label: 'Hide' }, { value: 3, label: '3' }, { value: 5, label: '5' }, { value: 8, label: '8' }
      ] }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var title = LD.el('div', 'widget-title ellipsis', 'Mac');
      // Rings fill the width, but must leave room for the title, labels, network row and process list.
      var reserved = 28 + 2 * 58 + (ctx.size.h > 2 ? 44 + (ctx.settings.topCount || 0) * 34 : 0);
      var size = Math.max(54, Math.min(112, Math.floor((ctx.el.clientWidth - 32) / 2) - 18,
        Math.floor((ctx.el.clientHeight - reserved) / 2)));
      var cpu = LD.ring('#0a84ff', size, 'CPU');
      var mem = LD.ring('#30d158', size, 'Memory');
      var disk = LD.ring('#ff9f0a', size, 'Disk');
      var battery = LD.ring('#ff375f', size, 'Battery');
      var row1 = LD.el('div', 'row rings');
      var row2 = LD.el('div', 'row rings');
      var net = LD.el('div', 'row net between');
      var down = LD.el('span');
      var up = LD.el('span');
      var top = LD.el('div', 'list grow');
      var downItem = LD.el('div', 'row net-item');
      var upItem = LD.el('div', 'row net-item');

      row1.appendChild(cpu.el);
      row1.appendChild(mem.el);
      row2.appendChild(disk.el);
      row2.appendChild(battery.el);
      downItem.appendChild(LD.icon('arrowDown', 16));
      downItem.appendChild(down);
      upItem.appendChild(LD.icon('arrowUp', 16));
      upItem.appendChild(up);
      net.appendChild(downItem);
      net.appendChild(upItem);
      root.appendChild(title);
      root.appendChild(row1);
      if (ctx.size.h > 1) { root.appendChild(row2); }
      if (ctx.size.h > 2) { root.appendChild(net); }
      if (ctx.settings.topCount && ctx.size.h > 2) { root.appendChild(top); }
      ctx.el.appendChild(root);

      function show(d) {
        var b = d.battery;
        title.textContent = d.host;
        cpu.set(d.cpu, pct(d.cpu), d.cores + ' cores');
        mem.set(d.memory && d.memory.percent, pct(d.memory && d.memory.percent), usageText(d.memory));
        disk.set(d.disk && d.disk.percent, pct(d.disk && d.disk.percent), usageText(d.disk));
        battery.el.style.visibility = b ? 'visible' : 'hidden';
        if (b) { battery.set(b.percent, b.percent + '%', b.state); }
        down.textContent = d.network ? LD.formatBytes(d.network.rx) + '/s' : '\u2013';
        up.textContent = d.network ? LD.formatBytes(d.network.tx) + '/s' : '\u2013';
        LD.clear(top);
        LD.each((d.top || []).slice(0, ctx.settings.topCount), function (p) {
          var row = LD.el('div', 'list-item row top-item');
          row.appendChild(LD.el('div', 'grow ellipsis', p.name));
          row.appendChild(LD.el('div', 'top-cpu', p.cpu.toFixed(1) + '%'));
          top.appendChild(row);
        });
      }

      ctx.subscribe('stats', function (d) {
        if (d.error) { title.textContent = d.error; } else { show(d); }
      });
      return {};
    }
  });
})();
