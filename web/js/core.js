/* Afterdeck core: API, UI kit and widget registry. ES5 only: this runs on Safari 9 (iOS 9.3.5). */
(function () {
  'use strict';

  var LD = window.LD = {};
  var TOKEN_KEY = 'afterdeck.token';
  var SVG_NS = 'http://www.w3.org/2000/svg';
  var failures = 0;
  var statusListeners = [];

  function storageGet(key) {
    try { return localStorage.getItem(key); } catch (e) { return null; }
  }

  function storageSet(key, value) {
    try { localStorage.setItem(key, value); } catch (e) { /* private browsing */ }
  }

  LD.each = function (list, fn) {
    for (var i = 0; i < list.length; i += 1) { fn(list[i], i); }
  };

  // The home-screen bookmark keeps ?t=..., so the token survives clearing Safari data.
  var match = /[?&]t=([^&#]+)/.exec(location.search);
  LD.token = match ? decodeURIComponent(match[1]) : (storageGet(TOKEN_KEY) || '');
  if (match) { storageSet(TOKEN_KEY, LD.token); }

  LD.setToken = function (token) {
    LD.token = token;
    storageSet(TOKEN_KEY, token);
  };

  // 'mac' | 'windows': what the agent runs on, from /api/bootstrap
  LD.platform = 'mac';

  // 'online' | 'offline' | 'unauthorized'
  LD.status = 'online';
  LD.onStatus = function (fn) { statusListeners.push(fn); };

  function setStatus(status) {
    if (status === LD.status) { return; }
    LD.status = status;
    LD.each(statusListeners, function (fn) { fn(status); });
  }

  /** An error from the agent ({ error, i18n: [english, values] }) in the iPad's language; values such as a
   *  System Settings path are translated too, and names pass through unchanged. */
  LD.errorText = function (data) {
    if (!data.i18n) { return LD.t(data.error); }
    var values = {};
    for (var k in data.i18n[1]) {
      if (data.i18n[1].hasOwnProperty(k)) { values[k] = LD.t(data.i18n[1][k]); }
    }
    return LD.t(data.i18n[0], values);
  };

  // Requests the Mac may take longer to answer: its own time limit for the work, plus a few seconds.
  var SLOW_REQUESTS = {
    '/api/shortcuts/run': 65000,
    '/api/commands/run': 35000,
    '/api/speedtest/run': 65000,
    '/api/notifications': 125000, // setting up Focus signs two Shortcuts
    '/api/reminders': 25000,
    '/api/github': 25000,
    '/api/calendar': 75000 // the first time, macOS asks for calendar access
  };

  /** JSON request to the agent; callback(err, data). Network errors flip the status to 'offline'. */
  LD.api = function (method, path, body, callback) {
    var xhr = new XMLHttpRequest();
    var finished = false;

    function finish(err, data) {
      if (finished) { return; }
      finished = true;
      if (callback) { callback(err, data); }
    }

    xhr.open(method, path, true);
    xhr.timeout = SLOW_REQUESTS[path.split('?')[0]] || 10000;
    xhr.setRequestHeader('X-Token', LD.token);
    xhr.onreadystatechange = function () {
      if (xhr.readyState !== 4) { return; }
      if (xhr.status === 0) {
        failures += 1;
        if (failures >= 2) { setStatus('offline'); }
        finish(LD.t('Mac unreachable'));
        return;
      }
      failures = 0;
      if (xhr.status === 401) {
        setStatus('unauthorized');
        finish(LD.t('Wrong or missing token'));
        return;
      }
      setStatus('online');
      var data = null;
      try { data = JSON.parse(xhr.responseText); } catch (e) { data = null; }
      if (xhr.status >= 400) {
        finish(data && data.error ? LD.errorText(data) : LD.t('Error {code}', { code: xhr.status }));
        return;
      }
      finish(null, data);
    };
    if (body === null || body === undefined) {
      xhr.send();
    } else {
      xhr.setRequestHeader('Content-Type', 'application/json');
      xhr.send(JSON.stringify(body));
    }
  };

  // ---- Live updates: one server-sent events stream carries every subscribed topic ----

  var liveHandlers = {};
  var liveLast = {};
  var liveSource = null;
  var liveTopics = '';
  var liveTimer = null;
  var liveHeard = 0; // when the stream last said anything, pings included
  var versionListeners = [];
  // The agent pings every 15 s. Safari on iOS 9 sometimes leaves a stream hanging after Wi-Fi drops or the iPad sleeps,
  // without an error and without reconnecting, so a stream that says nothing for this long is replaced.
  var LIVE_SILENCE_MS = 45000;

  function heard() { liveHeard = Date.now(); }

  function restartLive() {
    if (liveSource) { liveSource.close(); }
    liveSource = null;
    liveTopics = '';
    connectLive();
  }

  setInterval(function () {
    if (!liveSource || LD.status === 'unauthorized') { return; }
    if (liveSource.readyState === 2 || Date.now() - liveHeard > LIVE_SILENCE_MS) { restartLive(); }
  }, 10000);

  /** Calls fn(version) with the agent's version each time the live stream (re)connects. */
  LD.onAgentVersion = function (fn) { versionListeners.push(fn); };

  function connectLive() {
    liveTimer = null;
    var topics = [];
    for (var t in liveHandlers) {
      if (liveHandlers.hasOwnProperty(t) && liveHandlers[t].length) { topics.push(t); }
    }
    topics.sort();
    if (topics.join(',') === liveTopics && liveSource && liveSource.readyState !== 2) { return; } // 2: closed, e.g. after a wrong token
    if (liveSource) { liveSource.close(); }
    liveSource = null;
    liveTopics = topics.join(',');
    if (!topics.length) { return; }
    liveSource = new EventSource(LD.tokenUrl('/api/events', 'topics', liveTopics));
    heard();
    liveSource.onopen = function () {
      heard();
      setStatus('online');
    };
    liveSource.onerror = function () { setStatus('offline'); }; // EventSource reconnects by itself; the watchdog covers when it doesn't
    liveSource.addEventListener('ping', heard, false);
    liveSource.addEventListener('hello', function (e) {
      heard();
      var version = JSON.parse(e.data).version;
      LD.each(versionListeners, function (fn) { fn(version); });
    }, false);
    LD.each(topics, function (topic) {
      liveSource.addEventListener(topic, function (e) {
        heard();
        liveLast[topic] = JSON.parse(e.data);
        LD.each((liveHandlers[topic] || []).slice(), function (fn) { fn(liveLast[topic]); });
      }, false);
    });
  }

  /** Calls fn(data) with the topic's current state and again on every change. Returns an unsubscribe function. */
  LD.subscribe = function (topic, fn) {
    var list = liveHandlers[topic] || (liveHandlers[topic] = []);
    list.push(fn);
    if (liveLast[topic]) {
      setTimeout(function () { if (list.indexOf(fn) >= 0) { fn(liveLast[topic]); } }, 0);
    }
    if (!liveTimer) { liveTimer = setTimeout(connectLive, 50); }
    return function () {
      var i = list.indexOf(fn);
      if (i >= 0) { list.splice(i, 1); }
      if (!liveTimer) { liveTimer = setTimeout(connectLive, 50); }
    };
  };

  // ---- DOM helpers ----

  LD.el = function (tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  };

  /**
   * Tap that fires as the finger lifts. iOS 9 home-screen apps delay `click` by about 350 ms;
   * cancelling touchend also stops that late click from landing on whatever opens underneath.
   */
  LD.onTap = function (el, fn) {
    var x = 0;
    var y = 0;
    var moved = true;
    el.addEventListener('touchstart', function (e) {
      x = e.touches[0].clientX;
      y = e.touches[0].clientY;
      moved = e.touches.length > 1;
    }, false);
    el.addEventListener('touchmove', function (e) {
      var t = e.touches[0];
      if (Math.abs(t.clientX - x) > 10 || Math.abs(t.clientY - y) > 10) { moved = true; }
    }, false);
    el.addEventListener('touchend', function (e) {
      if (moved) { return; }
      moved = true;
      e.preventDefault();
      e.stopPropagation();
      fn(e);
    }, false);
    el.addEventListener('click', function (e) {
      e.stopPropagation();
      fn(e);
    }, false);
  };

  /** Button; label may be a string or a node (e.g. an icon). */
  LD.button = function (label, className, onTap) {
    var b = LD.el('button', className || 'btn');
    b.type = 'button';
    if (typeof label === 'string') { b.textContent = label; } else if (label) { b.appendChild(label); }
    LD.onTap(b, function (e) {
      e.preventDefault();
      onTap(e);
    });
    return b;
  };

  LD.clear = function (node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
  };

  /** Replaces a widget's content with a short message, such as an error or an empty state. */
  LD.message = function (node, text) {
    LD.clear(node);
    node.appendChild(LD.el('div', 'widget-msg', text));
  };

  /** A list row's text: a title over a grey detail line, each cut short with an ellipsis. */
  LD.itemText = function (title, meta) {
    var text = LD.el('div', 'grow item-text');
    text.appendChild(LD.el('div', 'ellipsis', title));
    text.appendChild(LD.el('div', 'item-meta ellipsis', meta));
    return text;
  };

  LD.pad2 = function (n) { return n < 10 ? '0' + n : String(n); };

  /** A settings text area's "Label | value" lines as [{ label, value }]; a line with no label is its own label. */
  LD.parseLines = function (text) {
    var items = [];
    LD.each(text.split('\n'), function (line) {
      var parts = line.split('|');
      var value = parts[parts.length - 1].trim();
      if (value) { items.push({ label: parts[0].trim() || value, value: value }); }
    });
    return items;
  };

  // The Mac's clock, which the iPad shows: old iPads drift, and their time zone may be wrong.
  var macSkew = 0; // Mac minus iPad, in ms
  var macOffset = null; // the Mac's UTC offset in s, once known

  /** Records the Mac's time (ms since 1970) from one of its answers, and its UTC offset in seconds when given. */
  LD.setMacTime = function (now, offset) {
    macSkew = now - Date.now();
    if (offset !== undefined) { macOffset = offset; }
  };

  /** Now on the Mac's clock, in ms since 1970. */
  LD.macNow = function () { return Date.now() + macSkew; };

  /** The wall time in a zone offset seconds east of UTC, read with getUTCHours() and the like (Safari 9 has no Intl). */
  LD.macDate = function (offset) { return new Date(LD.macNow() + offset * 1000); };

  /** The wall time on the Mac, read like LD.macDate (in the iPad's own zone until the Mac's is known). */
  LD.macWall = function () {
    return LD.macDate(macOffset === null ? -new Date().getTimezoneOffset() * 60 : macOffset);
  };

  /** A wall time from LD.macDate as the clock shows it: "09:30" or "9:30 AM". */
  LD.wallTime = function (wall) {
    return LD.clockTime(LD.pad2(wall.getUTCHours()) + ':' + LD.pad2(wall.getUTCMinutes()));
  };

  /** A time zone's UTC offset in seconds, from the Mac (Safari 9 has no Intl); also records the Mac's time. */
  LD.zoneOffset = function (zone, callback) {
    LD.api('GET', '/api/time?tz=' + encodeURIComponent(zone), null, function (err, data) {
      if (err) {
        callback(err);
        return;
      }
      LD.setMacTime(data.now);
      callback(null, data.offset);
    });
  };

  /** The page set to show automatically in this hour of a wall time from LD.macWall, or -1. A page's showAt is the hour
   *  and showOn 'daily', 'weekdays' or 'weekends'. */
  LD.scheduledPage = function (pages, wall) {
    var weekend = wall.getUTCDay() === 0 || wall.getUTCDay() === 6;
    for (var i = 0; i < pages.length; i += 1) {
      var p = pages[i];
      if (p.showAt === wall.getUTCHours() && (p.showOn === 'weekdays' ? !weekend : p.showOn !== 'weekends' || weekend)) {
        return i;
      }
    }
    return -1;
  };

  /** A wall time from LD.macDate as its 'YYYY-MM-DD' day. */
  LD.isoDay = function (wall) {
    return wall.getUTCFullYear() + '-' + LD.pad2(wall.getUTCMonth() + 1) + '-' + LD.pad2(wall.getUTCDate());
  };

  /** Playback position as "m:ss", or "h:mm:ss" past an hour. */
  LD.formatTime = function (seconds) {
    seconds = Math.max(0, Math.round(seconds));
    var h = Math.floor(seconds / 3600);
    var m = Math.floor(seconds / 60) % 60;
    return (h ? h + ':' + LD.pad2(m) : m) + ':' + LD.pad2(seconds % 60);
  };

  LD.formatBytes = function (n) {
    var units = ['B', 'KB', 'MB', 'GB', 'TB'];
    var i = 0;
    while (n >= 1024 && i < units.length - 1) {
      n /= 1024;
      i += 1;
    }
    return (n >= 100 || i === 0 ? Math.round(n) : n.toFixed(1)) + ' ' + units[i];
  };

  /** A stable, pleasant colour gradient for a name, like an app icon. */
  var TINTS = [['#ff5f6d', '#d62f5e'], ['#ff9f0a', '#e8590c'], ['#ffd60a', '#f0a202'], ['#34c759', '#1e9c48'],
    ['#64d2ff', '#0a84ff'], ['#5e5ce6', '#3634a3'], ['#bf5af2', '#8e2fc2'], ['#ff375f', '#c41e4a']];
  LD.tint = function (name) {
    var h = 0;
    for (var i = 0; i < name.length; i += 1) { h = (h * 31 + name.charCodeAt(i)) % 9973; }
    var t = TINTS[h % TINTS.length];
    return 'linear-gradient(to bottom, ' + t[0] + ', ' + t[1] + ')';
  };

  /** Current place { name, lat, lon, timezone }: the iPad's own position, else the Mac's public IP. Shared for 30 min. */
  var place = null;
  var placeAt = 0;
  var placeWaiting = null;
  LD.locate = function (callback) {
    if (place && new Date().getTime() - placeAt < 1800000) {
      callback(null, place);
      return;
    }
    if (placeWaiting) {
      placeWaiting.push(callback);
      return;
    }
    placeWaiting = [callback];
    var asked = false;
    function ask(query) {
      if (asked) { return; }
      asked = true;
      LD.api('GET', '/api/locate' + query, null, function (err, data) {
        var waiting = placeWaiting;
        placeWaiting = null;
        if (!err) {
          place = data;
          placeAt = new Date().getTime();
        }
        LD.each(waiting, function (cb) { cb(err, data); });
      });
    }
    if (!navigator.geolocation) {
      ask('');
      return;
    }
    // iPadOS 10+ refuses location to plain-HTTP pages, and a prompt left unanswered never calls back.
    setTimeout(function () { ask(''); }, 15000);
    navigator.geolocation.getCurrentPosition(function (p) {
      ask('?lat=' + p.coords.latitude + '&lon=' + p.coords.longitude);
    }, function () { ask(''); }, { timeout: 10000, maximumAge: 1800000 });
  };

  /** API address carrying the token, for what can't send the X-Token header: images and video. */
  LD.tokenUrl = function (path, name, value) {
    return path + '?t=' + encodeURIComponent(LD.token) + '&' + name + '=' + encodeURIComponent(value);
  };

  /** URL of a real icon served by the agent: { app: 'Safari' } or { url: 'https://github.com' }. */
  LD.iconUrl = function (q) {
    return q.app ? LD.tokenUrl('/api/icon', 'app', q.app) : LD.tokenUrl('/api/icon', 'url', q.url);
  };

  /** Swaps a lettered tile for the real icon once it loads; the letter stays if there is none. */
  LD.realIcon = function (tile, q) {
    var img = new Image();
    img.onload = function () {
      tile.textContent = '';
      tile.className += q.app ? ' real-app' : ' real-site';
      tile.style.backgroundImage = 'url("' + img.src + '")';
    };
    img.src = LD.iconUrl(q);
  };

  // ---- Icons (SF Symbols-like, 24x24 grid) ----

  /** Builds an <svg> from parts: [tag, attrs] pairs. Fill defaults to currentColor. */
  LD.svg = function (parts, size, viewBox) {
    var svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('width', size);
    svg.setAttribute('height', size);
    svg.setAttribute('viewBox', viewBox || '0 0 24 24');
    LD.each(parts, function (part) {
      var node = document.createElementNS(SVG_NS, part[0]);
      var attrs = part[1];
      for (var k in attrs) { if (attrs.hasOwnProperty(k)) { node.setAttribute(k, attrs[k]); } }
      svg.appendChild(node);
    });
    return svg;
  };

  function stroke(d, width) {
    return ['path', { d: d, fill: 'none', stroke: 'currentColor', 'stroke-width': width || 2,
      'stroke-linecap': 'round', 'stroke-linejoin': 'round' }];
  }
  function fill(d) { return ['path', { d: d, fill: 'currentColor' }]; }

  var MIC = [fill('M12 2.8a3.2 3.2 0 0 0-3.2 3.2v5.5a3.2 3.2 0 0 0 6.4 0V6A3.2 3.2 0 0 0 12 2.8z'),
    stroke('M6.3 11.2a5.7 5.7 0 0 0 11.4 0M12 17v3.5M9 20.5h6')];
  var SPEAKER = 'M3 9.6v4.8c0 .6.4 1 1 1h2.8l4.4 3.8c.6.5 1.8.1 1.8-.8V5.6c0-.9-1.2-1.3-1.8-.8L6.8 8.6H4c-.6 0-1 .4-1 1z';
  LD.ICONS = {
    play: [fill('M7 4.6v14.8c0 .8.9 1.3 1.6.9l11.6-7.4c.6-.4.6-1.4 0-1.8L8.6 3.7C7.9 3.3 7 3.8 7 4.6z')],
    pause: [fill('M6.5 4h3a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM14.5 4h3a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z')],
    forward: [fill('M2.5 6.6v10.8c0 .8.9 1.2 1.5.8L11.5 13v4.4c0 .8.9 1.2 1.5.8l8-5.4c.6-.4.6-1.2 0-1.6l-8-5.4c-.6-.4-1.5 0-1.5.8V11L4 5.8c-.6-.4-1.5 0-1.5.8z')],
    backward: [fill('M21.5 6.6v10.8c0 .8-.9 1.2-1.5.8L12.5 13v4.4c0 .8-.9 1.2-1.5.8l-8-5.4c-.6-.4-.6-1.2 0-1.6l8-5.4c.6-.4 1.5 0 1.5.8V11L20 5.8c.6-.4 1.5 0 1.5.8z')],
    speaker: [fill(SPEAKER), stroke('M16 9.2a4 4 0 0 1 0 5.6'), stroke('M18.6 6.6a7.6 7.6 0 0 1 0 10.8')],
    speakerLow: [fill(SPEAKER), stroke('M16 9.2a4 4 0 0 1 0 5.6')],
    mute: [fill(SPEAKER), stroke('M16.5 9.5l5 5M21.5 9.5l-5 5')],
    lock: [fill('M6.5 10.5h11a1.5 1.5 0 0 1 1.5 1.5v7.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 19.5V12a1.5 1.5 0 0 1 1.5-1.5z'), stroke('M8 10.5V8a4 4 0 0 1 8 0v2.5', 2.2)],
    display: [stroke('M4.5 4.5h15a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 15V6a1.5 1.5 0 0 1 1.5-1.5zM9 20.5h6M12 16.5v4')],
    moon: [fill('M20.2 14.6A8.4 8.4 0 0 1 9.4 3.8a8.6 8.6 0 1 0 10.8 10.8z')],
    sun: [['circle', { cx: 12, cy: 12, r: 4.2, fill: 'currentColor' }],
      stroke('M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4')],
    plus: [stroke('M12 5v14M5 12h14', 2.4)],
    minus: [stroke('M6.5 12h11', 2.8)],
    xmark: [stroke('M7 7l10 10M17 7L7 17', 2.2)],
    check: [stroke('M5 12.5l4.5 4.5L19 7.5', 2.4)],
    headphones: [stroke('M4.5 15v-3a7.5 7.5 0 0 1 15 0v3', 1.8), fill('M4 14h3.5v6.5H5.5A1.5 1.5 0 0 1 4 19zM20 14h-3.5v6.5h2A1.5 1.5 0 0 0 20 19z')],
    airplay: [stroke('M7 17H5.5A1.5 1.5 0 0 1 4 15.5v-9A1.5 1.5 0 0 1 5.5 5h13A1.5 1.5 0 0 1 20 6.5v9a1.5 1.5 0 0 1-1.5 1.5H17', 1.8), fill('M12 13.5l5 6.5H7z')],
    circle: [['circle', { cx: 12, cy: 12, r: 9.5, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.6 }]],
    checkCircle: [['circle', { cx: 12, cy: 12, r: 10.5, fill: 'currentColor' }],
      ['path', { d: 'M7.5 12.3l3 3 6-6.3', fill: 'none', stroke: '#fff', 'stroke-width': 2.2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }]],
    pencil: [stroke('M4.5 19.5l1-4.2L15.8 5a2.1 2.1 0 0 1 3 3L8.6 18.4z M14 6.8l3 3')],
    bolt: [fill('M13.5 2L4.8 13.4c-.3.4 0 1 .5 1h5.7l-1.4 7.1c-.1.5.6.8.9.4l8.7-11.4c.3-.4 0-1-.5-1H13L14.4 2.4c.1-.5-.6-.8-.9-.4z')],
    music: [stroke('M9 18V6.5l10-2.5v11.5'), ['circle', { cx: 6.5, cy: 18, r: 2.6, fill: 'currentColor' }],
      ['circle', { cx: 16.5, cy: 15.5, r: 2.6, fill: 'currentColor' }]],
    mic: MIC,
    micSlash: MIC.concat([stroke('M4 3.5l16 17', 2.4)]),
    phoneDown: [fill('M2.6 13.4c5.2-4.6 13.6-4.6 18.8 0 .5.5.6 1.2.2 1.8l-1.5 2c-.4.5-1 .6-1.5.3l-2.4-1.3c-.4-.2-.6-.6-.6-1.1v-1.8a10 10 0 0 0-5.2 0v1.8c0 .5-.2.9-.6 1.1l-2.4 1.3c-.5.3-1.1.2-1.5-.3l-1.5-2c-.4-.6-.3-1.3.2-1.8z')],
    video: [fill('M2.5 8a2.2 2.2 0 0 1 2.2-2.2h8.6A2.2 2.2 0 0 1 15.5 8v8a2.2 2.2 0 0 1-2.2 2.2H4.7A2.2 2.2 0 0 1 2.5 16z'), fill('M16.8 10.3l4.7-3v9.4l-4.7-3z')],
    battery: [stroke('M3.5 8.2A1.7 1.7 0 0 1 5.2 6.5h11.6a1.7 1.7 0 0 1 1.7 1.7v7.6a1.7 1.7 0 0 1-1.7 1.7H5.2a1.7 1.7 0 0 1-1.7-1.7zM21 10.5v3', 1.8), fill('M6 9h8v6H6z')],
    bell: [fill('M12 2.5a1.2 1.2 0 0 0-1.2 1.2v.6A6 6 0 0 0 6 10.2v4.3l-1.7 2.2c-.4.5 0 1.3.6 1.3h14.2c.6 0 1-.8.6-1.3L18 14.5v-4.3a6 6 0 0 0-4.8-5.9v-.6A1.2 1.2 0 0 0 12 2.5zM9.5 19.3a2.5 2.5 0 0 0 5 0z')],
    location: [fill('M20.6 3.4L3.6 10.5c-.5.2-.4.9.1 1l6.9 1.9 1.9 6.9c.1.5.8.6 1 .1l7.1-17c.2-.4-.2-.8-.6-.6z')],
    soccer: [['circle', { cx: 12, cy: 12, r: 9.3, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.7 }],
      fill('M12 8.3l3.5 2.5-1.3 4.1H9.8l-1.3-4.1z'), stroke('M12 8.3V3.2M15.5 10.8l4.8-1.6M14.2 14.9l3 4.1M9.8 14.9l-3 4.1M8.5 10.8L3.7 9.2', 1.4)],
    arrowDown: [stroke('M12 4.5v15M6 13.5l6 6 6-6', 2.2)],
    arrowsUpDown: [stroke('M8 19.5V5M4 9l4-4 4 4M16 4.5V19M12 15l4 4 4-4', 2.2)],
    arrowUp: [stroke('M12 19.5v-15M6 10.5l6-6 6 6', 2.2)],
    chevronLeft: [stroke('M15 5l-7 7 7 7', 2.4)],
    chevronRight: [stroke('M9 5l7 7-7 7', 2.4)],
    chevronUp: [stroke('M5 15l7-7 7 7', 2.4)],
    chevronDown: [stroke('M5 9l7 7 7-7', 2.4)],
    trash: [stroke('M4.5 6.5h15M9.5 6.5V4.5h5v2M6.5 6.5l1 13a1 1 0 0 0 1 1h7a1 1 0 0 0 1-1l1-13')],
    grid: [fill('M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z')],
    timeMachine: [stroke('M4.2 12a7.8 7.8 0 1 0 2.3-5.5M4 4v4h4M12 8v4.3l3 1.8')],
    eject: [fill('M12 4.5l7.5 8.5h-15zM4.5 16h15v3h-15z')],
    photo: [stroke('M4.5 5h15A1.5 1.5 0 0 1 21 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5v-11A1.5 1.5 0 0 1 4.5 5z', 1.8),
      fill('M5.5 17l4.5-5.5 3.5 4 2.5-2.5 2.5 4z'), ['circle', { cx: 15.5, cy: 9.2, r: 1.6, fill: 'currentColor' }]],
    globe: [['circle', { cx: 12, cy: 12, r: 9, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.8 }],
      stroke('M3 12h18M12 3c-2.6 2.6-3.6 5.6-3.6 9s1 6.4 3.6 9M12 3c2.6 2.6 3.6 5.6 3.6 9s-1 6.4-3.6 9', 1.8)],
    flame: [stroke('M12 21c-3.6 0-6.5-2.6-6.5-6.2 0-3.3 2.4-5.3 3.6-8 .9 1.6 1.6 2.6 2.9 3.3.2-2.7 1.1-5.1 2.9-7.1.4 3.3 3.6 6.1 3.6 10.4C18.5 18.1 15.6 21 12 21z', 1.8)],
    hourglass: [stroke('M6.5 3.5h11M6.5 20.5h11M8 3.5c0 4.5 8 5 8 8.5s-8 4-8 8.5M16 3.5c0 4.5-8 5-8 8.5s8 4 8 8.5', 1.8)],
    clipboard: [stroke('M9 4.5h6v2.5H9zM9 5.5H6.5A1.5 1.5 0 0 0 5 7v12.5A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V7a1.5 1.5 0 0 0-1.5-1.5H15M8.5 11.5h7M8.5 15h5', 1.8)],
    envelope: [stroke('M4.5 6h15A1.5 1.5 0 0 1 21 7.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 16.5v-9A1.5 1.5 0 0 1 4.5 6zM3.5 7l8.5 6.5L20.5 7', 1.8)],
    clock: [['circle', { cx: 12, cy: 12, r: 9, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }], stroke('M12 7v5.2l3.4 2.1')],
    cloud: [fill('M7.4 19.5h10.2a4.3 4.3 0 0 0 .5-8.6 6 6 0 0 0-11.4 1.3 3.7 3.7 0 0 0 .7 7.3z')],
    gauge: [stroke('M4 16.5a8 8 0 1 1 16 0'), stroke('M12 16.5l3.8-4.6'), ['circle', { cx: 12, cy: 16.5, r: 1.8, fill: 'currentColor' }]],
    apps: [fill('M4 4.5h4v4H4zM4 10h4v4H4zM4 15.5h4v4H4z'), stroke('M11 6.5h9M11 12h9M11 17.5h9')],
    calendar: [stroke('M5 5.5h14a1.5 1.5 0 0 1 1.5 1.5v12a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19V7A1.5 1.5 0 0 1 5 5.5zM3.5 10h17M8 3.5v3.5M16 3.5v3.5')],
    layers: [fill('M12 3.2l8.6 4.9-8.6 4.9-8.6-4.9z'), stroke('M3.4 12.2l8.6 4.9 8.6-4.9M3.4 16.2l8.6 4.9 8.6-4.9')],
    chat: [fill('M12 3.5c-4.9 0-8.5 3.4-8.5 7.7 0 2.2 1 4.2 2.6 5.6l-.6 3.7 4-1.8c.8.2 1.6.3 2.5.3 4.9 0 8.5-3.4 8.5-7.8S16.9 3.5 12 3.5z')],
    sliders: [stroke('M4 7.5h16M4 16.5h16'), ['circle', { cx: 9, cy: 7.5, r: 2.8, fill: 'currentColor' }],
      ['circle', { cx: 15, cy: 16.5, r: 2.8, fill: 'currentColor' }]],
    trackpad: [stroke('M4.5 6.5a2 2 0 0 1 2-2h11a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2h-11a2 2 0 0 1-2-2zM4.5 15.5h15M12 15.5v4', 1.8)],
    newspaper: [stroke('M5 4.5h11.5v14a1.5 1.5 0 0 0 1.5 1.5H6.5A1.5 1.5 0 0 1 5 18.5z', 2), stroke('M16.5 9H19v9.5a1.5 1.5 0 0 1-3 0', 2),
      stroke('M8 8.5h5.5M8 12h5.5M8 15.5h3.5', 2)],
    pullRequest: [['circle', { cx: 6, cy: 5.5, r: 2.3, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }],
      ['circle', { cx: 6, cy: 18.5, r: 2.3, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }],
      ['circle', { cx: 18, cy: 18.5, r: 2.3, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }],
      stroke('M6 7.8v8.4M18 16.2V9.5a3 3 0 0 0-3-3h-3.5M13.5 4l-2.5 2.5 2.5 2.5')],
    terminal: [stroke('M4.5 4.5h15a1.5 1.5 0 0 1 1.5 1.5v12a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18V6a1.5 1.5 0 0 1 1.5-1.5zM7 9.5l3 2.5-3 2.5M12.5 15h4.5')],
    checklist: [stroke('M3.8 6.5l1.6 1.6 2.9-3M3.8 12.5l1.6 1.6 2.9-3M3.8 18.5l1.6 1.6 2.9-3M11.5 7h8.5M11.5 13h8.5M11.5 19h8.5')],
    xmarkCircle: [['circle', { cx: 12, cy: 12, r: 10, fill: 'currentColor' }],
      ['path', { d: 'M8.5 8.5l7 7M15.5 8.5l-7 7', fill: 'none', stroke: '#fff', 'stroke-width': 2, 'stroke-linecap': 'round' }]]
  };

  LD.icon = function (name, size) {
    return LD.svg(LD.ICONS[name], size || 24);
  };

  // ---- Glass ----

  var wallpaper = { sharp: '', blur: '' };
  var GLASS_TINTS = {
    dark: 'linear-gradient(to bottom, rgba(255,255,255,0.10), rgba(0,0,0,0.14))',
    light: 'linear-gradient(to bottom, rgba(255,255,255,0.66), rgba(255,255,255,0.52))',
    // Windows 11's acrylic: a flatter, more opaque tint, with no highlight at the top
    windowsDark: 'linear-gradient(to bottom, rgba(32,32,32,0.70), rgba(32,32,32,0.70))',
    windowsLight: 'linear-gradient(to bottom, rgba(243,243,243,0.74), rgba(243,243,243,0.74))'
  };
  var glassTint = GLASS_TINTS.dark;

  function tintFor(light) {
    var mode = light ? 'light' : 'dark';
    return GLASS_TINTS[LD.platform === 'windows' ? 'windows' + mode.charAt(0).toUpperCase() + mode.slice(1) : mode];
  }

  /** Light or dark appearance, like iOS: a body class for colours plus a brighter glass tint. */
  LD.setTheme = function (light) {
    var cls = document.body.className.replace(/ ?\blight\b/g, '');
    document.body.className = light ? cls + ' light' : cls;
    if (glassTint !== tintFor(light)) {
      glassTint = tintFor(light);
      LD.repaintGlass();
    }
  };

  LD.setWallpaper = function (name) {
    wallpaper.sharp = 'wallpapers/' + name + '.jpg';
    wallpaper.blur = 'wallpapers/' + name + '-blur.png';
    document.body.style.backgroundImage = 'url(' + wallpaper.sharp + ')';
    LD.repaintGlass();
  };

  /** Paints the blurred wallpaper slice that sits behind el, so it reads as frosted glass. */
  LD.paintGlass = function (el) {
    if (!wallpaper.blur) { return; }
    var r = el.getBoundingClientRect();
    var vw = window.innerWidth;
    var vh = window.innerHeight;
    var side = Math.max(vw, vh); // wallpapers are square and drawn with background-size: cover
    el.style.backgroundImage = glassTint + ', url(' + wallpaper.blur + ')';
    el.style.backgroundSize = '100% 100%, ' + side + 'px ' + side + 'px';
    el.style.backgroundPosition = '0 0, ' + Math.round((vw - side) / 2 - r.left) + 'px ' + Math.round((vh - side) / 2 - r.top) + 'px';
  };

  LD.repaintGlass = function () {
    LD.each(document.querySelectorAll('.glass'), LD.paintGlass);
  };

  // ---- Controls ----

  /** Capsule slider like Control Center; onChange(value 0-100) fires on release. */
  LD.slider = function (vertical, onChange) {
    var hit = LD.el('div', vertical ? 'slider vertical' : 'slider-hit');
    var track = vertical ? hit : LD.el('div', 'slider horizontal');
    var fillEl = LD.el('div', 'slider-fill');
    var value = 0;
    var dragging = false;
    track.appendChild(fillEl);
    if (!vertical) { hit.appendChild(track); }

    function show(v) {
      value = Math.max(0, Math.min(100, Math.round(v)));
      if (vertical) { fillEl.style.height = value + '%'; } else { fillEl.style.width = value + '%'; }
    }
    function fromTouch(e) {
      var r = track.getBoundingClientRect();
      var t = e.touches[0];
      show(vertical ? (r.bottom - t.clientY) / r.height * 100 : (t.clientX - r.left) / r.width * 100);
    }
    hit.addEventListener('touchstart', function (e) {
      e.preventDefault();
      e.stopPropagation();
      dragging = true;
      track.className += ' active';
      fromTouch(e);
    }, false);
    hit.addEventListener('touchmove', function (e) {
      e.preventDefault();
      fromTouch(e);
    }, false);
    function end() {
      if (!dragging) { return; }
      dragging = false;
      track.className = track.className.replace(' active', '');
      onChange(value);
    }
    hit.addEventListener('touchend', end, false);
    hit.addEventListener('touchcancel', end, false);
    return {
      el: hit,
      track: track,
      set: function (v) { if (!dragging) { show(v); } }
    };
  };

  /** iOS switch. */
  LD.toggle = function (on, onChange) {
    var el = LD.button('', 'switch' + (on ? ' on' : ''), function () {
      on = !on;
      el.className = 'switch' + (on ? ' on' : '');
      if (onChange) { onChange(on); }
    });
    return {
      el: el,
      get: function () { return on; },
      set: function (v) {
        on = !!v;
        el.className = 'switch' + (on ? ' on' : '');
      }
    };
  };

  var TILE_COLORS = [['#ff6b6b', '#e03e52'], ['#5e9bff', '#3a63e0'], ['#ffb347', '#f07b1d'], ['#4cd98a', '#20a35f'],
    ['#b18cff', '#7b4fe0'], ['#5ad8e6', '#1e9fc0']];

  /** Shortcuts-app style tile; run(done) does the work and calls done(err), then a checkmark flashes. */
  LD.actionTile = function (name, index, run) {
    var wrap = LD.el('div', 'tile-wrap');
    var c = TILE_COLORS[index % TILE_COLORS.length];
    var tile = LD.button(LD.icon('bolt', 24), 'tile', function () {
      run(function (err) {
        if (err) {
          LD.toast(err);
          return;
        }
        tile.replaceChild(LD.icon('check', 24), tile.firstChild);
        setTimeout(function () { tile.replaceChild(LD.icon('bolt', 24), tile.firstChild); }, 1500);
      });
    });
    tile.style.backgroundImage = 'linear-gradient(to bottom right, ' + c[0] + ', ' + c[1] + ')';
    tile.appendChild(LD.el('div', 'tile-name', name));
    wrap.appendChild(tile);
    return wrap;
  };

  /** Mutes or unmutes the Mac's mic, and the open meeting's own mute; callback(audio) on success. */
  LD.setMic = function (muted, callback) {
    LD.api('POST', '/api/mic', { muted: muted }, function (err, d) {
      if (err) {
        LD.toast(err);
        return;
      }
      if (d.app) { LD.toast(LD.t(d.micMuted ? 'Muted in {app} too' : 'Unmuted in {app} too', { app: d.app })); }
      callback(d);
    });
  };

  /** Opens a calendar event's meeting link on the Mac. */
  LD.joinMeeting = function (eventId) {
    LD.api('POST', '/api/meeting/join', { id: eventId }, function (err, d) {
      LD.toast(err || LD.t('Opening on your Mac') + (d.focus ? ' \u00B7 ' + LD.t('Focus on') : '') + (d.paused ? ' \u00B7 ' + LD.t('Music paused') : ''));
    });
  };

  // The agent's own alerts arrive as English text plus placeholders (n.i18n), so they show in the iPad's language.
  function localized(n, field) {
    var source = n.i18n && n.i18n[field];
    return source ? LD.t(source[0], source[1]) : n[field];
  }

  /** iOS notification card: app icon, app name, time, title, body; onDismiss adds a close button. */
  LD.notificationCard = function (n, onDismiss) {
    var card = LD.el('div', 'notif row');
    var icon = LD.el('div', 'notif-icon row center');
    var text = LD.el('div', 'grow');
    var meta = LD.el('div', 'row between notif-meta');
    icon.appendChild(LD.icon('bell', 18));
    LD.realIcon(icon, { app: n.app });
    meta.appendChild(LD.el('span', 'ellipsis', LD.t(n.app).toUpperCase()));
    meta.appendChild(LD.el('span', null, LD.clockTime(n.time)));
    text.appendChild(meta);
    text.appendChild(LD.el('div', 'notif-title ellipsis', localized(n, 'title')));
    if (n.body) { text.appendChild(LD.el('div', 'notif-body', localized(n, 'body'))); }
    if (n.event) {
      text.appendChild(LD.el('div', 'notif-join', LD.t('Tap to join')));
      LD.onTap(card, function () { LD.joinMeeting(n.event); });
    }
    card.appendChild(icon);
    card.appendChild(text);
    if (onDismiss) { card.appendChild(LD.button(LD.icon('xmark', 14), 'notif-close row center', onDismiss)); }
    return card;
  };

  /** A check that is true when data differs from the last data it saw, so a list is rebuilt only on change and keeps
   *  its scroll position while polling. check.reset() makes the next data count as new (after an error message). */
  LD.changed = function () {
    var last = null;
    function check(data) {
      var text = JSON.stringify(data);
      if (text === last) { return false; }
      last = text;
      return true;
    }
    check.reset = function () { last = null; };
    return check;
  };

  /** GETs path for a list that rebuilds only on change (isNew from LD.changed): show(data) on success, else the error in
   *  el. Then done(), when given. */
  LD.refreshList = function (path, el, isNew, show, done) {
    LD.api('GET', path, null, function (err, data) {
      if (err) {
        isNew.reset();
        LD.message(el, err);
      } else {
        show(data);
      }
      if (done) { done(); }
    });
  };

  /** Tabs for a sheet: a segmented control over panes [{ label, el }], showing pane index; onChange(i) on a tap. */
  LD.tabs = function (panes, index, onChange) {
    var el = LD.el('div');
    function show(i) {
      LD.each(panes, function (p, j) { p.el.className = j === i ? '' : 'hidden'; });
    }
    var picker = LD.segmented(panes.map(function (p, i) { return { value: i, label: p.label }; }), index, function (i) {
      show(i);
      if (onChange) { onChange(i); }
    });
    picker.el.className += ' sheet-tabs';
    el.appendChild(picker.el);
    LD.each(panes, function (p) { el.appendChild(p.el); });
    show(index);
    return el;
  };

  /** Segmented control; options [{ value, label }]. */
  LD.segmented = function (options, value, onChange) {
    var el = LD.el('div', 'segmented');
    var buttons = [];
    function select(v) {
      value = v;
      LD.each(options, function (o, i) { buttons[i].className = 'segment' + (String(o.value) === String(v) ? ' on' : ''); });
    }
    LD.each(options, function (o) {
      var b = LD.button(o.label, 'segment', function () {
        select(o.value);
        if (onChange) { onChange(o.value); }
      });
      buttons.push(b);
      el.appendChild(b);
    });
    select(value);
    return { el: el, get: function () { return value; } };
  };

  /** Activity-style ring; set(percent, text, subText), and relabel(label, color) to change what it stands for. */
  LD.ring = function (color, size, label) {
    var width = Math.max(6, Math.round(size / 9));
    var r = (size - width) / 2;
    var circumference = 2 * Math.PI * r;
    var cell = LD.el('div', 'ring-cell grow');
    var ring = LD.el('div', 'ring');
    var value = LD.el('div', 'ring-value row center');
    var sub = LD.el('div', 'ring-sub ellipsis');
    var svg = LD.svg([
      ['circle', { cx: size / 2, cy: size / 2, r: r, fill: 'none', stroke: color, 'stroke-opacity': 0.22, 'stroke-width': width }],
      ['circle', { cx: size / 2, cy: size / 2, r: r, fill: 'none', stroke: color, 'stroke-width': width,
        'stroke-linecap': 'round', 'stroke-dasharray': circumference, 'stroke-dashoffset': circumference,
        transform: 'rotate(-90 ' + size / 2 + ' ' + size / 2 + ')' }]
    ], size, '0 0 ' + size + ' ' + size);
    ring.style.width = size + 'px';
    ring.style.height = size + 'px';
    value.style.fontSize = Math.round(size / 4.6) + 'px';
    ring.appendChild(svg);
    ring.appendChild(value);
    var labelEl = LD.el('div', 'ring-label', label);
    cell.appendChild(ring);
    cell.appendChild(labelEl);
    cell.appendChild(sub);
    return {
      el: cell,
      relabel: function (text, newColor) {
        labelEl.textContent = text;
        svg.firstChild.setAttribute('stroke', newColor);
        svg.lastChild.setAttribute('stroke', newColor);
      },
      set: function (percent, text, subText) {
        var p = typeof percent === 'number' ? Math.max(0, Math.min(100, percent)) : 0;
        svg.lastChild.setAttribute('stroke-dashoffset', circumference * (1 - p / 100));
        value.textContent = text;
        sub.textContent = subText || '';
      }
    };
  };

  // ---- Sheets, alerts, HUD ----

  /** Form sheet with an iOS navigation bar, or on Windows a dialog with its buttons at the bottom. Returns close().
   *  opts: doneLabel, onDone (return false to stay open), onCancel. */
  LD.sheet = function (title, body, opts) {
    opts = opts || {};
    var backdrop = LD.el('div', 'backdrop');
    var sheet = LD.el('div', 'sheet');
    var bar = LD.el('div', 'sheet-bar row between');
    var scroll = LD.el('div', 'sheet-body');
    function close() {
      hideModal(backdrop);
    }
    function cancel() {
      if (opts.onCancel) { opts.onCancel(); }
      close();
    }
    function done() {
      if (opts.onDone && opts.onDone() === false) { return; }
      close();
    }
    if (LD.platform === 'windows') {
      // Windows' ContentDialog: the title on the left, and the buttons in a footer, the main one first and in the accent colour.
      var footer = LD.el('div', 'sheet-footer row');
      bar.appendChild(LD.el('div', 'sheet-title ellipsis', title));
      footer.appendChild(LD.button(opts.doneLabel || LD.t('Done'), 'btn primary grow', done));
      if (opts.onDone) { footer.appendChild(LD.button(LD.t('Cancel'), 'btn grow', cancel)); }
      scroll.appendChild(body);
      sheet.appendChild(bar);
      sheet.appendChild(scroll);
      sheet.appendChild(footer);
    } else {
      bar.appendChild(opts.onDone ? LD.button(LD.t('Cancel'), 'btn plain', cancel) : LD.el('span'));
      bar.appendChild(LD.el('div', 'sheet-title ellipsis', title));
      bar.appendChild(LD.button(opts.doneLabel || LD.t('Done'), 'btn plain bold', done));
      scroll.appendChild(body);
      sheet.appendChild(bar);
      sheet.appendChild(scroll);
    }
    backdrop.appendChild(sheet);
    backdrop.addEventListener('click', function (e) { if (e.target === backdrop) { cancel(); } }, false);
    showModal(backdrop);
    return close;
  };

  // While a modal is open the edit-mode jiggle pauses: animating every card under a fixed overlay makes old iPads flicker.
  function showModal(backdrop) {
    document.getElementById('modal-root').appendChild(backdrop);
    document.body.className += ' modal-open';
  }

  function hideModal(backdrop) {
    var root = document.getElementById('modal-root');
    if (backdrop.parentNode) { root.removeChild(backdrop); }
    if (!root.firstChild) { document.body.className = document.body.className.replace(/ modal-open/g, ''); }
  }

  /** UIAlertController-style alert. actions: [{ label, style: 'cancel'|'destructive'|'default', onTap }]. */
  LD.alert = function (title, message, actions) {
    var backdrop = LD.el('div', 'backdrop');
    var box = LD.el('div', 'alert');
    var row = LD.el('div', 'alert-actions row');
    box.appendChild(LD.el('div', 'alert-title', title));
    if (message) { box.appendChild(LD.el('div', 'alert-text', message)); }
    LD.each(actions || [{ label: LD.t('OK') }], function (a) {
      row.appendChild(LD.button(a.label, 'grow' + (a.style === 'destructive' ? ' destructive' : ''), function () {
        hideModal(backdrop);
        if (a.onTap) { a.onTap(); }
      }));
    });
    box.appendChild(row);
    backdrop.appendChild(box);
    showModal(backdrop);
  };

  LD.confirm = function (title, message, okLabel, onOk) {
    LD.alert(title, message, [{ label: LD.t('Cancel') }, { label: okLabel, style: 'destructive', onTap: onOk }]);
  };

  var toastTimer = null;
  LD.toast = function (message) {
    var toast = document.getElementById('toast');
    toast.textContent = message;
    toast.className = 'toast hidden';
    toast.offsetWidth; // restart the pop-in animation
    toast.className = 'toast';
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.className = 'toast hidden'; }, 2400);
  };

  // ---- Sound ----

  // iOS plays Web Audio only once a tap has started it, so the first tap after the page loads opens the sound.
  var audio = null;
  function openSound() {
    var Context = window.AudioContext || window.webkitAudioContext;
    if (audio || !Context) { return; }
    audio = new Context();
    var silence = audio.createBufferSource();
    silence.buffer = audio.createBuffer(1, 1, 22050);
    silence.connect(audio.destination);
    silence.start(0);
  }
  document.addEventListener('touchend', openSound, false);
  document.addEventListener('click', openSound, false);

  /** A soft two-note chime. Silent until the screen has been tapped once since the page loaded. */
  LD.chime = function () {
    if (!audio) { return; }
    LD.each([[880, 0], [1318.5, 0.18]], function (note) {
      var start = audio.currentTime + note[1];
      var tone = audio.createOscillator();
      var volume = audio.createGain();
      tone.frequency.value = note[0];
      volume.gain.setValueAtTime(0.0001, start);
      volume.gain.exponentialRampToValueAtTime(0.3, start + 0.02);
      volume.gain.exponentialRampToValueAtTime(0.0001, start + 1.2);
      tone.connect(volume);
      volume.connect(audio.destination);
      tone.start(start);
      tone.stop(start + 1.25);
    });
  };

  // ---- Widget registry (see docs/widgets.md) ----

  LD.widgets = {};
  LD.widgetTypes = [];
  var dimListeners = [];
  LD.dimmed = false;

  /** Calls fn(dimmed) whenever the screen dims or wakes. Returns an unsubscribe function. */
  LD.onDim = function (fn) {
    dimListeners.push(fn);
    return function () {
      var i = dimListeners.indexOf(fn);
      if (i >= 0) { dimListeners.splice(i, 1); }
    };
  };

  LD.setDimmed = function (dim) {
    if (dim === LD.dimmed) { return; }
    LD.dimmed = dim;
    LD.each(dimListeners.slice(), function (fn) { fn(dim); });
  };

  LD.registerWidget = function (manifest) {
    LD.widgets[manifest.type] = manifest;
    LD.widgetTypes.push(manifest.type);
  };

  // Without a touchstart listener iOS never applies :active styles.
  document.addEventListener('touchstart', function () {}, false);
})();
