(function () {
  'use strict';

  var DAY_MS = 86400000;
  var RAD = Math.PI / 180;
  var J1970 = 2440587.5; // Julian day of 1970-01-01
  var J2000 = 2451545;
  var SYNODIC = 29.530588853; // days from one new moon to the next
  var NEW_MOON = Date.UTC(2000, 0, 6, 18, 14);
  var PHASES = [LD.N('New Moon'), LD.N('Waxing Crescent'), LD.N('First Quarter'), LD.N('Waxing Gibbous'),
    LD.N('Full Moon'), LD.N('Waning Gibbous'), LD.N('Last Quarter'), LD.N('Waning Crescent')];

  /** Sunrise and sunset (ms since 1970) on a 'YYYY-MM-DD' day at a place, by the sunrise equation (within a minute or
   *  two); { always: 'up' } or { always: 'down' } on days the sun never sets or never rises. */
  LD.sunTimes = function (day, lat, lon) {
    var p = day.split('-');
    var n = Math.round(Date.UTC(+p[0], +p[1] - 1, +p[2], 12) / DAY_MS + J1970 - J2000 + 0.0008);
    var j = n - lon / 360;
    var m = (357.5291 + 0.98560028 * j) % 360;
    var c = 1.9148 * Math.sin(m * RAD) + 0.02 * Math.sin(2 * m * RAD) + 0.0003 * Math.sin(3 * m * RAD);
    var l = (m + c + 180 + 102.9372) % 360;
    var noon = J2000 + j + 0.0053 * Math.sin(m * RAD) - 0.0069 * Math.sin(2 * l * RAD);
    var dec = Math.asin(Math.sin(l * RAD) * Math.sin(23.4397 * RAD));
    var cosH = (Math.sin(-0.833 * RAD) - Math.sin(lat * RAD) * Math.sin(dec)) / (Math.cos(lat * RAD) * Math.cos(dec));
    if (cosH > 1) { return { always: 'down' }; }
    if (cosH < -1) { return { always: 'up' }; }
    var half = Math.acos(cosH) / RAD / 360;
    return { rise: Math.round((noon - half - J1970) * DAY_MS), set: Math.round((noon + half - J1970) * DAY_MS) };
  };

  /** The moon at a time (ms since 1970): phase from 0 (new) through 0.5 (full), the part lit, and its name. */
  LD.moonPhase = function (now) {
    var age = ((now - NEW_MOON) / DAY_MS) % SYNODIC;
    var phase = (age < 0 ? age + SYNODIC : age) / SYNODIC;
    return { phase: phase, lit: (1 - Math.cos(2 * Math.PI * phase)) / 2, name: PHASES[Math.floor(phase * 8 + 0.5) % 8] };
  };

  // The lit part as a half disc and an elliptical terminator. Seen from the south the moon is mirrored.
  function moonGlyph(phase, south, size) {
    var k = Math.cos(2 * Math.PI * phase); // 1 at new moon, -1 at full
    var waxing = phase < 0.5;
    var lit = 'M12 2A10 10 0 0 ' + (waxing ? 1 : 0) + ' 12 22A' + (Math.abs(k) * 10).toFixed(2) + ' 10 0 0 ' +
      ((k > 0) === waxing ? 0 : 1) + ' 12 2z';
    return LD.svg([
      ['circle', { cx: 12, cy: 12, r: 10, fill: 'rgba(120, 120, 128, 0.36)' }],
      ['path', { d: lit, fill: '#f2f2f7', transform: south ? 'matrix(-1 0 0 1 24 0)' : '' }]
    ], size);
  }

  // The sun's path from sunrise to sunset, with the sun on it while it's up.
  function sunArc(width, height, t) {
    var x0 = 8;
    var rx = width / 2 - x0;
    var ry = height - 14;
    var base = height - 4;
    var parts = [
      ['path', { d: 'M0 ' + base + 'H' + width, stroke: 'rgba(235, 235, 245, 0.3)', 'stroke-width': 1 }],
      ['path', { d: 'M' + x0 + ' ' + base + 'A' + rx + ' ' + ry + ' 0 0 1 ' + (width - x0) + ' ' + base,
        fill: 'none', stroke: 'rgba(255, 214, 10, 0.5)', 'stroke-width': 2, 'stroke-dasharray': '4 5' }]
    ];
    if (t !== null) {
      var a = Math.PI * (1 - t);
      parts.push(['circle', { cx: width / 2 + rx * Math.cos(a), cy: base - ry * Math.sin(a), r: 8, fill: '#ffd60a' }]);
    }
    var svg = LD.svg(parts, width, '0 0 ' + width + ' ' + height);
    svg.setAttribute('height', height);
    return svg;
  }

  function wallTime(ms, offset) {
    var d = new Date(ms + offset * 1000);
    return LD.clockTime(LD.pad2(d.getUTCHours()) + ':' + LD.pad2(d.getUTCMinutes()));
  }

  LD.registerWidget({
    type: 'sky',
    name: 'Sky',
    icon: 'sun',
    color: '#ffd60a',
    size: { w: 2, h: 2 },
    refresh: 60,
    permissions: [],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'row');
      var place = LD.el('div', 'item-meta ellipsis');
      var arc = LD.el('div', 'sky-arc');
      var times = LD.el('div', 'row sky-times');
      var daylight = LD.el('div', 'item-meta');
      var moon = LD.el('div', 'row sky-moon');
      var here = null; // { lat, lon, offset }
      var nextFetch = 0;
      head.appendChild(LD.el('div', 'widget-title grow', LD.t('Sky')));
      head.appendChild(place);
      root.appendChild(head);
      root.appendChild(arc);
      root.appendChild(times);
      root.appendChild(daylight);
      root.appendChild(LD.el('div', 'grow'));
      root.appendChild(moon);
      ctx.el.appendChild(root);

      function timeCell(icon, label, value) {
        var cell = LD.el('div', 'grow');
        var top = LD.el('div', 'item-meta');
        top.appendChild(LD.icon(icon, 12));
        top.appendChild(document.createTextNode(' ' + label));
        cell.appendChild(top);
        cell.appendChild(LD.el('div', 'sky-time', value));
        return cell;
      }

      function render() {
        var now = LD.macNow();
        var sun = LD.sunTimes(LD.isoDay(LD.macDate(here.offset)), here.lat, here.lon);
        var t = null;
        LD.clear(times);
        if (sun.always) {
          if (sun.always === 'up') { t = 0.5; }
          daylight.textContent = sun.always === 'up' ? LD.t('The sun stays up all day') : LD.t('The sun stays down all day');
        } else {
          if (now > sun.rise && now < sun.set) { t = (now - sun.rise) / (sun.set - sun.rise); }
          times.appendChild(timeCell('arrowUp', LD.t('Sunrise'), wallTime(sun.rise, here.offset)));
          times.appendChild(timeCell('arrowDown', LD.t('Sunset'), wallTime(sun.set, here.offset)));
          var minutes = Math.round((sun.set - sun.rise) / 60000);
          daylight.textContent = LD.t('{hours} h {minutes} min of daylight', { hours: Math.floor(minutes / 60), minutes: minutes % 60 });
        }
        LD.clear(arc);
        arc.appendChild(sunArc(ctx.el.clientWidth - 32, 70, t));
        var m = LD.moonPhase(now);
        LD.clear(moon);
        moon.appendChild(moonGlyph(m.phase, here.lat < 0, 30));
        var text = LD.el('div', 'item-text');
        text.appendChild(LD.el('div', null, LD.t(m.name)));
        text.appendChild(LD.el('div', 'item-meta', LD.t('{percent}% lit', { percent: Math.round(m.lit * 100) })));
        moon.appendChild(text);
      }

      // Until a place is known the error shows; after that the last place stays.
      function failed(err, done) {
        nextFetch = Date.now() + 300000;
        if (here) { render(); } else { LD.message(arc, err); }
        done();
      }

      // Where the iPad is, and that place's UTC offset from the Mac (Safari 9 has no Intl).
      function locate(done) {
        LD.locate(function (err, p) {
          if (err) {
            failed(err, done);
            return;
          }
          ctx.api('GET', '/api/time?tz=' + encodeURIComponent(p.timezone), null, function (err2, data) {
            if (err2) {
              failed(err2, done);
              return;
            }
            LD.setMacTime(data.now);
            here = { lat: p.lat, lon: p.lon, offset: data.offset };
            place.textContent = p.name;
            nextFetch = Date.now() + 1800000;
            render();
            done();
          });
        });
      }

      return {
        refresh: function (done) {
          if (!here || Date.now() > nextFetch) {
            locate(done);
            return;
          }
          render();
          done();
        }
      };
    }
  });
})();
