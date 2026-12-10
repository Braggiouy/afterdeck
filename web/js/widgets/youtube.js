(function () {
  'use strict';

  var MAX_RECENT = 12;

  // YouTube's own embedded player: the only allowed way to show its videos, and it still plays in Safari 9.
  // A video is { id, list, title, channel, thumb } as the agent returns it.
  function embedUrl(video, sound, loop) {
    var params = ['playsinline=1', 'rel=0', 'enablejsapi=1', 'autoplay=1', 'mute=' + (sound ? 0 : 1)];
    if (video.list) { params.push('list=' + encodeURIComponent(video.list)); }
    if (loop) { params.push('loop=1'); }
    // A single video only loops when it is also its own playlist.
    if (loop && !video.list) { params.push('playlist=' + encodeURIComponent(video.id)); }
    return 'https://www.youtube.com/embed/' + (video.id ? encodeURIComponent(video.id) : 'videoseries') + '?' + params.join('&');
  }

  function sameVideo(a, b) { return a.id === b.id && a.list === b.list; }

  function videoRow(video, onTap) {
    var content = LD.el('div', 'row grow');
    var thumb = LD.el('img', 'yt-thumb');
    if (video.thumb) { thumb.src = video.thumb; }
    var text = LD.el('div', 'col grow');
    text.appendChild(LD.el('div', 'ellipsis', video.title || (video.id ? 'YouTube video' : 'YouTube playlist')));
    if (video.channel) { text.appendChild(LD.el('div', 'yt-meta ellipsis', video.channel)); }
    content.appendChild(thumb);
    content.appendChild(text);
    return LD.tapCell(null, onTap, 'yt-row', content);
  }

  LD.registerWidget({
    type: 'youtube',
    name: 'YouTube',
    icon: 'play',
    color: '#ff0000',
    size: { w: 4, h: 3 },
    refresh: 0,
    permissions: ['youtube'],
    settings: [
      { key: 'sound', label: 'Sound', type: 'checkbox', 'default': false },
      { key: 'loop', label: 'Loop', type: 'checkbox', 'default': true }
    ],
    create: function (ctx) {
      var current = ctx.settings.video || null;
      var recent = ctx.settings.recent || [];
      var frame = null;

      function play(video) {
        current = video;
        recent = [video].concat(recent.filter(function (v) { return !sameVideo(v, video); })).slice(0, MAX_RECENT);
        ctx.saveSettings({ video: current, recent: recent });
        render();
      }

      function openPicker() {
        var body = LD.el('div');
        var form = LD.el('form');
        var input = LD.el('input', 'yt-search plain-text grow');
        var listLabel = LD.el('div', 'group-label');
        var list = LD.el('div');
        var close = null;
        input.type = 'search';
        input.placeholder = 'Search YouTube or paste a link';
        form.appendChild(LD.cell(null, input));

        function choose(video) {
          close();
          play(video);
        }

        function showList(label, videos, emptyText) {
          listLabel.textContent = label;
          LD.clear(list);
          if (!videos.length) {
            list.appendChild(LD.el('div', 'group-footer', emptyText));
            return;
          }
          list.appendChild(LD.group(videos.map(function (v) {
            return videoRow(v, function () { choose(v); });
          })));
        }

        // Every source answers with a video (or { items }), so one handler serves them all.
        function load(path, label) {
          showList(label, [], 'Loading…');
          ctx.api('GET', path, null, function (err, data) {
            if (err) {
              showList(label, [], err);
            } else if (data.items) {
              showList(label, data.items, 'Nothing found.');
            } else {
              choose(data);
            }
          });
        }

        form.addEventListener('submit', function (e) {
          e.preventDefault();
          var text = input.value.trim();
          if (!text) { return; }
          input.blur();
          if (/^https?:\/\//.test(text)) {
            load('/api/youtube/link?link=' + encodeURIComponent(text), 'Link');
          } else {
            load('/api/youtube/search?q=' + encodeURIComponent(text), 'Results');
          }
        }, false);

        body.appendChild(LD.el('div', 'group-label', '\u00A0'));
        body.appendChild(LD.group([form]));
        body.appendChild(LD.el('div', 'group-label', '\u00A0'));
        body.appendChild(LD.group([LD.tapCell('Play What’s Open on the Mac', function () {
          load('/api/youtube/mac', 'From the Mac');
        }, 'accent')]));
        body.appendChild(listLabel);
        body.appendChild(list);
        showList('Recent', recent, 'Videos you play show up here.');
        close = LD.sheet('YouTube', body);
      }

      function render() {
        LD.clear(ctx.el);
        frame = null;
        if (!current) {
          ctx.el.className = ctx.el.className.replace(/ clip yt/g, '');
          var empty = LD.el('div', 'col fill');
          empty.appendChild(LD.el('div', 'widget-title', 'YouTube'));
          empty.appendChild(LD.el('div', 'widget-msg', 'Tap to search, or to play what’s open on the Mac.'));
          LD.onTap(empty, openPicker);
          ctx.el.appendChild(empty);
          return;
        }
        frame = LD.el('iframe', 'yt-frame');
        frame.src = embedUrl(current, ctx.settings.sound, ctx.settings.loop);
        frame.setAttribute('frameborder', '0');
        frame.setAttribute('allowfullscreen', '');
        frame.setAttribute('allow', 'autoplay; encrypted-media');
        if (ctx.el.className.indexOf(' clip yt') < 0) { ctx.el.className += ' clip yt'; }
        ctx.el.appendChild(frame);
        ctx.el.appendChild(LD.button(LD.icon('search', 18), 'yt-browse row center', openPicker));
      }

      render();

      // Pause when the screen dims: no video playing all night on an always-on iPad.
      var offDim = LD.onDim(function (dim) {
        if (dim && frame && frame.contentWindow) {
          frame.contentWindow.postMessage('{"event":"command","func":"pauseVideo","args":[]}', '*');
        }
      });
      return { destroy: offDim };
    }
  });
})();
