(function () {
  'use strict';

  var CLOUD = 'M7 19h10.5a4.5 4.5 0 0 0 .7-8.95A6.5 6.5 0 0 0 5.6 9.6 4.75 4.75 0 0 0 7 19z';
  var SUN_RAYS = 'M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4';
  var MOON = 'M19.5 14.6A8.2 8.2 0 0 1 9.4 4.5a8.4 8.4 0 1 0 10.1 10.1z';

  function kind(code) {
    if (code >= 95) { return 'storm'; }
    if ((code >= 71 && code <= 77) || code === 85 || code === 86) { return 'snow'; }
    if (code >= 51) { return 'rain'; }
    if (code === 45 || code === 48) { return 'fog'; }
    if (code === 3) { return 'cloudy'; }
    return code === 0 ? 'clear' : 'partly';
  }

  // Apple Weather-like backdrops: [day top, day bottom, night top, night bottom].
  var SKIES = {
    clear: ['#2f80ed', '#56b4f2', '#0b1530', '#28407a'],
    partly: ['#3f86d6', '#7fb2e0', '#141f3a', '#34466e'],
    cloudy: ['#6f8299', '#9fb0c2', '#222b38', '#3b4656'],
    fog: ['#7d8a96', '#a7b1ba', '#2f3740', '#4a545e'],
    rain: ['#4b6584', '#778ca3', '#1e2a3a', '#3a4a5e'],
    snow: ['#8aa1b8', '#c3d0dc', '#2c3a4c', '#4f6075'],
    storm: ['#2b2d42', '#4a4e69', '#1a1b2b', '#33354d']
  };

  /** Multicolour SF Symbols-style weather glyph. */
  function glyph(code, day, size) {
    var k = kind(code);
    var sun = [['circle', { cx: 12, cy: 12, r: 4.4, fill: '#ffd60a' }],
      ['path', { d: SUN_RAYS, stroke: '#ffd60a', 'stroke-width': 2, 'stroke-linecap': 'round', fill: 'none' }]];
    var moon = [['path', { d: MOON, fill: '#f2f2f7' }]];
    var cloud = ['path', { d: CLOUD, fill: '#fff' }];
    var smallCloud = ['path', { d: CLOUD, fill: '#fff', transform: 'translate(1.5 -2) scale(0.92)' }];
    var parts;
    if (k === 'clear') {
      parts = day ? sun : moon;
    } else if (k === 'partly') {
      parts = day ?
        [['circle', { cx: 8, cy: 8, r: 3.6, fill: '#ffd60a' }]] : [['path', { d: MOON, fill: '#f2f2f7', transform: 'translate(-3 -3) scale(0.75)' }]];
      parts.push(['path', { d: CLOUD, fill: '#fff', transform: 'translate(3 3) scale(0.85)' }]);
    } else if (k === 'cloudy') {
      parts = [cloud];
    } else if (k === 'fog') {
      parts = [['path', { d: 'M4 9h16M6 13h12M4 17h16', stroke: '#fff', 'stroke-width': 2, 'stroke-linecap': 'round', fill: 'none' }]];
    } else if (k === 'rain') {
      parts = [smallCloud, ['path', { d: 'M8 19.5l-1 2.5M12 19.5l-1 2.5M16 19.5l-1 2.5', stroke: '#64d2ff', 'stroke-width': 2, 'stroke-linecap': 'round', fill: 'none' }]];
    } else if (k === 'snow') {
      parts = [smallCloud, ['circle', { cx: 8, cy: 21, r: 1.2, fill: '#fff' }], ['circle', { cx: 12, cy: 22.5, r: 1.2, fill: '#fff' }],
        ['circle', { cx: 16, cy: 21, r: 1.2, fill: '#fff' }]];
    } else {
      parts = [smallCloud, ['path', { d: 'M12.5 16l-2.5 4h3l-1.5 3.5', stroke: '#ffd60a', 'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', fill: 'none' }]];
    }
    return LD.svg(parts, size);
  }

  /** "Air: Good 28 · UV 3", leaving out what the service didn't give, and the UV after dark. */
  function airText(d) {
    var parts = [];
    if (d.air) { parts.push(LD.t('Air: {text}', { text: LD.t(d.air.text) }) + ' ' + d.air.index); }
    if (Math.round(d.current.uv) > 0) { parts.push(LD.t('UV {index}', { index: Math.round(d.current.uv) })); }
    return parts.join(' \u00B7 ');
  }

  function dayName(isoDate) {
    return LD.dayName(LD.parseDay(isoDate).getDay(), true);
  }

  LD.registerWidget({
    type: 'weather',
    name: 'Weather',
    icon: 'cloud',
    color: '#64d2ff',
    size: { w: 2, h: 2 },
    refresh: 600,
    permissions: ['weather'],
    settings: [
      { key: 'useLocation', label: 'Use Current Location', type: 'checkbox', 'default': false },
      { key: 'city', label: 'City', type: 'text', 'default': 'London' },
      { key: 'air', label: 'Show Air Quality and UV', type: 'checkbox', 'default': false }, // on 2 rows or more
      { key: 'units', label: 'Units', type: 'select', 'default': 'c', options: [
        { value: 'c', label: '\u00B0C' }, { value: 'f', label: '\u00B0F' }
      ] }
    ],
    create: function (ctx) {
      var s = ctx.settings;
      var root = LD.el('div', 'wx col');
      var top = LD.el('div', 'row');
      var left = LD.el('div', 'grow');
      var place = LD.el('div', 'wx-place ellipsis');
      var placeName = LD.el('span', null, s.useLocation ? LD.t('My Location') : s.city);
      var temp = LD.el('div', 'wx-temp', '--');
      var icon = LD.el('div');
      var text = LD.el('div', 'wx-text ellipsis');
      var range = LD.el('div', 'wx-range');
      var air = LD.el('div', 'wx-range ellipsis');
      var days = LD.el('div', 'row wx-days');
      if (s.useLocation) { place.appendChild(LD.icon('location', 13)); }
      place.appendChild(placeName);
      left.appendChild(place);
      left.appendChild(temp);
      top.appendChild(left);
      top.appendChild(icon);
      top.style.webkitBoxAlign = 'start';
      top.style.alignItems = 'flex-start';
      root.appendChild(top);
      root.appendChild(LD.el('div', 'grow'));
      root.appendChild(text);
      root.appendChild(range);
      if (s.air && ctx.size.h > 1) { root.appendChild(air); }
      if (ctx.size.h > 1) { root.appendChild(days); }
      ctx.el.appendChild(root);
      LD.onTap(ctx.el, ctx.openSettings);

      function show(d) {
        var c = d.current;
        var sky = SKIES[kind(c.code)];
        root.style.backgroundImage = 'linear-gradient(to bottom, ' + (c.day ? sky[0] : sky[2]) + ', ' + (c.day ? sky[1] : sky[3]) + ')';
        placeName.textContent = d.place;
        temp.textContent = Math.round(c.temp) + '\u00B0';
        LD.clear(icon);
        icon.appendChild(glyph(c.code, c.day, 40));
        text.textContent = LD.t(c.text); // one of the agent's fixed condition names
        range.textContent = LD.t('H:{max}\u00B0  L:{min}\u00B0', { max: Math.round(d.daily[0].max), min: Math.round(d.daily[0].min) });
        air.textContent = airText(d);
        LD.clear(days);
        LD.each(d.daily.slice(1, 4), function (day) {
          var col = LD.el('div', 'grow wx-day');
          col.appendChild(LD.el('div', null, dayName(day.date)));
          col.appendChild(glyph(day.code, true, 26));
          col.appendChild(LD.el('div', null, Math.round(day.max) + '\u00B0 ' + Math.round(day.min) + '\u00B0'));
          days.appendChild(col);
        });
      }

      return {
        refresh: function (done) {
          function load(query) {
            ctx.api('GET', '/api/weather?units=' + s.units + (s.air ? '&air=1' : '') + query, null, function (err, data) {
              if (err) { text.textContent = err; } else { show(data); }
              done();
            });
          }
          if (!s.useLocation) {
            load('&city=' + encodeURIComponent(s.city));
            return;
          }
          LD.locate(function (err, here) {
            if (err) {
              text.textContent = err;
              done();
              return;
            }
            load('&lat=' + here.lat + '&lon=' + here.lon);
          });
        }
      };
    }
  });
})();
