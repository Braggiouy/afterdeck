(function () {
  'use strict';

  LD.registerWidget({
    type: 'checklist',
    name: 'Reminders',
    icon: 'checklist',
    color: '#0a84ff',
    size: { w: 2, h: 3 },
    refresh: 30,
    permissions: ['notes'],
    settings: [
      { key: 'source', label: 'Source', type: 'select', 'default': 'local', options: [
        { value: 'local', label: 'Afterdeck' }, { value: 'reminders', label: 'Apple Reminders' }
      ] },
      { key: 'title', label: 'Afterdeck List Name', type: 'text', 'default': 'To Do' },
      { key: 'list', label: 'Reminders List', type: 'text', 'default': '', placeholder: 'Default list' }
    ],
    create: function (ctx) {
      var root = LD.el('div', 'col fill');
      var head = LD.el('div', 'row between');
      var right = LD.el('div');
      var list = LD.el('div', 'list grow');
      var addRow = LD.el('div', 'row rem-add');
      var input = LD.el('input', 'grow');
      var items = [];
      var saving = false;
      var apple = ctx.settings.source === 'reminders';
      var title = LD.el('div', 'rem-title ellipsis', apple ? LD.t('Reminders') : ctx.settings.title);

      input.type = 'text';
      input.placeholder = LD.t('New Reminder');
      head.appendChild(title);
      head.appendChild(right);
      addRow.appendChild(LD.button(LD.icon('plus', 22), 'row center', add));
      addRow.appendChild(input);
      root.appendChild(head);
      root.appendChild(list);
      root.appendChild(addRow);
      ctx.el.appendChild(root);

      input.addEventListener('keydown', function (e) {
        if (e.keyCode === 13) { add(); }
      }, false);

      function add() {
        var text = input.value.trim();
        if (!text) {
          input.focus();
          return;
        }
        input.value = '';
        if (apple) {
          send({ action: 'add', text: text });
          return;
        }
        items.push({ text: text, done: false });
        changed();
      }

      // Apple Reminders: the Mac applies the change and replies with the updated list.
      function send(body) {
        body.list = ctx.settings.list || '';
        saving = true;
        ctx.api('POST', '/api/reminders', body, function (err, data) {
          saving = false;
          if (err) { LD.toast(err); } else { showReminders(data); }
        });
      }

      function showReminders(data) {
        title.textContent = data.list;
        items = data.items.map(function (r) { return { id: r.id, text: r.text, done: false }; });
        render();
      }

      function changed() {
        render();
        saving = true;
        ctx.api('POST', '/api/data?id=' + ctx.id, { value: items }, function (err) {
          saving = false;
          if (err) { LD.toast(LD.t('Reminders not saved: {error}', { error: err })); }
        });
      }

      function render() {
        var open = items.filter(function (item) { return !item.done; }).length;
        LD.clear(right);
        if (open < items.length) {
          right.appendChild(LD.button(LD.t('Clear'), 'btn plain', function () {
            items = items.filter(function (item) { return !item.done; });
            changed();
          }));
        } else {
          right.appendChild(LD.el('div', 'rem-count', open));
        }
        LD.clear(list);
        LD.each(items, function (item, i) {
          var row = LD.el('div', 'list-item row rem-item' + (item.done ? ' done' : ''));
          var toggle = function () {
            if (apple) {
              if (item.done) { return; } // completed reminders leave the list, as in the Reminders app
              item.done = true;
              render();
              send({ action: 'complete', id: item.id });
              return;
            }
            item.done = !item.done;
            changed();
          };
          row.appendChild(LD.button(LD.icon(item.done ? 'checkCircle' : 'circle', 24), 'rem-check row' + (item.done ? ' done' : ''), toggle));
          var text = LD.el('div', 'rem-text grow', item.text);
          LD.onTap(text, toggle);
          row.appendChild(text);
          row.appendChild(LD.button(LD.icon('xmark', 16), 'rem-del row center', function () {
            if (apple) {
              send({ action: 'delete', id: item.id });
              return;
            }
            items.splice(i, 1);
            changed();
          }));
          list.appendChild(row);
        });
      }

      render();
      return {
        refresh: function (done) {
          if (saving || document.activeElement === input) {
            done();
            return;
          }
          if (apple) {
            ctx.api('GET', '/api/reminders?list=' + encodeURIComponent(ctx.settings.list || ''), null, function (err, data) {
              if (err) {
                LD.message(list, err);
              } else if (!saving) {
                showReminders(data);
              }
              done();
            });
            return;
          }
          ctx.api('GET', '/api/data?id=' + ctx.id, null, function (err, data) {
            var fresh = (data && data.value) || [];
            if (!err && !saving && JSON.stringify(fresh) !== JSON.stringify(items)) {
              items = fresh;
              render();
            }
            done();
          });
        }
      };
    }
  });
})();
