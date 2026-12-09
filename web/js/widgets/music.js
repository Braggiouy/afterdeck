(function () {
  'use strict';

  function clock(seconds) {
    seconds = Math.max(0, Math.round(seconds));
    return Math.floor(seconds / 60) + ':' + LD.pad2(seconds % 60);
  }

  LD.registerWidget({
    type: 'music',
    name: 'Now Playing',
    size: { w: 4, h: 2 },
    refresh: 2,
    refreshChoices: [1, 2, 5],
    permissions: ['music'],
    settings: [],
    create: function (ctx) {
      var contentW = ctx.el.clientWidth - 32;
      var contentH = ctx.el.clientHeight - 32;
      var compact = ctx.size.h < 2;
      var artSize = Math.round(Math.max(56, Math.min(contentH - (compact ? 70 : 150), contentW * 0.38, 150)));
      var bg = LD.el('div', 'np-bg');
      var root = LD.el('div', 'np col fill');
      var top = LD.el('div', 'row grow');
      var art = LD.el('div', 'np-art row center');
      var info = LD.el('div', 'col grow');
      var source = LD.el('div', 'row np-source');
      var sourceIcon = LD.el('div', 'np-source-icon');
      var sourceName = LD.el('span', 'ellipsis');
      var title = LD.el('div', 'np-title ellipsis', 'Not Playing');
      var artist = LD.el('div', 'np-artist ellipsis');
      var album = LD.el('div', 'np-album ellipsis');
      var bar = LD.el('div', 'np-progress');
      var barFill = LD.el('div');
      var times = LD.el('div', 'row between np-times');
      var elapsed = LD.el('span', null, '0:00');
      var remaining = LD.el('span', null, '');
      var controls = LD.el('div', 'row center np-controls');
      var playButton = LD.button(LD.icon('play', 34), 'np-btn', function () { command('playpause'); });
      var volumeRow = LD.el('div', 'row np-volume');
      var volume = LD.slider(false, function (v) {
        ctx.api('POST', '/api/music', { command: 'volume', value: v, player: currentPlayer }, function (err) { if (err) { LD.toast(err); } });
      });
      var currentArt = null;
      var currentPlayer = null;
      var now = null; // last status, with the iPad time it arrived, to advance the progress between polls
      var ticker = setInterval(function () {
        if (now && now.state === 'playing') { showProgress(now.position + (new Date().getTime() - now.at) / 1000); }
      }, 500);

      art.style.width = artSize + 'px';
      art.style.height = artSize + 'px';
      art.appendChild(LD.icon('music', Math.round(artSize / 2.4)));
      source.appendChild(sourceIcon);
      source.appendChild(sourceName);
      info.appendChild(source);
      info.appendChild(title);
      info.appendChild(artist);
      info.appendChild(album);
      top.appendChild(art);
      top.appendChild(info);
      bar.appendChild(barFill);
      times.appendChild(elapsed);
      times.appendChild(remaining);
      controls.appendChild(LD.button(LD.icon('backward', 30), 'np-btn', function () { command('previous'); }));
      controls.appendChild(playButton);
      controls.appendChild(LD.button(LD.icon('forward', 30), 'np-btn', function () { command('next'); }));
      volumeRow.appendChild(LD.icon('speakerLow', 18));
      volume.el.className += ' grow';
      volumeRow.appendChild(volume.el);
      volumeRow.appendChild(LD.icon('speaker', 18));
      root.appendChild(top);
      if (!compact) {
        root.appendChild(bar);
        root.appendChild(times);
      }
      root.appendChild(controls);
      if (!compact) { root.appendChild(volumeRow); }
      ctx.el.className += ' clip';
      ctx.el.appendChild(bg);
      ctx.el.appendChild(LD.el('div', 'np-shade'));
      ctx.el.appendChild(root);

      function command(name) {
        ctx.api('POST', '/api/music', { command: name, player: currentPlayer }, function (err) {
          if (err) { LD.toast(err); }
          load();
        });
      }

      function setArt(url) {
        if (url === currentArt) { return; }
        currentArt = url;
        LD.clear(art);
        if (url) {
          // The agent serves the artwork: Safari 9 cannot fetch Spotify's modern HTTPS directly.
          var src = 'url(/api/music/art?t=' + encodeURIComponent(LD.token) + '&k=' + encodeURIComponent(url) + ')';
          art.style.backgroundImage = src;
          bg.style.backgroundImage = src;
          bg.style.opacity = 1;
        } else {
          art.style.backgroundImage = '';
          bg.style.opacity = 0;
          art.appendChild(LD.icon('music', Math.round(artSize / 2.4)));
        }
      }

      function setPlayer(name) {
        if (name === currentPlayer) { return; }
        currentPlayer = name;
        sourceName.textContent = name === 'Music' ? 'Apple Music' : name;
        sourceIcon.style.backgroundImage = 'url(' + LD.iconUrl({ app: name }) + ')';
      }

      function showProgress(position) {
        position = Math.min(position, now.duration);
        barFill.style.width = (now.duration ? position / now.duration * 100 : 0) + '%';
        elapsed.textContent = clock(position);
        remaining.textContent = '-' + clock(now.duration - position);
      }

      function show(d) {
        var playing = d.state === 'playing';
        now = null;
        setPlayer(d.player);
        LD.clear(playButton);
        playButton.appendChild(LD.icon(playing ? 'pause' : 'play', 34));
        if (!playing && d.state !== 'paused') {
          title.textContent = 'Not Playing';
          artist.textContent = '';
          album.textContent = '';
          barFill.style.width = '0';
          elapsed.textContent = '';
          remaining.textContent = '';
          setArt(null);
          return;
        }
        title.textContent = d.title;
        artist.textContent = d.artist;
        album.textContent = d.album;
        now = d;
        now.at = new Date().getTime();
        showProgress(d.position);
        volume.set(d.volume);
        setArt(d.art);
      }

      function load(done) {
        ctx.api('GET', '/api/music', null, function (err, data) {
          if (err) { title.textContent = err; } else { show(data); }
          if (done) { done(); }
        });
      }

      return {
        refresh: load,
        destroy: function () { clearInterval(ticker); }
      };
    }
  });
})();
