(function () {
  'use strict';

  var CHECKS = { success: LD.N('Checks passed'), failure: LD.N('Checks failed'), pending: LD.N('Checks running') };

  LD.registerWidget({
    type: 'github',
    name: 'GitHub',
    icon: 'pullRequest',
    color: '#8957e5',
    size: { w: 2, h: 3 },
    refresh: 120,
    refreshChoices: [60, 120, 300],
    permissions: ['github'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var list = LD.el('div', 'list grow');
      var shown = ''; // rebuild only on change, so the scroll position survives polling
      root.appendChild(LD.el('div', 'widget-title', 'GitHub'));
      root.appendChild(list);
      ctx.el.appendChild(root);

      function row(pr) {
        var item = LD.el('div', 'list-item row gh-pr');
        var dot = LD.el('div', 'gh-dot ' + (pr.draft ? 'draft' : pr.checks || 'none'));
        var text = LD.el('div', 'grow');
        dot.title = LD.t(pr.draft ? 'Draft' : CHECKS[pr.checks] || 'No checks');
        text.appendChild(LD.el('div', 'notif-meta ellipsis', pr.repo + ' #' + pr.number));
        text.appendChild(LD.el('div', 'gh-title ellipsis', pr.title));
        item.appendChild(dot);
        item.appendChild(text);
        LD.onTap(item, function () {
          ctx.api('POST', '/api/open', { url: pr.url }, function (err) {
            LD.toast(err || LD.t('Opening on the Mac'));
          });
        });
        return item;
      }

      function section(title, pulls) {
        if (!pulls.length) { return; }
        list.appendChild(LD.el('div', 'gh-section', title + ' · ' + pulls.length));
        LD.each(pulls, function (pr) { list.appendChild(row(pr)); });
      }

      function show(data) {
        var signature = JSON.stringify(data);
        if (signature === shown) { return; }
        shown = signature;
        LD.clear(list);
        if (!data.review.length && !data.mine.length) {
          list.appendChild(LD.el('div', 'widget-msg', LD.t('All Clear')));
          list.appendChild(LD.el('div', 'widget-hint', LD.t('No open pull requests and nothing waiting for your review.')));
          return;
        }
        section(LD.t('Review Requests'), data.review);
        section(LD.t('Your Pull Requests'), data.mine);
      }

      function load(done) {
        ctx.api('GET', '/api/github', null, function (err, data) {
          if (err) {
            shown = '';
            LD.message(list, err);
          } else {
            show(data);
          }
          if (done) { done(); }
        });
      }

      return { refresh: load };
    }
  });
})();
