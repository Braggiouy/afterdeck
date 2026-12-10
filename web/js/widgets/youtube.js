(function () {
  'use strict';

  // YouTube's own embedded player: the only allowed way to show its videos, and it still plays in Safari 9.
  function embedUrl(link, sound, loop) {
    link = (link || '').trim();
    var list = /[?&]list=([\w-]+)/.exec(link);
    var id = /(?:youtu\.be\/|[?&]v=|\/embed\/|\/shorts\/|\/live\/)([\w-]{11})/.exec(link) || /^([\w-]{11})$/.exec(link);
    if (!id && !list) { return null; }
    var params = ['playsinline=1', 'rel=0', 'enablejsapi=1', 'autoplay=1', 'mute=' + (sound ? 0 : 1)];
    if (list) { params.push('list=' + list[1]); }
    // A single video only loops when it is also its own playlist.
    if (loop) { params.push('loop=1'); }
    if (loop && id && !list) { params.push('playlist=' + id[1]); }
    return 'https://www.youtube.com/embed/' + (id ? id[1] : 'videoseries') + '?' + params.join('&');
  }

  LD.registerWidget({
    type: 'youtube',
    name: 'YouTube',
    icon: 'play',
    color: '#ff0000',
    size: { w: 4, h: 3 },
    refresh: 0,
    permissions: [],
    settings: [
      { key: 'link', label: 'Video or playlist link', type: 'text', 'default': '' },
      { key: 'sound', label: 'Sound', type: 'checkbox', 'default': false },
      { key: 'loop', label: 'Loop', type: 'checkbox', 'default': true }
    ],
    create: function (ctx) {
      var src = embedUrl(ctx.settings.link, ctx.settings.sound, ctx.settings.loop);
      if (!src) {
        var empty = LD.el('div', 'col fill');
        empty.appendChild(LD.el('div', 'widget-title', 'YouTube'));
        empty.appendChild(LD.el('div', 'widget-msg', 'Tap to add a video or playlist link.'));
        LD.onTap(empty, ctx.openSettings);
        ctx.el.appendChild(empty);
        return {};
      }
      var frame = LD.el('iframe', 'yt-frame');
      frame.src = src;
      frame.setAttribute('frameborder', '0');
      frame.setAttribute('allowfullscreen', '');
      frame.setAttribute('allow', 'autoplay; encrypted-media');
      ctx.el.className += ' clip yt';
      ctx.el.appendChild(frame);

      // Pause when the screen dims: no video playing all night on an always-on iPad.
      var offDim = LD.onDim(function (dim) {
        if (dim && frame.contentWindow) {
          frame.contentWindow.postMessage('{"event":"command","func":"pauseVideo","args":[]}', '*');
        }
      });
      return { destroy: offDim };
    }
  });
})();
