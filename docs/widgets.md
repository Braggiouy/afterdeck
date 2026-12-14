# Writing a widget

A widget is one ES5 file in `web/js/widgets/`, loaded by a `<script>` tag in `web/index.html` before `js/app.js`.
It registers a manifest with `LD.registerWidget`:

```js
(function () {
  'use strict';

  LD.registerWidget({
    type: 'uptime',            // stored in the layout; never rename it
    name: 'Uptime',            // shown in the "Add widget" list
    icon: 'clock',             // an LD.ICONS name, drawn on `color` in that list
    color: '#30d158',
    size: { w: 2, h: 1 },      // default size in grid cells (the grid is 6 x 4)
    refresh: 5,                // seconds between refresh() calls; 0 = call refresh() once only
    refreshChoices: [2, 5, 10],// optional: lets the user pick the interval in settings
    permissions: ['stats'],    // agent permissions needed (config.json); without them the widget shows a notice
    settings: [                // settings form; values arrive in ctx.settings
      { key: 'label', label: 'Label', type: 'text', 'default': 'Uptime' }
      // types: text, number, textarea, checkbox, select (with options: [{ value, label }])
      // paste: true on a text field adds a "Paste from Mac" row that fills it from the Mac's clipboard
      // footer: 'Text' on any field adds a grey note under it, like the notes in iOS Settings
    ],
    create: function (ctx) {
      // ctx.el: the widget's box (already in the page, so it has a size)
      // ctx.id: unique instance id (use it to store data via /api/data?id=...)
      // ctx.settings: defaults merged with the user's values
      // ctx.size: { w, h } in grid cells
      // ctx.api(method, path, body, callback(err, data)): calls the agent
      // ctx.openSettings(): opens this widget's settings sheet (e.g. on tap)
      // ctx.subscribe(topic, fn): live data pushed by the Mac ('music', 'audio', 'stats', 'notifications');
      //   fn gets the current state at once and every change after; set refresh: 0 to skip polling
      var label = LD.el('div', 'widget-title', ctx.settings.label);
      var value = LD.el('div');
      ctx.el.appendChild(label);
      ctx.el.appendChild(value);

      return {
        refresh: function (done) {      // always call done(), even after an error
          ctx.api('GET', '/api/stats', null, function (err, data) {
            value.textContent = err || data.load.join(' / ');
            done();
          });
        },
        destroy: function () {}         // optional: runs when the page changes or the widget is removed
      };
    }
  });
})();
```

Rules:

- **ES5 only.** `npm run lint` enforces it: no `let`/`const`, arrow functions, template literals, classes,
  `fetch`, `Promise` or `Object.assign`, and no `NodeList.forEach` (use `LD.each`).
- Only widgets on the visible page are created and polled. Every page change and every save in edit mode rebuilds them,
  so keep state on the agent, not in the widget.
- Use the UI kit in `core.js`: `LD.icon` (SF Symbols-style glyphs), `LD.ring`, `LD.slider`, `LD.toggle`, `LD.segmented`,
  `LD.sheet`, `LD.alert`/`LD.confirm`, `LD.toast`, `LD.message` (error or empty state), `LD.tint` (app-icon gradients), `LD.realIcon` (real app or site icon), `LD.actionTile` (Shortcuts-style tile that runs something), `LD.locate` (current place), `LD.formatBytes`, `LD.changed` (rebuild a list only when its data changed, so polling keeps the scroll position), `LD.tabs` (tabs in a sheet), `LD.errorText` (an agent error in the iPad's language). The widget box
  is already frosted glass; to give a widget its own background (like Weather), cover it with a child element.
- If a widget needs new data from the Mac, add a route in `agent/server.py`. Guard it with a permission, and add
  that permission's default to `agent/config.py`.
- Use `LD.icon` rather than Unicode symbols: iOS draws many of them as colour emoji.
- Write text in English and wrap what's shown in `LD.t('Text')`, with `{name}` placeholders for values:
  `LD.t('Opening {name}', { name: item.label })`. Never wrap user data (titles, names). The manifest's `name` and
  settings `label`/`placeholder`/`footer`/option labels are translated for you. Text defined in one place and shown in
  another goes in `LD.N('Text')` where it's defined and `LD.t(value)` where it's shown. For dates use `LD.dayName`,
  `LD.monthName`, `LD.longDate`, `LD.dayLabel` (Today, Tomorrow, Yesterday or the weekday) and `LD.clockTime` (the Mac's `HH:MM` in 12- or 24-hour time, as set in Settings › General). Add the Spanish to `web/js/i18n/es.js`; `npm run check` fails on any missing.
