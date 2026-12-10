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
      var micCell = LD.el('div', 'meet-cell grow');
      var micButton = LD.button(LD.icon('mic', iconSize), 'meet-btn', function () {
        LD.setMic(!micMuted, show);
      });
      var micLabel = LD.el('div', 'round-label', 'Microphone');
      var camCell = LD.el('div', 'meet-cell grow');
      var camButton = LD.button(LD.icon('video', iconSize), 'meet-btn', function () {
        ctx.api('POST', '/api/camera', {}, function (err, d) {
          LD.toast(err || ('Camera toggled in ' + d.app));
        });
      });

      var leaveCell = LD.el('div', 'meet-cell grow');
      var leaveButton = LD.button(LD.icon('phoneDown', iconSize), 'meet-btn leave', function () {
        LD.confirm('Leave the Meeting?', 'Hangs up the meeting that\u2019s open on your Mac.', 'Leave', function () {
          ctx.api('POST', '/api/meeting/leave', {}, function (err, d) {
            LD.toast(err || ('Left the meeting in ' + d.app));
          });
        });
      });

      micCell.appendChild(micButton);
      micCell.appendChild(micLabel);
      camCell.appendChild(camButton);
      camCell.appendChild(LD.el('div', 'round-label', 'Camera'));
      row.appendChild(micCell);
      row.appendChild(camCell);
      leaveCell.appendChild(leaveButton);
      leaveCell.appendChild(LD.el('div', 'round-label', 'Leave'));
      row.appendChild(leaveCell);
      if (!compact) { root.appendChild(LD.el('div', 'widget-title', 'Meeting')); }
      root.appendChild(row);
      ctx.el.appendChild(root);

      function show(d) {
        if (d.error || d.mic === null) { return; }
        micMuted = d.micMuted;
        micButton.className = 'meet-btn' + (micMuted ? ' muted' : '');
        LD.clear(micButton);
        micButton.appendChild(LD.icon(micMuted ? 'micSlash' : 'mic', iconSize));
        micLabel.textContent = micMuted ? 'Mic Off' : 'Mic On';
      }

      ctx.subscribe('audio', show);
      return {};
    }
  });
})();
