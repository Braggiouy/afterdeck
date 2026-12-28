(function () {
  'use strict';

  LD.registerWidget({
    type: 'news',
    name: 'Headlines',
    icon: 'newspaper',
    color: '#ff9500',
    size: { w: 2, h: 3 },
    refresh: 900,
    refreshChoices: [300, 900, 1800],
    permissions: ['news', 'open'],
    settings: [
      { key: 'url', label: 'Feed Address', type: 'text', 'default': 'https://feeds.bbci.co.uk/news/rss.xml' }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var title = LD.el('div', 'widget-title ellipsis', LD.t('Headlines'));
      var list = LD.el('div', 'list grow');
      var isNew = LD.changed();
      root.appendChild(title);
      root.appendChild(list);
      ctx.el.appendChild(root);

      function row(item, today) {
        var el = LD.el('div', 'list-item row');
        el.appendChild(LD.itemText(item.title, item.day ? LD.dayTime(item.day, item.time, today) : ''));
        if (item.link) {
          LD.onTap(el, function () {
            ctx.api('POST', '/api/open', { url: item.link }, function (err) {
              LD.toast(err || LD.t('Opening on your Mac'));
            });
          });
        }
        return el;
      }

      function show(data) {
        if (!isNew(data)) { return; }
        title.textContent = data.title || LD.t('Headlines');
        if (!data.items.length) {
          LD.message(list, LD.t('No headlines yet'));
          return;
        }
        LD.clear(list);
        LD.each(data.items, function (item) { list.appendChild(row(item, data.today)); });
      }

      return {
        refresh: function (done) {
          LD.refreshList('/api/news?url=' + encodeURIComponent(ctx.settings.url), list, isNew, show, done);
        }
      };
    }
  });
})();
