(function () {
  'use strict';

  LD.registerWidget({
    type: 'notes',
    name: 'Notes',
    size: { w: 2, h: 2 },
    refresh: 30,
    permissions: ['notes'],
    settings: [
      { key: 'title', label: 'Title', type: 'text', 'default': 'Notes' }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var text = LD.el('textarea', 'grow notes-text');
      var dirty = false;
      var timer = null;
      text.placeholder = 'Tap to write\u2026';
      root.appendChild(LD.el('div', 'notes-title ellipsis', ctx.settings.title));
      root.appendChild(text);
      ctx.el.appendChild(root);

      function save() {
        clearTimeout(timer);
        if (!dirty) { return; }
        dirty = false;
        ctx.api('POST', '/api/data?id=' + ctx.id, { value: text.value }, function (err) {
          if (err) {
            dirty = true;
            LD.toast('Note not saved: ' + err);
          }
        });
      }

      text.addEventListener('input', function () {
        dirty = true;
        clearTimeout(timer);
        timer = setTimeout(save, 1000);
      }, false);
      text.addEventListener('blur', save, false);

      function busy() { return dirty || document.activeElement === text; }

      return {
        // Reload from the Mac so edits made elsewhere show up, but never while typing.
        refresh: function (done) {
          if (busy()) {
            done();
            return;
          }
          ctx.api('GET', '/api/data?id=' + ctx.id, null, function (err, data) {
            if (!err && !busy()) { text.value = data.value || ''; }
            done();
          });
        },
        destroy: save
      };
    }
  });
})();
