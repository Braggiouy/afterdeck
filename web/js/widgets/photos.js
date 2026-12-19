(function () {
  'use strict';

  LD.registerWidget({
    type: 'photos',
    name: 'Photo Frame',
    icon: 'photo',
    color: '#ff9f0a',
    size: { w: 2, h: 2 },
    refresh: 0,
    permissions: ['photos'],
    settings: [
      { key: 'seconds', label: 'Change Every', type: 'select', 'default': 60, options: [
        { value: 15, label: '15 s' }, { value: 60, label: '1 min' }, { value: 300, label: '5 min' }, { value: 900, label: '15 min' }
      ] }
    ],
    create: function (ctx) {
      var frame = LD.el('div', 'photo-frame fill');
      ctx.el.appendChild(frame);
      LD.onTap(ctx.el, ctx.openSettings);
      // Waits while the screen is dimmed or the screensaver is up: nobody sees it.
      var stop = LD.slideshow(frame, ctx.settings.seconds, function () { return LD.dimmed; });
      return { destroy: stop };
    }
  });
})();
