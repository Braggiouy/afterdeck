(function () {
  'use strict';

  // iOS 9 and older ignore `muted` (and `volume`) on video, so the sound follows the iPad's buttons and side switch.
  // `muted` reads back true there anyway, so the version comes from the user agent ("CPU OS 9_3_5 like Mac OS X").
  var CAN_MUTE = !/\bOS [1-9]_/.test(navigator.userAgent);
  // What each MediaError code means to someone pasting a link.
  var ERRORS = {
    2: LD.N('The network failed while loading it.'),
    3: LD.N('This iPad can\'t decode it.'),
    4: LD.N('This iPad can\'t play this link. It plays MP4 files and HLS streams (.m3u8), not DASH or protected video.')
  };
  // Why the Mac says a link can't play, by the code it answers /api/video/problem with.
  var PROBLEMS = {
    http: LD.N('Its server answered with error {status}.'),
    unreachable: LD.N('Your Mac couldn\'t reach this link.'),
    mac: LD.N('It points at your Mac itself, which the widget doesn\'t play from. A link on your network, such as a NAS, works.'),
    dash: LD.N('It\'s a DASH (.mpd) link: this iPad plays MP4 files and HLS streams (.m3u8).'),
    dash_drm: LD.N('It\'s a protected (DRM) DASH stream, which no web page on this iPad can play.'),
    page: LD.N('It\'s a web page, not a video: use a link to an .mp4 file or an .m3u8 stream.'),
    fmp4: LD.N('This stream uses fMP4 segments, which need iOS 10 or later.'),
    hevc: LD.N('This stream is HEVC (H.265), which needs iOS 11 or later.'),
    drm: LD.N('This stream is protected (DRM).')
  };
  var HIDE_CONTROLS_AFTER = 3000;
  // Safari plays live HLS a few segments behind the stream's end, and that end moves a segment at a time: the smallest
  // gap seen is "live", and only falling this many seconds further behind counts as behind.
  var LIVE_SLACK = 15;
  var HAVE_FUTURE_DATA = 3; // readyState from which Safari can play on

  /** iOS's activity indicator, twelve spokes fading in turn; on Windows, Windows 11's progress ring. */
  function spinner() {
    var el = LD.el('div', 'spinner');
    if (LD.platform === 'windows') {
      el.className += ' progress-ring';
      el.innerHTML = '<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="17"></circle></svg>';
      return el;
    }
    for (var i = 0; i < 12; i++) {
      var spoke = LD.el('i');
      spoke.style.webkitTransform = spoke.style.transform = 'rotate(' + i * 30 + 'deg)';
      spoke.style.webkitAnimationDelay = spoke.style.animationDelay = (i - 12) / 12 + 's';
      el.appendChild(spoke);
    }
    return el;
  }

  function seekRange(video) {
    var s = video.seekable;
    return s.length && s.end(s.length - 1) > s.start(0) ? { start: s.start(0), end: s.end(s.length - 1) } : null;
  }

  /** Title and a message; a tap opens the widget's settings to set the link. */
  function showNotice(ctx, text) {
    var notice = LD.el('div', 'col fill');
    LD.clear(ctx.el);
    notice.appendChild(LD.el('div', 'widget-title', LD.t('Video')));
    notice.appendChild(LD.el('div', 'widget-msg', text));
    LD.onTap(notice, ctx.openSettings);
    ctx.el.appendChild(notice);
  }

  // Safari's own player decodes MP4 and HLS (iOS 9 has nothing a player library could use for DASH), with our controls
  // in place of Safari's, which have no way to leave out full screen.
  function player(ctx, url) {
    var video = LD.el('video', 'media-fill');
    var tapArea = LD.el('div', 'media-fill');
    var bar = LD.el('div', 'row video-bar');
    var playButton = LD.button('', 'video-btn', togglePlay);
    var time = LD.el('span', 'video-time');
    var seek = LD.slider(false, function (percent) {
      var range = seekRange(video);
      if (range) { video.currentTime = range.start + (range.end - range.start) * percent / 100; }
      wake();
    });
    var liveButton = LD.button(LD.t('Live'), 'video-live', goLive);
    var muteButton = LD.button('', 'video-btn', toggleMute);
    var loading = spinner();
    var liveGap = Infinity;
    var hideTimer = null;
    var ticker = setInterval(function () { showPosition(); showLoading(); }, 1000);
    var offDim = LD.onDim(function (dim) {
      if (dim) { video.pause(); } // no video playing all night on an always-on iPad
    });

    function showPlaying() {
      LD.clear(playButton);
      playButton.appendChild(LD.icon(video.paused ? 'play' : 'pause', 26));
      wake();
    }

    // While starting, after a seek, and whenever the stream runs dry and Safari refetches.
    function showLoading() {
      var waiting = video.seeking || !video.paused && video.readyState < HAVE_FUTURE_DATA;
      loading.style.display = waiting ? '' : 'none';
    }

    function showMuted() {
      LD.clear(muteButton);
      muteButton.appendChild(LD.icon(video.muted ? 'mute' : 'speaker', 22));
    }

    function showPosition() {
      var range = seekRange(video);
      var live = video.duration === Infinity;
      var behind = 0;
      if (live && range) {
        liveGap = Math.min(liveGap, range.end - video.currentTime);
        behind = range.end - video.currentTime - liveGap;
        behind = behind > LIVE_SLACK ? behind : 0;
      }
      liveButton.style.display = live ? '' : 'none';
      liveButton.className = 'video-live' + (behind ? ' behind' : '');
      if (live) {
        time.textContent = behind ? '-' + LD.formatTime(behind) : '';
      } else {
        time.textContent = LD.formatTime(video.currentTime) + ' / ' + LD.formatTime(video.duration || 0);
      }
      seek.el.style.visibility = range ? '' : 'hidden';
      if (range) { seek.set((video.currentTime - range.start) / (range.end - range.start) * 100); }
    }

    function togglePlay() {
      if (video.paused) { video.play(); } else { video.pause(); }
    }

    function toggleMute() {
      video.muted = !video.muted;
      showMuted();
      wake();
    }

    function goLive() {
      var range = seekRange(video);
      if (range) { video.currentTime = range.end; }
      if (video.paused) { video.play(); }
      wake();
    }

    // Controls show on a tap and fade while the video plays.
    function wake() {
      bar.className = 'row video-bar';
      clearTimeout(hideTimer);
      if (!video.paused) { hideTimer = setTimeout(function () { bar.className += ' hidden'; }, HIDE_CONTROLS_AFTER); }
    }

    function stop() {
      clearInterval(ticker);
      clearTimeout(hideTimer);
      offDim();
      video.pause();
      video.removeAttribute('src'); // stops the download too
      video.load();
    }

    video.loop = !!ctx.settings.loop;
    video.muted = !ctx.settings.sound;
    video.autoplay = true; // ignored by iOS 9, which waits for a tap
    video.setAttribute('playsinline', '');
    video.setAttribute('webkit-playsinline', '');
    video.addEventListener('play', showPlaying, false);
    video.addEventListener('pause', showPlaying, false);
    video.addEventListener('loadedmetadata', showPosition, false);
    LD.each(['play', 'playing', 'pause', 'waiting', 'stalled', 'seeking', 'seeked', 'canplay'], function (name) {
      video.addEventListener(name, showLoading, false);
    });
    video.addEventListener('webkitbeginfullscreen', function () { video.webkitExitFullscreen(); }, false);
    video.addEventListener('error', function () {
      var code = video.error && video.error.code;
      stop();
      ctx.el.className = ctx.el.className.replace(/ media/g, '');
      showNotice(ctx, LD.t('Can\'t play this video.'));
      ctx.api('GET', LD.tokenUrl('/api/video/problem', 'url', url), null, function (err, d) {
        var reason = d && d.problem ? LD.t(PROBLEMS[d.problem], d) : (ERRORS[code] ? LD.t(ERRORS[code]) : '');
        showNotice(ctx, LD.t('Can\'t play this video.') + (reason ? ' ' + reason : '') + ' ' + LD.t('Tap to change the link.'));
      });
    }, false);
    video.src = LD.tokenUrl('/api/video', 'url', url); // through the Mac, see agent/video.py
    LD.onTap(tapArea, function () {
      if (video.paused) { video.play(); } else if (/hidden/.test(bar.className)) { wake(); } else { bar.className += ' hidden'; }
    });

    seek.el.className += ' grow';
    bar.appendChild(playButton);
    bar.appendChild(time);
    bar.appendChild(seek.el);
    bar.appendChild(liveButton);
    if (CAN_MUTE) { bar.appendChild(muteButton); }
    bar.appendChild(LD.button(LD.icon('sliders', 22), 'video-btn', ctx.openSettings));
    ctx.el.className += ' media';
    ctx.el.appendChild(video);
    ctx.el.appendChild(loading);
    ctx.el.appendChild(tapArea);
    ctx.el.appendChild(bar);
    showLoading();
    showPlaying();
    showMuted();
    showPosition();
    return { destroy: stop };
  }

  LD.registerWidget({
    type: 'video',
    name: 'Video',
    icon: 'video',
    color: '#5e5ce6',
    size: { w: 4, h: 3 },
    refresh: 0,
    permissions: ['video'],
    settings: [
      { key: 'url', label: 'MP4 or HLS (.m3u8) link', type: 'text', 'default': '', paste: true,
        footer: 'Plays MP4 files (H.264) and HLS streams (.m3u8). Not DASH (.mpd), protected (DRM) video or web pages such as YouTube.' }
    ].concat(CAN_MUTE ? [{ key: 'sound', label: 'Sound', type: 'checkbox', 'default': false }] : [], [
      { key: 'loop', label: 'Loop', type: 'checkbox', 'default': true }
    ]),
    create: function (ctx) {
      var url = (ctx.settings.url || '').trim();
      if (/^https?:\/\//.test(url)) { return player(ctx, url); }
      showNotice(ctx, LD.t('Tap to add an MP4 or HLS (.m3u8) link.'));
      return {};
    }
  });
})();
