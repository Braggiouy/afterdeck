(function () {
  'use strict';

  // City names that differ in Spanish are marked for translation.
  var ZONES = [['', LD.N('This Mac')], ['Pacific/Honolulu', 'Honolulu'], ['America/Los_Angeles', 'Los Angeles'],
    ['America/Denver', 'Denver'], ['America/Chicago', 'Chicago'], ['America/Mexico_City', LD.N('Mexico City')],
    ['America/New_York', LD.N('New York')], ['America/Bogota', 'Bogot\u00E1'], ['America/Santiago', 'Santiago'],
    ['America/Montevideo', 'Montevideo'], ['America/Argentina/Buenos_Aires', 'Buenos Aires'], ['America/Sao_Paulo', 'S\u00E3o Paulo'],
    ['Atlantic/Reykjavik', 'Reykjav\u00EDk'], ['Europe/London', LD.N('London')], ['Europe/Lisbon', LD.N('Lisbon')], ['Europe/Madrid', 'Madrid'],
    ['Europe/Paris', LD.N('Paris')], ['Europe/Berlin', LD.N('Berlin')], ['Europe/Oslo', 'Oslo'], ['Europe/Athens', LD.N('Athens')],
    ['Africa/Cairo', LD.N('Cairo')], ['Africa/Johannesburg', 'Johannesburg'], ['Europe/Istanbul', LD.N('Istanbul')], ['Europe/Moscow', LD.N('Moscow')],
    ['Asia/Dubai', LD.N('Dubai')], ['Asia/Kolkata', LD.N('Mumbai')], ['Asia/Bangkok', 'Bangkok'], ['Asia/Singapore', LD.N('Singapore')],
    ['Asia/Shanghai', LD.N('Shanghai')], ['Asia/Hong_Kong', 'Hong Kong'], ['Asia/Seoul', LD.N('Seoul')], ['Asia/Tokyo', LD.N('Tokyo')],
    ['Australia/Sydney', LD.N('Sydney')], ['Pacific/Auckland', 'Auckland']];
  var ZONE_OPTIONS = [];
  var ZONE_NAMES = {};
  LD.each(ZONES, function (z) {
    ZONE_OPTIONS.push({ value: z[0], label: z[1] });
    ZONE_NAMES[z[0]] = z[1];
  });
  var CITY_OPTIONS = [{ value: '', label: 'None' }].concat(ZONE_OPTIONS.slice(1)); // all but "This Mac"

  function setText(el, text) {
    if (el.textContent !== text) { el.textContent = text; }
  }

  function analogFace(size) {
    var c = size / 2;
    var parts = [['circle', { cx: c, cy: c, r: c - 1, fill: 'rgba(0,0,0,0.28)', stroke: 'rgba(255,255,255,0.12)' }]];
    for (var i = 0; i < 60; i += 1) {
      var hour = i % 5 === 0;
      var a = i * Math.PI / 30;
      var r1 = c * (hour ? 0.84 : 0.88);
      var r2 = c * 0.93;
      parts.push(['line', { x1: c + r1 * Math.sin(a), y1: c - r1 * Math.cos(a), x2: c + r2 * Math.sin(a), y2: c - r2 * Math.cos(a),
        stroke: hour ? '#fff' : 'rgba(255,255,255,0.35)', 'stroke-width': hour ? size / 90 : size / 220, 'stroke-linecap': 'round' }]);
    }
    for (var n = 1; n <= 12; n += 1) {
      var b = n * Math.PI / 6;
      parts.push(['text', { x: c + c * 0.66 * Math.sin(b), y: c - c * 0.66 * Math.cos(b) + size * 0.04,
        fill: '#fff', 'font-size': size * 0.11, 'font-weight': 500, 'text-anchor': 'middle',
        'font-family': '-apple-system, Helvetica Neue, sans-serif' }]);
    }
    // Hands: hour, minute, second (Apple's orange), centre caps.
    parts.push(['line', { x1: c, y1: c, x2: c, y2: c - c * 0.48, stroke: '#fff', 'stroke-width': size / 28, 'stroke-linecap': 'round' }]);
    parts.push(['line', { x1: c, y1: c, x2: c, y2: c - c * 0.74, stroke: '#fff', 'stroke-width': size / 40, 'stroke-linecap': 'round' }]);
    parts.push(['line', { x1: c, y1: c + c * 0.16, x2: c, y2: c - c * 0.82, stroke: '#ff9f0a', 'stroke-width': size / 110, 'stroke-linecap': 'round' }]);
    parts.push(['circle', { cx: c, cy: c, r: size / 34, fill: '#ff9f0a' }]);
    parts.push(['circle', { cx: c, cy: c, r: size / 90, fill: '#1c1c1e' }]);
    var svg = LD.svg(parts, size, '0 0 ' + size + ' ' + size);
    var texts = svg.getElementsByTagName('text');
    for (var t = 0; t < texts.length; t += 1) { texts[t].textContent = String(t + 1); }
    return svg;
  }

  LD.registerWidget({
    type: 'clock',
    name: 'Clock',
    icon: 'clock',
    color: '#3a3a3c',
    size: { w: 2, h: 2 },
    refresh: 1,
    permissions: [],
    settings: [
      { key: 'style', label: 'Style', type: 'select', 'default': 'digital', options: [
        { value: 'digital', label: 'Digital' }, { value: 'analog', label: 'Analog' }
      ] },
      { key: 'useLocation', label: 'Use Current Location', type: 'checkbox', 'default': false },
      { key: 'timezone', label: 'City', type: 'select', 'default': '', options: ZONE_OPTIONS },
      { key: 'label', label: 'Label', type: 'text', 'default': '', placeholder: 'City name' },
      { key: 'seconds', label: 'Show Seconds', type: 'checkbox', 'default': false },
      { key: 'showDate', label: 'Show Date', type: 'checkbox', 'default': true },
      { key: 'other1', label: 'Other City 1', type: 'select', 'default': '', options: CITY_OPTIONS },
      { key: 'other2', label: 'Other City 2', type: 'select', 'default': '', options: CITY_OPTIONS }
    ],
    create: function (ctx) {
      var s = ctx.settings;
      var offset = null; // seconds east of UTC, from the Mac (Safari 9 has no Intl)
      var nextFetch = 0;
      var tz = s.useLocation ? null : s.timezone; // null until the location is known
      var root = LD.el('div', 'col center fill');
      var others = []; // up to two more cities, shown small and digital: { zone, time, offset }
      LD.each([s.other1, s.other2], function (zone) { if (zone) { others.push({ zone: zone, offset: null }); } });
      var w = ctx.el.clientWidth - 32;
      var h = ctx.el.clientHeight - 32 - (others.length ? 48 : 0);
      var time = LD.el('div', 'clock-time');
      var date = LD.el('div', 'clock-date');
      var hands = null;
      var showLabel = !!(s.label || s.timezone || s.useLocation);
      var label = showLabel ? LD.el('div', 'clock-label', s.label || (s.useLocation ? '' : LD.t(ZONE_NAMES[s.timezone] || ''))) : null;

      if (s.style === 'analog') {
        var face = analogFace(Math.floor(Math.min(w, h - (label ? 26 : 0))));
        hands = face.getElementsByTagName('line');
        hands = [hands[60], hands[61], hands[62]];
        root.appendChild(face);
        if (label) { root.appendChild(label); }
      } else {
        var chars = (s.seconds ? 8 : 5) + (LD.hour24 ? 0 : 3);
        time.style.fontSize = Math.round(Math.min(h * 0.5, w * 1.75 / chars)) + 'px';
        if (label) { root.appendChild(label); }
        if (s.showDate) { root.appendChild(date); }
        root.appendChild(time);
      }
      if (others.length) {
        var row = LD.el('div', 'row clock-others');
        LD.each(others, function (other) {
          var cell = LD.el('div', 'clock-other');
          other.time = LD.el('div', 'clock-other-time');
          cell.appendChild(LD.el('div', 'clock-other-name ellipsis', LD.t(ZONE_NAMES[other.zone] || other.zone)));
          cell.appendChild(other.time);
          row.appendChild(cell);
        });
        root.appendChild(row);
      }
      ctx.el.appendChild(root);
      LD.onTap(ctx.el, ctx.openSettings);

      function fetchClock() {
        nextFetch = Date.now() + 600000;
        LD.each(others, function (other) {
          LD.zoneOffset(other.zone, function (err, zoneOffset) {
            if (err) { nextFetch = Date.now() + 30000; } else { other.offset = zoneOffset; }
          });
        });
        if (s.useLocation) {
          LD.locate(function (err, place) {
            if (err) {
              nextFetch = Date.now() + 30000;
              date.textContent = err;
              return;
            }
            tz = place.timezone;
            if (label && !s.label) { label.textContent = place.name; }
            fetchTime();
          });
        } else {
          fetchTime();
        }
      }

      function fetchTime() {
        LD.zoneOffset(tz || '', function (err, zoneOffset) {
          if (err) {
            nextFetch = Date.now() + 30000;
            if (tz) { date.textContent = err; }
            return;
          }
          offset = zoneOffset;
        });
      }

      function parts() {
        if (offset === null) {
          var l = new Date();
          return { h: l.getHours(), m: l.getMinutes(), s: l.getSeconds(), day: l.getDay(), month: l.getMonth(), date: l.getDate() };
        }
        var d = LD.macDate(offset);
        return { h: d.getUTCHours(), m: d.getUTCMinutes(), s: d.getUTCSeconds(), day: d.getUTCDay(), month: d.getUTCMonth(), date: d.getUTCDate() };
      }

      function rotate(line, deg) {
        var c = line.getAttribute('x1');
        line.setAttribute('transform', 'rotate(' + deg + ' ' + c + ' ' + c + ')');
      }

      function render() {
        if (Date.now() > nextFetch) { fetchClock(); }
        LD.each(others, function (other) {
          if (other.offset !== null) { setText(other.time, LD.wallTime(LD.macDate(other.offset))); }
        });
        if ((tz || s.useLocation) && offset === null) { return; }
        var p = parts();
        if (hands) {
          rotate(hands[0], (p.h % 12) * 30 + p.m * 0.5);
          rotate(hands[1], p.m * 6 + p.s * 0.1);
          rotate(hands[2], p.s * 6);
          return;
        }
        var hour = p.h;
        var suffix = '';
        if (!LD.hour24) {
          suffix = ' ' + LD.t(hour < 12 ? 'AM' : 'PM');
          hour = hour % 12 || 12;
        }
        setText(time, (LD.hour24 ? LD.pad2(hour) : hour) + ':' + LD.pad2(p.m) + (s.seconds ? ':' + LD.pad2(p.s) : '') + suffix);
        setText(date, LD.longDate(p.day, p.month, p.date));
      }

      render();
      return {
        refresh: function (done) {
          render();
          done();
        }
      };
    }
  });

  // ---- World Clocks: the time in up to four cities, next to the Mac's ----

  var OFFSETS_MS = 1800000; // daylight saving moves an offset at most twice a year

  /** How far a city's clock is from the Mac's, from the difference in minutes: "+3 h", "−4:30 h" or "Same time". */
  LD.timeDifference = function (minutes) {
    if (!minutes) { return LD.t('Same time'); }
    var abs = Math.abs(minutes);
    return (minutes > 0 ? '+' : '−') + Math.floor(abs / 60) + (abs % 60 ? ':' + LD.pad2(abs % 60) : '') + ' h';
  };

  LD.registerWidget({
    type: 'worldclock',
    name: 'World Clocks',
    icon: 'globe',
    color: '#5e5ce6',
    size: { w: 2, h: 2 },
    refresh: 10,
    permissions: [],
    settings: [
      { key: 'city1', label: 'City 1', type: 'select', 'default': 'Europe/London', options: CITY_OPTIONS },
      { key: 'city2', label: 'City 2', type: 'select', 'default': 'America/New_York', options: CITY_OPTIONS },
      { key: 'city3', label: 'City 3', type: 'select', 'default': 'Asia/Tokyo', options: CITY_OPTIONS },
      { key: 'city4', label: 'City 4', type: 'select', 'default': '', options: CITY_OPTIONS }
    ],
    create: function (ctx) {
      var s = ctx.settings;
      var zones = [s.city1, s.city2, s.city3, s.city4].filter(function (z) { return z; });
      var offsets = {}; // zone -> seconds east of UTC, from the Mac (Safari 9 has no Intl)
      var nextFetch = 0;
      var root = LD.el('div', 'col fill');
      var list = LD.el('div', 'list grow');
      root.appendChild(LD.el('div', 'widget-title', LD.t('World Clocks')));
      root.appendChild(list);
      ctx.el.appendChild(root);
      LD.onTap(ctx.el, ctx.openSettings);

      function row(zone, wall, here) {
        var h = wall.getUTCHours();
        var day = h >= 7 && h < 19;
        var item = LD.el('div', 'list-item row world-row');
        var icon = LD.el('div', day ? 'world-day' : 'world-night');
        icon.appendChild(LD.icon(day ? 'sun' : 'moon', 18));
        item.appendChild(icon);
        item.appendChild(LD.itemText(LD.t(ZONE_NAMES[zone] || zone), LD.dayLabel(LD.isoDay(wall), LD.isoDay(here)) + ', ' +
          LD.timeDifference(Math.round((wall - here) / 60000))));
        item.appendChild(LD.el('div', 'world-time', LD.wallTime(wall)));
        return item;
      }

      function render() {
        var here = LD.macWall();
        LD.clear(list);
        LD.each(zones, function (zone) {
          if (offsets[zone] !== undefined) { list.appendChild(row(zone, LD.macDate(offsets[zone]), here)); }
        });
      }

      function fetchOffsets(done) {
        var waiting = zones.length;
        var failed = null;
        nextFetch = Date.now() + OFFSETS_MS;
        LD.each(zones, function (zone) {
          LD.zoneOffset(zone, function (err, offset) {
            if (err) {
              failed = err;
              nextFetch = Date.now() + 30000;
            } else {
              offsets[zone] = offset;
            }
            waiting -= 1;
            if (!waiting) {
              render();
              if (!list.firstChild && failed) { LD.message(list, failed); }
              done();
            }
          });
        });
      }

      return {
        refresh: function (done) {
          if (!zones.length) {
            LD.message(list, LD.t('Tap to choose cities'));
            done();
          } else if (Date.now() > nextFetch) {
            fetchOffsets(done);
          } else {
            render();
            done();
          }
        }
      };
    }
  });
})();
