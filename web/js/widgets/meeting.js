(function () {
  'use strict';

  LD.registerWidget({
    type: 'meeting',
    name: 'Meeting',
    icon: 'mic',
    color: '#ac8e68',
    size: { w: 2, h: 2 },
    refresh: 0, // live
    permissions: ['meeting', 'volume'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var compact = ctx.size.h < 2; // one row high: no title, smaller buttons
      var iconSize = compact ? 30 : 40;
      var row = LD.el('div', 'row grow meet-row' + (compact ? ' compact' : ''));
      var micMuted = false;

      function cell(icon, label, className, onTap) {
        var c = LD.el('div', 'meet-cell grow');
        var b = LD.button(LD.icon(icon, iconSize), className, onTap);
        var l = LD.el('div', 'round-label', label);
        c.appendChild(b);
        c.appendChild(l);
        row.appendChild(c);
        return { button: b, label: l };
      }

      var mic = cell('mic', LD.t('Microphone'), 'meet-btn', function () {
        LD.setMic(!micMuted, show);
      });
      cell('video', LD.t('Camera'), 'meet-btn', function () {
        ctx.api('POST', '/api/camera', {}, function (err, d) {
          LD.toast(err || LD.t('Camera toggled in {app}', { app: d.app }));
        });
      });
      cell('phoneDown', LD.t('Leave'), 'meet-btn leave', function () {
        LD.confirm(LD.t('Leave the Meeting?'), LD.t('Hangs up the meeting that\u2019s open on your Mac.'), LD.t('Leave'), function () {
          ctx.api('POST', '/api/meeting/leave', {}, function (err, d) {
            LD.toast(err || LD.t('Left the meeting in {app}', { app: d.app }));
          });
        });
      });
      if (!compact) { root.appendChild(LD.el('div', 'widget-title', LD.t('Meeting'))); }
      root.appendChild(row);
      ctx.el.appendChild(root);

      function show(d) {
        if (d.error || d.mic === null) { return; }
        micMuted = d.micMuted;
        mic.button.className = 'meet-btn' + (micMuted ? ' muted' : '');
        LD.clear(mic.button);
        mic.button.appendChild(LD.icon(micMuted ? 'micSlash' : 'mic', iconSize));
        mic.label.textContent = LD.t(micMuted ? 'Mic Off' : 'Mic On');
      }

      ctx.subscribe('audio', show);
      return {};
    }
  });
})();
