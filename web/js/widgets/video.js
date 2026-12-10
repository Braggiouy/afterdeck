(function () {
  'use strict';

  // What each MediaError code means to someone pasting a link.
  var ERRORS = {
    2: LD.N('The network failed while loading it.'),
    3: LD.N('This iPad can\'t decode it.'),
    4: LD.N('This iPad can\'t play this link. It plays MP4 files and HLS streams (.m3u8), not DASH or protected video.')
  };

  // Safari's own player: it plays MP4 and HLS natively, and iOS 9 has nothing a player library could use for DASH.
  LD.registerWidget({
    type: 'video',
    name: 'Video',
    icon: 'video',
    color: '#5e5ce6',
    size: { w: 4, h: 3 },
    refresh: 0,
    permissions: [],
    settings: [
      { key: 'url', label: 'MP4 or HLS (.m3u8) link', type: 'text', 'default': '', paste: true },
      { key: 'sound', label: 'Sound', type: 'checkbox', 'default': false },
      { key: 'loop', label: 'Loop', type: 'checkbox', 'default': true }
    ],
    create: function (ctx) {
      var url = (ctx.settings.url || '').trim();
      if (!/^https?:\/\//.test(url)) {
        var empty = LD.el('div', 'col fill');
        empty.appendChild(LD.el('div', 'widget-title', LD.t('Video')));
        empty.appendChild(LD.el('div', 'widget-msg', LD.t('Tap to add an MP4 or HLS (.m3u8) link.')));
        LD.onTap(empty, ctx.openSettings);
        ctx.el.appendChild(empty);
        return {};
      }
      var video = LD.el('video', 'media-fill');
      video.controls = true;
      video.loop = !!ctx.settings.loop;
      video.muted = !ctx.settings.sound;
      video.autoplay = true; // ignored by iOS 9, which waits for a tap
      video.setAttribute('playsinline', '');
      video.setAttribute('webkit-playsinline', '');
      video.addEventListener('error', function () {
        var code = video.error && video.error.code;
        LD.message(ctx.el, LD.t('Can\'t play this video.') + (ERRORS[code] ? ' ' + LD.t(ERRORS[code]) : ''));
        ctx.el.className = ctx.el.className.replace(/ media/g, '');
      }, false);
      video.src = url;
      ctx.el.className += ' media';
      ctx.el.appendChild(video);

      // Pause when the screen dims: no video playing all night on an always-on iPad.
      var offDim = LD.onDim(function (dim) {
        if (dim) { video.pause(); }
      });
      return {
        destroy: function () {
          offDim();
          video.pause();
          video.removeAttribute('src'); // stops the download too
          video.load();
        }
      };
    }
  });
})();
