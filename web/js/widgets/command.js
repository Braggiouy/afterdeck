(function () {
  'use strict';

  LD.registerWidget({
    type: 'command',
    name: 'Command',
    icon: 'terminal',
    color: '#636366',
    size: { w: 2, h: 2 },
    refresh: 30,
    permissions: ['commands'],
    settings: [
      { key: 'command', label: 'Command', type: 'text', 'default': '', placeholder: 'First in config.json',
        footer: 'The name of a command listed in the agent\'s config.json on your Mac.' },
      { key: 'every', label: 'Run Every', type: 'select', 'default': 0, options: [
        { value: 0, label: 'Only When Tapped' }, { value: 5, label: '5 Minutes' }, { value: 15, label: '15 Minutes' },
        { value: 60, label: '1 Hour' }
      ] }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'row');
      var title = LD.el('div', 'widget-title ellipsis grow', LD.t('Command'));
      var runButton = LD.button(LD.icon('play', 16), 'btn small cmd-run', function () { run(false); });
      var meta = LD.el('div', 'cmd-meta ellipsis');
      var output = LD.el('pre', 'cmd-output grow');
      var name = null;
      var running = false;
      var shown = null; // the run on screen, so polling keeps the scroll position

      head.appendChild(title);
      head.appendChild(runButton);
      root.appendChild(head);
      root.appendChild(meta);
      root.appendChild(output);
      ctx.el.appendChild(root);

      function pick(commands) {
        var wanted = (ctx.settings.command || '').trim();
        if (!wanted) { return commands[0] || null; }
        return commands.filter(function (c) { return c.name === wanted; })[0] || null;
      }

      function showResult(r) {
        if (!r) {
          meta.textContent = LD.t('Not run yet');
          meta.className = 'cmd-meta ellipsis';
          output.textContent = '';
          return;
        }
        if (shown === r.time) { return; }
        shown = r.time;
        var problem = '';
        if (r.stopped) {
          problem = LD.t('Stopped after {seconds} s', { seconds: Math.round(r.seconds) });
        } else if (r.code === null) {
          problem = LD.t('Couldn\'t run');
        } else if (r.code !== 0) {
          problem = LD.t('Exit code {code}', { code: r.code });
        }
        meta.textContent = LD.t('Ran at {time}', { time: LD.clockTime(r.at) }) + (problem ? ' · ' + problem : '');
        meta.className = 'cmd-meta ellipsis' + (problem ? ' failed' : '');
        output.textContent = r.output || (problem ? '' : LD.t('No output'));
      }

      function show(data) {
        var command = pick(data.commands);
        runButton.style.display = command ? '' : 'none';
        if (!command) {
          name = null;
          shown = null;
          meta.textContent = '';
          LD.clear(output);
          output.appendChild(LD.el('div', 'widget-msg', data.commands.length
            ? LD.t('No command named "{name}" in config.json', { name: ctx.settings.command.trim() })
            : LD.t('List your commands in the agent\'s config.json on your Mac, for example:')));
          if (!data.commands.length) { output.appendChild(LD.el('div', null, '"commands": [{"name": "Disk", "run": "df -h /"}]')); }
          return;
        }
        name = command.name;
        title.textContent = command.name;
        showResult(command.last);
        var every = Number(ctx.settings.every) * 60;
        if (every && !command.running && (!command.last || command.last.ago >= every)) { run(true); }
      }

      // An automatic run says nothing when it fails to start: another widget or iPad may be running it already.
      function run(auto) {
        if (running || !name) { return; }
        running = true;
        runButton.disabled = true;
        meta.textContent = LD.t('Running…');
        meta.className = 'cmd-meta ellipsis';
        ctx.api('POST', '/api/commands/run', { name: name }, function (err, r) {
          running = false;
          runButton.disabled = false;
          if (err) {
            if (!auto) { LD.toast(err); }
            shown = null;
            meta.textContent = err;
          } else {
            showResult(r);
          }
        });
      }

      return {
        refresh: function (done) {
          if (running) {
            done();
            return;
          }
          ctx.api('GET', '/api/commands', null, function (err, data) {
            if (err) { meta.textContent = err; } else { show(data); }
            done();
          });
        }
      };
    }
  });
})();
