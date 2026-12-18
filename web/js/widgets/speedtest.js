(function () {
  'use strict';

  /** Bits per second as Mbps: one decimal under 10. */
  function mbps(bits) {
    var m = bits / 1e6;
    return m < 10 ? m.toFixed(1) : String(Math.round(m));
  }

  LD.registerWidget({
    type: 'speedtest',
    name: 'Internet Speed',
    icon: 'arrowsUpDown',
    color: '#34c759',
    size: { w: 2, h: 2 },
    refresh: 60,
    permissions: ['speedtest'],
    settings: [],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'row');
      var testButton = LD.button(LD.t('Test'), 'btn small', test);
      var figures = LD.el('div', 'row grow speed-figures');
      var down = figure('arrowDown', LD.t('Download'));
      var up = figure('arrowUp', LD.t('Upload'));
      var quality = LD.el('div', 'speed-meta ellipsis');
      var meta = LD.el('div', 'speed-meta ellipsis');
      var testing = false;

      function figure(icon, label) {
        var box = LD.el('div', 'grow');
        var top = LD.el('div', 'row speed-label');
        var value = LD.el('div', 'speed-value', '–');
        top.appendChild(LD.icon(icon, 14));
        top.appendChild(LD.el('span', null, label));
        box.appendChild(top);
        box.appendChild(value);
        box.appendChild(LD.el('div', 'speed-label', 'Mbps'));
        figures.appendChild(box);
        return value;
      }

      head.appendChild(LD.el('div', 'widget-title grow', LD.t('Internet Speed')));
      head.appendChild(testButton);
      root.appendChild(head);
      root.appendChild(figures);
      root.appendChild(quality);
      root.appendChild(meta);
      ctx.el.appendChild(root);

      function showTesting(on) {
        testing = on;
        testButton.disabled = on;
        if (on) { meta.textContent = LD.t('Testing… about 20 seconds'); }
      }

      function showResult(r) {
        if (!r) {
          meta.textContent = LD.t('Not tested yet');
          return;
        }
        down.textContent = r.download === null ? '–' : mbps(r.download);
        up.textContent = r.upload === null ? '–' : mbps(r.upload);
        var parts = [];
        if (r.responsiveness !== null) { parts.push(LD.t('Responsiveness {rpm} RPM', { rpm: r.responsiveness })); }
        if (r.latency !== null) { parts.push(LD.t('Latency {ms} ms', { ms: r.latency })); }
        quality.textContent = parts.join(' · ');
        meta.textContent = LD.t('Tested at {time}', { time: LD.clockTime(r.at) });
        testButton.textContent = LD.t('Test Again');
      }

      function test() {
        if (testing) { return; }
        showTesting(true);
        ctx.api('POST', '/api/speedtest/run', {}, function (err, r) {
          showTesting(false);
          if (err) {
            meta.textContent = err;
          } else {
            showResult(r);
          }
        });
      }

      return {
        refresh: function (done) {
          if (testing) {
            done();
            return;
          }
          ctx.api('GET', '/api/speedtest', null, function (err, d) {
            if (err) {
              meta.textContent = err;
            } else {
              showResult(d.last);
              if (d.running) { meta.textContent = LD.t('Testing… about 20 seconds'); }
            }
            done();
          });
        }
      };
    }
  });
})();
