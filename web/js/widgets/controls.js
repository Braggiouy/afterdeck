(function () {
  'use strict';

  LD.registerWidget({
    type: 'controls',
    name: 'Mac Controls',
    icon: 'sliders',
    color: '#8e8e93',
    size: { w: 2, h: 2 },
    refresh: 0, // live
    permissions: ['volume', 'power'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'row fill');
      var left = LD.el('div', 'col fill');
      var grid = LD.el('div', 'cc-grid grow');
      var level = LD.el('div', 'round-label', LD.t('Volume'));
      var muted = false;
      var slider = LD.slider(true, function (v) { setVolume({ level: v }); });
      var speaker = LD.el('div', 'slider-icon');
      var muteButton = null;

      slider.el.className += ' grow';
      slider.el.style.width = '76px';
      speaker.appendChild(LD.icon('speaker', 26));
      slider.el.appendChild(speaker);
      left.appendChild(slider.el);
      left.appendChild(level);

      function round(icon, label, onTap) {
        var cell = LD.el('div', 'cc-cell');
        var b = LD.button(LD.icon(icon, 26), 'round-btn', onTap);
        cell.appendChild(b);
        cell.appendChild(LD.el('div', 'round-label', label));
        grid.appendChild(cell);
        return b;
      }

      muteButton = round('mute', LD.t('Mute'), function () { setVolume({ muted: !muted }); });
      round('lock', LD.t('Lock'), function () { power('lock'); });
      round('display', LD.t('Screen Off'), function () { power('display_sleep'); });
      round('moon', LD.t('Sleep'), function () {
        LD.confirm(LD.t('Put the Mac to sleep?'), LD.t('This dashboard will reconnect when the Mac wakes up.'), LD.t('Sleep'), function () { power('sleep'); });
      });
      root.appendChild(left);
      root.appendChild(grid);
      ctx.el.appendChild(root);

      function show(d) {
        muted = d.muted;
        muteButton.className = 'round-btn' + (muted ? ' on' : '');
        level.textContent = d.level === null ? LD.t('Volume') : (muted ? LD.t('Muted') : d.level + '%');
        if (d.level !== null) { slider.set(muted ? 0 : d.level); }
      }

      function setVolume(body) {
        ctx.api('POST', '/api/volume', body, function (err, d) {
          if (err) { LD.toast(err); } else { show(d); }
        });
      }

      function power(action) {
        ctx.api('POST', '/api/power', { action: action }, function (err) {
          if (err) { LD.toast(err); }
        });
      }

      ctx.subscribe('audio', function (d) { if (!d.error) { show(d); } });
      return {};
    }
  });
})();
