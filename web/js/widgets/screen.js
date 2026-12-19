(function () {
  'use strict';

  var WAIT = 15000; // a capture that never answers mustn't stop the refreshes

  LD.registerWidget({
    type: 'screen',
    name: 'Mac Screen',
    icon: 'display',
    color: '#8e8e93',
    size: { w: 3, h: 2 },
    refresh: 5,
    refreshChoices: [2, 5, 10, 30],
    permissions: ['screen'],
    settings: [],
    create: function (ctx) {
      var view = LD.el('div', 'screen-view fill');
      ctx.el.appendChild(view);

      return {
        refresh: function (done) {
          if (LD.dimmed) {
            done();
            return;
          }
          var img = new Image();
          var timer = setTimeout(finish, WAIT);
          function finish() {
            clearTimeout(timer);
            img.onload = img.onerror = null;
            done();
          }
          img.onload = function () {
            LD.clear(view);
            view.className = 'screen-view fill live';
            view.style.backgroundImage = 'url("' + img.src + '")';
            finish();
          };
          img.onerror = function () {
            view.className = 'screen-view fill';
            view.style.backgroundImage = '';
            LD.message(view, LD.t("Couldn't capture the screen. Allow Screen Recording for the app running the agent."));
            finish();
          };
          img.src = LD.tokenUrl('/api/screen', 'n', Date.now());
        }
      };
    }
  });
})();
