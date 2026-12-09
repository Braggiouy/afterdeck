(function () {
  'use strict';

  LD.registerWidget({
    type: 'checklist',
    name: 'Reminders',
    size: { w: 2, h: 3 },
    refresh: 30,
    permissions: ['notes'],
    settings: [
      { key: 'title', label: 'List Name', type: 'text', 'default': 'To Do' }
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

      input.type = 'text';
      input.placeholder = 'New Reminder';
      head.appendChild(LD.el('div', 'rem-title ellipsis', ctx.settings.title));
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
        var text = input.value.replace(/^\s+|\s+$/g, '');
        if (!text) {
          input.focus();
          return;
        }
        items.push({ text: text, done: false });
        input.value = '';
        changed();
      }

      function changed() {
        render();
        saving = true;
        ctx.api('POST', '/api/data?id=' + ctx.id, { value: items }, function (err) {
          saving = false;
          if (err) { LD.toast('Reminders not saved: ' + err); }
        });
      }

      function render() {
        var open = items.filter(function (item) { return !item.done; }).length;
        LD.clear(right);
        if (open < items.length) {
          right.appendChild(LD.button('Clear', 'btn plain', function () {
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
            item.done = !item.done;
            changed();
          };
          row.appendChild(LD.button(LD.icon(item.done ? 'checkCircle' : 'circle', 24), 'rem-check row' + (item.done ? ' done' : ''), toggle));
          var text = LD.el('div', 'rem-text grow', item.text);
          text.addEventListener('click', toggle, false);
          row.appendChild(text);
          row.appendChild(LD.button(LD.icon('xmark', 16), 'rem-del row center', function () {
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
