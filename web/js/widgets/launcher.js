(function () {
  'use strict';

  // One "Label | target" per line; a target starting with http(s):// is a URL, anything else an app name.
  function parse(text) {
    var items = [];
    LD.each(text.split('\n'), function (line) {
      var parts = line.split('|');
      var target = parts[parts.length - 1].trim();
      if (target) { items.push({ label: parts[0].trim() || target, target: target }); }
    });
    return items;
  }

  LD.registerWidget({
    type: 'launcher',
    name: 'Launcher',
    icon: 'grid',
    color: '#5856d6',
    size: { w: 4, h: 2 },
    refresh: 0,
    permissions: ['open'],
    settings: [
      { key: 'title', label: 'Title', type: 'text', 'default': '' },
      { key: 'items', label: 'Apps and links, one per line: Label | App name or URL', type: 'textarea',
        'default': 'Safari | Safari\nMail | Mail\nCalendar | Calendar\nMusic | Spotify\nNotes | Notes\nGitHub | https://github.com' }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var grid = LD.el('div', 'apps grow');
      if (ctx.settings.title) { root.appendChild(LD.el('div', 'widget-title', ctx.settings.title)); }
      root.appendChild(grid);
      ctx.el.appendChild(root);

      LD.each(parse(ctx.settings.items || ''), function (item) {
        var tile = LD.el('div', 'app-tile', item.label.charAt(0).toUpperCase());
        var target = /^https?:\/\//.test(item.target) ? { url: item.target } : { app: item.target };
        var button = LD.button(tile, 'app-icon', function () {
          ctx.api('POST', '/api/open', target, function (err) {
            LD.toast(err || LD.t('Opening {name}', { name: item.label }));
          });
        });
        tile.style.backgroundImage = LD.tint(item.label);
        LD.realIcon(tile, target);
        button.appendChild(LD.el('div', 'app-name ellipsis', item.label));
        grid.appendChild(button);
      });
      return {};
    }
  });
})();
