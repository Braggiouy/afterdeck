/* Afterdeck app shell: pages, polling, edit mode, dimming. ES5 only. */
(function () {
  'use strict';

  var COLS = 6;
  var ROWS = 4;
  var WALLPAPERS = ['dusk', 'ocean', 'forest', 'graphite'];
  var DEFAULT_SETTINGS = { nightStart: 22, nightEnd: 7, dimOpacity: 0.7, pixelShift: true, wallpaper: 'dusk', theme: 'dark', banners: true, bannerSound: false, idleDim: 0, idleScreen: 'dim', nightScreen: 'dim', language: 'en' };
  // Small orbit the whole UI moves along, one step every 2 minutes.
  var SHIFTS = [[0, 0], [2, 0], [2, 2], [0, 2], [-2, 2], [-2, 0], [-2, -2], [0, -2], [2, -2]];
  var TAP_SLOP = 10;

  var layout = null;
  var permissions = {};
  var templates = [];
  var about = {};
  var meetingLive = false;
  var micMuted = false;
  var audioOff = null;
  var macIdle = 0; // minutes since the Mac was last used
  var idleOff = null;
  var wakeUntil = 0; // a tap on the dimmed screen lifts the dim until then
  var WAKE_MS = 5 * 60 * 1000;
  var pageIndex = 0;
  var editing = false;
  var instances = [];
  var dimOverride = null; // null follows the night schedule; true/false is forced until the schedule flips
  var lastNight = null;
  var shiftIndex = 0;
  var gridSize = '';
  var saving = false;
  var saveAgain = false;
  var promptOpen = false;
  var bootedAt = Date.now();
  var reloadWanted = false;
  // Old Safari slowly leaks memory on a page that never closes, so an always-on iPad reloads once a night while dimmed.
  var NIGHTLY_RELOAD_HOUR = 4;
  var NIGHTLY_RELOAD_AFTER = 20 * 3600 * 1000;

  // The agent's own alerts, which the iPad translates (see LD.notificationCard). Listed so tests/test_i18n.py checks them.
  LD.N('{device} battery low');
  LD.N('{percent}% remaining');
  LD.N('Starts at {time}');
  LD.N('Starts at {time} \u00B7 {location}');
  // Template names come from the agent's templates.json.
  LD.N('Desk');
  LD.N('Work');
  LD.N('Control');
  LD.N('Dev');
  LD.N('Media');

  var appEl = document.getElementById('app');
  var gridEl = document.getElementById('grid');
  var dockEl = document.getElementById('dock');
  var bannerEl = document.getElementById('banner');
  var dimEl = document.getElementById('dim');
  var notifEl = document.getElementById('notif-banner');
  var notifSeen = null; // highest notification id already known, so reconnecting never replays old ones
  var notifTimer = null;
  var notifOff = null;

  function uid(prefix) {
    return prefix + Date.now().toString(36) + Math.floor(Math.random() * 1679616).toString(36);
  }

  function clamp(n, lo, hi) { return Math.max(lo, Math.min(hi, n)); }

  function merge(defaults, values) {
    var out = {};
    var k;
    for (k in defaults) { if (defaults.hasOwnProperty(k)) { out[k] = defaults[k]; } }
    for (k in values) { if (values.hasOwnProperty(k)) { out[k] = values[k]; } }
    return out;
  }

  function currentPage() { return layout.pages[pageIndex]; }

  // A page made from a template shows the template's name in the iPad's language, until it is renamed.
  function pageName(page) {
    return page.template && page.name === page.template ? LD.t(page.name) : page.name;
  }

  function isAllowed(def) {
    return (def.permissions || []).every(function (p) { return permissions[p]; });
  }

  function hourLabel(h) { return LD.pad2(h) + ':00'; }

  // ---- Loading and saving ----

  function load() {
    LD.api('GET', '/api/bootstrap', null, function (err, data) {
      if (err) {
        if (LD.status === 'unauthorized') { showTokenPrompt(); } else { setTimeout(load, 3000); }
        return;
      }
      layout = data.layout;
      permissions = data.permissions;
      templates = data.templates;
      about = { version: data.version, host: data.host };
      LD.platform = data.platform;
      if (data.platform === 'windows') { document.body.className += ' windows'; }
      LD.setMacTime(data.clock.now, data.clock.offset);
      layout.settings = merge(DEFAULT_SETTINGS, merge({ hour24: hour24From(layout) }, layout.settings));
      LD.hour24 = layout.settings.hour24;
      pageIndex = clamp(pageIndex, 0, layout.pages.length - 1);
      LD.setWallpaper(layout.settings.wallpaper);
      LD.setLanguage(layout.settings.language);
      render();
      applyDim();
      watchNotifications();
      watchMeeting();
      watchIdle();
      // A web page can't hide Safari's bars itself; only a Home Screen web app opens full screen.
      if (window.navigator.standalone === false) {
        LD.alert(LD.t('Open Full Screen'), LD.t('Tap Share, then \u201CAdd to Home Screen\u201D. Open Afterdeck from that icon and Safari\u2019s bars go away.'));
      }
    });
  }

  // 24-hour time was a setting of the Clock and Calendar widgets: a layout from before keeps 12-hour time if one had it.
  function hour24From(old) {
    var twelve = false;
    LD.each(old.pages, function (page) {
      LD.each(page.widgets, function (w) { if (w.settings && w.settings.hour24 === false) { twelve = true; } });
    });
    return !twelve;
  }

  function saveLayout() {
    if (saving) {
      saveAgain = true;
      return;
    }
    saving = true;
    LD.api('POST', '/api/layout', layout, function (err) {
      saving = false;
      if (err) { LD.toast(LD.t('Layout not saved: {error}', { error: err })); }
      if (saveAgain) {
        saveAgain = false;
        saveLayout();
      }
    });
  }

  /** Sheet with one text field. opts: label, value, placeholder, doneLabel, onDone(text), onCancel. Returns the field. */
  function textSheet(title, opts) {
    var input = LD.el('input', 'plain-text grow');
    input.type = 'text';
    input.value = opts.value || '';
    input.placeholder = opts.placeholder || '';
    var body = LD.el('div');
    body.appendChild(LD.el('div', 'group-label', opts.label));
    body.appendChild(group([cell(null, input)]));
    LD.sheet(title, body, { doneLabel: opts.doneLabel, onCancel: opts.onCancel, onDone: function () {
      return opts.onDone(input.value);
    } });
    return input;
  }

  function showTokenPrompt() {
    if (promptOpen) { return; }
    promptOpen = true;
    var input = textSheet(LD.t('Connect to Mac'), {
      label: LD.t('Token from the agent on your Mac (after "?t=")'),
      value: LD.token,
      placeholder: LD.t('Token'),
      doneLabel: LD.t('Connect'),
      onDone: function (text) {
        promptOpen = false;
        LD.setToken(text.replace(/\s/g, ''));
        load();
      },
      onCancel: function () { promptOpen = false; }
    });
    input.setAttribute('autocapitalize', 'off');
    input.setAttribute('autocorrect', 'off');
  }

  // ---- Rendering ----

  function render() {
    renderDock();
    renderPage();
  }

  function cellSize() {
    return { w: gridEl.clientWidth / COLS, h: gridEl.clientHeight / ROWS };
  }

  function position(box, w, cell) {
    box.style.left = Math.round(w.x * cell.w) + 'px';
    box.style.top = Math.round(w.y * cell.h) + 'px';
    box.style.width = Math.round(w.w * cell.w) + 'px';
    box.style.height = Math.round(w.h * cell.h) + 'px';
  }

  function renderPage() {
    stopAll();
    LD.clear(gridEl);
    gridEl.className = editing ? 'editing' : '';
    gridSize = gridEl.clientWidth + 'x' + gridEl.clientHeight;
    var cell = cellSize();
    var page = currentPage();
    LD.each(page.widgets, function (w) {
      var box = LD.el('div', 'widget');
      var body = LD.el('div', 'widget-body glass');
      box.appendChild(body);
      position(box, w, cell);
      gridEl.appendChild(box);
      LD.paintGlass(body);
      mount(w, body);
      if (editing) { addEditOverlay(box, w); }
    });
    if (editing && !page.widgets.length) {
      gridEl.appendChild(LD.el('div', 'empty-hint', LD.t('Tap + to add a widget')));
    }
  }

  function settingsFor(def, w) {
    var s = {};
    LD.each(def.settings || [], function (f) { s[f.key] = f['default']; });
    s = merge(s, w.settings || {});
    if (!s.refresh) { s.refresh = def.refresh; }
    return s;
  }

  function mount(w, body) {
    var def = LD.widgets[w.type];
    if (!def) {
      body.appendChild(LD.el('div', 'widget-msg', LD.t('Unknown widget "{type}"', { type: w.type })));
      return;
    }
    if (!isAllowed(def)) {
      body.appendChild(LD.el('div', 'widget-msg', LD.t('{name} is turned off in the agent\'s config.json.', { name: LD.t(def.name) })));
      return;
    }
    var inst = { def: def, settings: settingsFor(def, w), timer: null, alive: true, view: null, subs: [] };
    try {
      inst.view = def.create({ el: body, id: w.id, settings: inst.settings, api: LD.api, size: { w: w.w, h: w.h },
        openSettings: function () { settingsSheet(w); },
        subscribe: function (topic, fn) { inst.subs.push(LD.subscribe(topic, fn)); } }) || {};
    } catch (e) {
      body.appendChild(LD.el('div', 'widget-msg', LD.t('{name} failed: {error}', { name: LD.t(def.name), error: e.message })));
      return;
    }
    instances.push(inst);
    poll(inst, 0);
  }

  // Each widget polls on its own chain, so a slow Mac never piles requests up.
  function poll(inst, delay) {
    if (!inst.view.refresh) { return; }
    inst.timer = setTimeout(function () {
      inst.view.refresh(function () {
        if (inst.alive && inst.def.refresh) { poll(inst, inst.settings.refresh * 1000); }
      });
    }, delay);
  }

  function stopAll() {
    LD.each(instances, function (inst) {
      inst.alive = false;
      clearTimeout(inst.timer);
      LD.each(inst.subs, function (off) { off(); });
      if (inst.view.destroy) { inst.view.destroy(); }
    });
    instances = [];
  }

  function dockButton(icon, onTap) {
    return LD.button(LD.icon(icon, 22), 'dock-btn', onTap);
  }

  function renderDock() {
    LD.clear(dockEl);
    if (editing) {
      renderEditDock();
    } else {
      var options = layout.pages.map(function (p, i) { return { value: i, label: pageName(p) }; });
      var pages = LD.segmented(options, pageIndex, goTo);
      dockEl.appendChild(pages.el);
      dockEl.appendChild(LD.el('div', 'grow'));
      if (meetingLive) {
        dockEl.appendChild(LD.button(LD.icon(micMuted ? 'micSlash' : 'mic', 22), 'dock-btn' + (micMuted ? ' muted' : ''), function () {
          LD.setMic(!micMuted, function (d) { setMic(d.micMuted); });
        }));
      }
      dockEl.appendChild(dockButton('moon', toggleDim));
      dockEl.appendChild(dockButton('pencil', function () { setEditing(true); }));
      if (LD.platform === 'windows') { dockEl.appendChild(trayClock()); }
    }
    LD.paintGlass(dockEl);
  }

  // On Windows the dock is a taskbar, so it ends with the time and date, by the PC's clock, as Windows' own does.
  var trayEl = null;
  var trayTimer = null;

  function trayClock() {
    trayEl = LD.el('div', 'tray-clock col center');
    updateTray();
    if (!trayTimer) { trayTimer = setInterval(updateTray, 15000); }
    return trayEl;
  }

  function updateTray() {
    if (!trayEl) { return; }
    var d = LD.macWall();
    var h = d.getUTCHours();
    var m = d.getUTCMinutes();
    var day = d.getUTCDate();
    var month = d.getUTCMonth() + 1;
    var year = d.getUTCFullYear();
    var mm = (m < 10 ? '0' : '') + m;
    var time = LD.lang === 'en' ? ((h % 12) || 12) + ':' + mm + ' ' + (h < 12 ? 'AM' : 'PM') : h + ':' + mm;
    // Windows' own formats: 12/5/2026 in English (United States), 05/12/2026 in Spanish (Spain)
    var date = LD.lang === 'en' ? month + '/' + day + '/' + year
      : (day < 10 ? '0' : '') + day + '/' + (month < 10 ? '0' : '') + month + '/' + year;
    LD.clear(trayEl);
    trayEl.appendChild(LD.el('div', 'tray-time', time));
    trayEl.appendChild(LD.el('div', 'tray-date', date));
  }

  function goTo(i) {
    if (i === pageIndex || i < 0 || i >= layout.pages.length) { return; }
    pageIndex = i;
    render();
  }

  // Once in each hour a page is set for, on the Mac's clock: swiping away keeps the page chosen until the next one.
  var scheduledHour = '';
  function showScheduledPage() {
    if (!layout || editing) { return; }
    var wall = LD.macWall();
    var hour = LD.isoDay(wall) + ' ' + wall.getUTCHours();
    var i = LD.scheduledPage(layout.pages, wall);
    if (i < 0 || hour === scheduledHour) { return; }
    scheduledHour = hour;
    goTo(i);
  }

  function attachSwipe() {
    var startX = null;
    var startY = 0;
    gridEl.addEventListener('touchstart', function (e) {
      var tag = e.target.tagName;
      if (!layout || editing || e.touches.length !== 1 || tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') {
        startX = null;
        return;
      }
      startX = e.touches[0].pageX;
      startY = e.touches[0].pageY;
    }, false);
    gridEl.addEventListener('touchend', function (e) {
      if (startX === null) { return; }
      var t = e.changedTouches[0];
      var dx = t.pageX - startX;
      var dy = t.pageY - startY;
      startX = null;
      if (Math.abs(dx) < 80 || Math.abs(dx) < Math.abs(dy) * 2) { return; }
      goTo(pageIndex + (dx < 0 ? 1 : -1));
    }, false);
  }

  function onResize() {
    var size = gridEl.clientWidth + 'x' + gridEl.clientHeight;
    var tag = document.activeElement && document.activeElement.tagName;
    // Don't re-render (and lose typing) while the keyboard is up.
    if (!layout || size === gridSize || tag === 'INPUT' || tag === 'TEXTAREA') { return; }
    LD.repaintGlass();
    renderPage();
  }

  // ---- Edit mode ----

  function setEditing(on) {
    editing = on;
    render();
  }

  function renderEditDock() {
    dockEl.appendChild(dockButton('plus', addWidgetSheet));
    dockEl.appendChild(dockButton('chevronLeft', function () { goTo(pageIndex - 1); }));
    dockEl.appendChild(LD.el('div', 'dock-title ellipsis', pageName(currentPage())));
    dockEl.appendChild(dockButton('chevronRight', function () { goTo(pageIndex + 1); }));
    dockEl.appendChild(LD.el('div', 'grow'));
    var pagesBtn = LD.button(LD.t('Pages'), 'btn', pagesSheet);
    var settingsBtn = LD.button(LD.t('Settings'), 'btn', appSettingsSheet);
    var doneBtn = LD.button(LD.t('Done'), 'btn primary', function () { setEditing(false); });
    LD.each([pagesBtn, settingsBtn, doneBtn], function (b) {
      b.style.marginLeft = '8px';
      dockEl.appendChild(b);
    });
  }

  function widgetSchema(def) {
    var schema = (def.settings || []).slice();
    if (def.refreshChoices) {
      schema.push({ key: 'refresh', label: 'Refresh', type: 'select', options: def.refreshChoices.map(function (s) {
        return { value: s, label: s + ' s' };
      }) });
    }
    return schema;
  }

  function addEditOverlay(box, w) {
    var def = LD.widgets[w.type];
    var overlay = LD.el('div', 'edit-overlay');
    var handle = LD.el('div', 'resize-handle');
    // iOS removes with a minus in the top-left corner; Windows closes with a cross in the top-right one (see app.css).
    overlay.appendChild(LD.button(LD.icon(LD.platform === 'windows' ? 'xmark' : 'minus', 18), 'edit-remove row center', function () {
      LD.confirm(LD.t('Remove "{name}"?', { name: def ? LD.t(def.name) : w.type }), LD.t('Removing this widget won\'t delete anything on your Mac.'),
        LD.t('Remove'), function () { removeWidget(w); });
    }));
    overlay.appendChild(handle);
    box.appendChild(overlay);
    dragToChange(box, w, overlay, 'move', function () {
      if (def && widgetSchema(def).length) { settingsSheet(w); }
    });
    dragToChange(box, w, handle, 'resize', null);
  }

  function collides(rect, ignoreId) {
    return currentPage().widgets.some(function (o) {
      return o.id !== ignoreId && rect.x < o.x + o.w && o.x < rect.x + rect.w &&
        rect.y < o.y + o.h && o.y < rect.y + rect.h;
    });
  }

  function findSpot(w, h) {
    for (var y = 0; y <= ROWS - h; y += 1) {
      for (var x = 0; x <= COLS - w; x += 1) {
        if (!collides({ x: x, y: y, w: w, h: h }, null)) { return { x: x, y: y, w: w, h: h }; }
      }
    }
    return null;
  }

  // Drag to move (or resize from the corner), snapping to grid cells live; a still tap calls onTap.
  function dragToChange(box, w, target, mode, onTap) {
    var start = null;

    target.addEventListener('touchstart', function (e) {
      if (e.touches.length !== 1 || e.target.tagName === 'BUTTON' || e.target.parentNode.tagName === 'BUTTON') { return; }
      e.preventDefault();
      e.stopPropagation();
      start = { px: e.touches[0].pageX, py: e.touches[0].pageY, x: w.x, y: w.y, w: w.w, h: w.h,
        cell: cellSize(), moved: false };
    }, false);

    target.addEventListener('touchmove', function (e) {
      if (!start) { return; }
      e.preventDefault();
      var ddx = e.touches[0].pageX - start.px;
      var ddy = e.touches[0].pageY - start.py;
      if (!start.moved && Math.abs(ddx) < TAP_SLOP && Math.abs(ddy) < TAP_SLOP) { return; }
      start.moved = true;
      box.className = 'widget dragging';
      var dx = Math.round(ddx / start.cell.w);
      var dy = Math.round(ddy / start.cell.h);
      var next = mode === 'move' ?
        { x: clamp(start.x + dx, 0, COLS - start.w), y: clamp(start.y + dy, 0, ROWS - start.h), w: start.w, h: start.h } :
        { x: start.x, y: start.y, w: clamp(start.w + dx, 1, COLS - start.x), h: clamp(start.h + dy, 1, ROWS - start.y) };
      if (!collides(next, w.id) && (next.x !== w.x || next.y !== w.y || next.w !== w.w || next.h !== w.h)) {
        w.x = next.x;
        w.y = next.y;
        w.w = next.w;
        w.h = next.h;
        position(box, w, start.cell);
        LD.paintGlass(box.firstChild);
      }
    }, false);

    function end() {
      if (!start) { return; }
      var s = start;
      start = null;
      box.className = 'widget';
      if (!s.moved) {
        if (onTap) { onTap(); }
        return;
      }
      if (w.x !== s.x || w.y !== s.y || w.w !== s.w || w.h !== s.h) { saveLayout(); }
      if (w.w !== s.w || w.h !== s.h) { renderPage(); } // widgets size their content when created
    }
    target.addEventListener('touchend', end, false);
    target.addEventListener('touchcancel', end, false);
  }

  function removeWidget(w) {
    var widgets = currentPage().widgets;
    widgets.splice(widgets.indexOf(w), 1);
    saveLayout();
    renderPage();
  }

  // ---- Sheets ----

  function group(cells) {
    var g = LD.el('div', 'group');
    LD.each(cells, function (c) { g.appendChild(c); });
    return g;
  }

  function cell(label, control, className) {
    var c = LD.el('div', 'cell row' + (className ? ' ' + className : ''));
    if (label) { c.appendChild(LD.el('div', 'cell-label' + (control ? '' : ' grow'), label)); }
    if (control) { c.appendChild(control); }
    return c;
  }

  function tapCell(label, onTap, className, trailing) {
    var c = cell(label, trailing || null, 'tappable ' + (className || ''));
    LD.onTap(c, onTap);
    return c;
  }

  // Typing a long link on the iPad is slow: copy it on the Mac instead.
  function pasteFromMacCell(input) {
    return tapCell(LD.t('Paste from Mac'), function () {
      LD.api('GET', '/api/clipboard', null, function (err, data) {
        if (err) {
          LD.toast(err);
          return;
        }
        input.value = data.text;
      });
    }, 'accent');
  }

  /** Builds a Settings-style form from a schema; read() returns values with their original types. Its English labels are translated here. */
  function buildForm(schema, values) {
    var el = LD.el('div');
    var readers = {};
    var cells = [];

    function flush() {
      if (cells.length) {
        el.appendChild(LD.el('div', 'group-label', '\u00A0'));
        el.appendChild(group(cells));
        cells = [];
      }
    }

    LD.each(schema, function (f) {
      var value = values[f.key];
      var label = LD.t(f.label);
      var options = (f.options || []).map(function (o) { return { value: o.value, label: LD.t(o.label) }; });
      if (f.type === 'checkbox') {
        var sw = LD.toggle(!!value);
        readers[f.key] = sw.get;
        cells.push(cell(label, sw.el, 'between'));
      } else if (f.type === 'select' && options.length <= 3) {
        var seg = LD.segmented(options, value);
        readers[f.key] = seg.get;
        cells.push(cell(label, seg.el, 'between'));
      } else if (f.type === 'select') {
        var select = LD.el('select', 'grow');
        LD.each(options, function (o) {
          var option = LD.el('option', null, o.label);
          option.value = String(o.value);
          option.selected = String(o.value) === String(value);
          select.appendChild(option);
        });
        readers[f.key] = function () { return options[select.selectedIndex].value; };
        cells.push(cell(label, select, 'between'));
      } else if (f.type === 'textarea') {
        flush();
        var area = LD.el('textarea');
        area.value = value || '';
        readers[f.key] = function () { return area.value; };
        el.appendChild(LD.el('div', 'group-label', label));
        el.appendChild(group([cell(null, area)]));
      } else {
        var input = LD.el('input', 'grow');
        input.type = f.type === 'number' ? 'number' : 'text';
        input.value = value === undefined || value === null ? '' : value;
        input.placeholder = f.placeholder ? LD.t(f.placeholder) : '';
        input.setAttribute('autocapitalize', 'off');
        input.setAttribute('autocorrect', 'off');
        readers[f.key] = f.type === 'number' ? function () {
          var n = parseFloat(input.value);
          return isNaN(n) ? value : n;
        } : function () { return input.value; };
        cells.push(cell(label, input));
        if (f.paste && permissions.clipboard) { cells.push(pasteFromMacCell(input)); }
      }
      if (f.footer) {
        flush();
        el.appendChild(LD.el('div', 'group-footer', LD.t(f.footer)));
      }
    });
    flush();
    return {
      el: el,
      read: function () {
        var out = {};
        for (var k in readers) { if (readers.hasOwnProperty(k)) { out[k] = readers[k](); } }
        return out;
      }
    };
  }

  function settingsSheet(w) {
    var def = LD.widgets[w.type];
    var form = buildForm(widgetSchema(def), settingsFor(def, w));
    LD.sheet(LD.t(def.name), form.el, { onDone: function () {
      w.settings = form.read();
      saveLayout();
      renderPage();
    } });
  }

  function addWidgetSheet() {
    var body = LD.el('div');
    var cells = [];
    var close = null;
    var types = LD.widgetTypes.slice().sort(function (a, b) { return LD.t(LD.widgets[a].name) < LD.t(LD.widgets[b].name) ? -1 : 1; });
    LD.each(types, function (type) {
      var def = LD.widgets[type];
      var allowed = isAllowed(def);
      var glyph = LD.el('div', 'app-glyph row center');
      glyph.appendChild(LD.icon(def.icon, 22));
      glyph.style.backgroundColor = def.color;
      var c = tapCell(LD.t(def.name), function () {
        if (!allowed) { return; }
        close();
        var spot = findSpot(def.size.w, def.size.h) || findSpot(1, 1);
        if (!spot) {
          LD.toast(LD.t('No room left on this page'));
          return;
        }
        currentPage().widgets.push({ id: uid('w'), type: type, x: spot.x, y: spot.y, w: spot.w, h: spot.h, settings: {} });
        saveLayout();
        renderPage();
      }, allowed ? '' : 'tertiary', allowed ? null : LD.el('span', 'tertiary', LD.t('Off on Mac')));
      c.insertBefore(glyph, c.firstChild);
      cells.push(c);
    });
    body.appendChild(LD.el('div', 'group-label', LD.t('Widgets')));
    body.appendChild(group(cells));
    close = LD.sheet(LD.t('Add Widget'), body);
  }

  function fromTemplate(t) {
    return {
      id: uid('p'),
      name: t.name,
      template: t.name,
      widgets: t.widgets.map(function (w) {
        return { id: uid('w'), type: w.type, x: w.x, y: w.y, w: w.w, h: w.h, settings: merge({}, w.settings || {}) };
      })
    };
  }

  var SCHEDULE_DAYS = [{ value: 'daily', label: 'Every Day' }, { value: 'weekdays', label: 'Weekdays' }, { value: 'weekends', label: 'Weekends' }];

  function scheduleLabel(page) {
    if (!(page.showAt >= 0)) { return ''; }
    var days = SCHEDULE_DAYS.filter(function (d) { return d.value === (page.showOn || 'daily'); })[0];
    return hourLabel(page.showAt) + ', ' + LD.t(days.label);
  }

  function scheduleSheet(page) {
    var hours = [{ value: -1, label: 'Never' }];
    for (var h = 0; h < 24; h += 1) { hours.push({ value: h, label: hourLabel(h) }); }
    var form = buildForm([
      { key: 'showAt', label: 'At', type: 'select', options: hours },
      { key: 'showOn', label: 'On', type: 'select', options: SCHEDULE_DAYS,
        footer: 'The dashboard switches to this page at that time on the Mac\'s clock. You can still swipe away.' }
    ], { showAt: page.showAt >= 0 ? page.showAt : -1, showOn: page.showOn || 'daily' });
    LD.sheet(pageName(page), form.el, { onCancel: pagesSheet, onDone: function () {
      var values = form.read();
      if (values.showAt >= 0) {
        page.showAt = values.showAt;
        page.showOn = values.showOn;
      } else {
        delete page.showAt;
        delete page.showOn;
      }
      saveLayout();
      pagesSheet();
    } });
  }

  function pagesSheet() {
    var body = LD.el('div');
    var close = null;

    function reopen() {
      close();
      saveLayout();
      render();
      pagesSheet();
    }

    function move(i, to) {
      if (to < 0 || to >= layout.pages.length) { return; } // disabled buttons still get touches in WebKit
      layout.pages.splice(to, 0, layout.pages.splice(i, 1)[0]);
      pageIndex = to;
      reopen();
    }

    function moveButton(icon, i, to) {
      var b = LD.button(LD.icon(icon, 16), 'btn small', function () { move(i, to); });
      b.disabled = to < 0 || to >= layout.pages.length;
      return b;
    }

    var rows = layout.pages.map(function (page, i) {
      var btns = LD.el('div', 'row page-btns');
      var rename = LD.button(LD.icon('pencil', 16), 'btn small', function () {
        close();
        textSheet(LD.t('Rename Page'), { label: LD.t('Page name'), value: pageName(page), onDone: function (text) {
          var name = text.trim();
          if (name && name !== pageName(page)) { page.name = name; }
          reopen();
        }, onCancel: pagesSheet });
      });
      var del = LD.button(LD.icon('trash', 16), 'btn small danger', function () {
        if (layout.pages.length === 1) {
          LD.toast(LD.t('You need at least one page'));
          return;
        }
        LD.confirm(LD.t('Delete "{name}"?', { name: pageName(page) }), LD.t('Its widgets will be removed.'), LD.t('Delete'), function () {
          layout.pages.splice(i, 1);
          pageIndex = clamp(pageIndex, 0, layout.pages.length - 1);
          reopen();
        });
      });
      var schedule = LD.button(LD.icon('clock', 16), 'btn small' + (page.showAt >= 0 ? ' primary' : ''), function () {
        close();
        scheduleSheet(page);
      });
      LD.each([schedule, rename, moveButton('chevronUp', i, i - 1), moveButton('chevronDown', i, i + 1), del], function (b) {
        btns.appendChild(b);
      });
      var row = cell(null, btns, 'between');
      var label = LD.el('div', 'cell-label item-text', pageName(page));
      if (page.showAt >= 0) { label.appendChild(LD.el('div', 'item-meta', scheduleLabel(page))); }
      row.insertBefore(label, btns);
      return row;
    });
    body.appendChild(LD.el('div', 'group-label', LD.t('Pages')));
    body.appendChild(group(rows));

    var adds = [tapCell(LD.t('Blank Page'), function () {
      layout.pages.push({ id: uid('p'), name: LD.t('Page {n}', { n: layout.pages.length + 1 }), widgets: [] });
      pageIndex = layout.pages.length - 1;
      reopen();
    }, 'accent')];
    LD.each(templates, function (t) {
      adds.push(tapCell(LD.t('{name} Template', { name: LD.t(t.name) }), function () {
        layout.pages.push(fromTemplate(t));
        pageIndex = layout.pages.length - 1;
        reopen();
      }, 'accent'));
    });
    body.appendChild(LD.el('div', 'group-label', LD.t('Add Page')));
    body.appendChild(group(adds));
    close = LD.sheet(LD.t('Pages'), body);
  }

  // Tabs of parts; every tab's form is saved together on Done.
  function appSettingsSheet() {
    var s = layout.settings;
    var body = LD.el('div');
    var forms = [];
    var picks = LD.el('div', 'wallpapers');
    var chosen = s.wallpaper;
    LD.each(WALLPAPERS, function (name) {
      var b = LD.button('', 'wallpaper-pick' + (name === chosen ? ' on' : ''), function () {
        chosen = name;
        LD.each(picks.childNodes, function (n) { n.className = 'wallpaper-pick'; });
        b.className = 'wallpaper-pick on';
        LD.setWallpaper(name);
      });
      b.style.backgroundImage = 'url(wallpapers/' + name + '.jpg)';
      picks.appendChild(b);
    });
    var hours = [];
    for (var h = 0; h < 24; h += 1) { hours.push({ value: h, label: hourLabel(h) }); }

    function form(schema) {
      var f = buildForm(schema, s);
      forms.push(f);
      return f.el;
    }

    var tabs = [
      { label: 'Appearance', parts: [
        LD.el('div', 'group-label', LD.t('Wallpaper')),
        group([picks]),
        form([
          { key: 'theme', label: 'Appearance', type: 'select', options: [
            { value: 'dark', label: 'Dark' }, { value: 'light', label: 'Light' }, { value: 'auto', label: 'Auto' }
          ] },
          { key: 'pixelShift', label: 'Pixel Shift', type: 'checkbox' }
        ]),
        LD.el('div', 'group-footer', LD.t('Auto appearance is light by day and dark during the night hours. Pixel shift nudges the screen 2 px every 2 minutes to prevent burn-in.'))
      ] },
      { label: 'Dimming', parts: [
        form([
          { key: 'nightStart', label: 'Dim from', type: 'select', options: hours },
          { key: 'nightEnd', label: 'Until', type: 'select', options: hours },
          { key: 'nightScreen', label: 'At Night, Show', type: 'select', options: [
            { value: 'dim', label: 'Dimmed Dashboard' }, { value: 'clock', label: 'Night Clock' }
          ] },
          { key: 'dimOpacity', label: 'Strength', type: 'select', options: [
            { value: 0.5, label: 'Low' }, { value: 0.7, label: 'Medium' }, { value: 0.85, label: 'High' }
          ] },
          { key: 'idleDim', label: 'Dim When Mac Is Idle', type: 'select', options: [
            { value: 0, label: 'Off' }, { value: 5, label: 'After 5 min' }, { value: 15, label: 'After 15 min' }, { value: 30, label: 'After 30 min' }
          ] },
          { key: 'idleScreen', label: 'While Idle, Show', type: 'select', options: [
            { value: 'dim', label: 'Dimmed Dashboard' }, { value: 'photos', label: 'Photo Frame' }
          ] }
        ]),
        LD.el('div', 'group-footer', LD.t('Same start and end turns night dimming off. The Night Clock shows the time and your next event in soft amber, as bright as Strength allows. Idle dimming waits while a meeting is on. The Photo Frame shows the photos in Pictures/Afterdeck on the Mac. When dimmed, a tap wakes the screen for 5 minutes.'))
      ] },
      { label: 'General', parts: [
        form([
          { key: 'language', label: 'Language', type: 'select', options: LD.LANGUAGES },
          { key: 'hour24', label: '24-Hour Time', type: 'checkbox' },
          { key: 'banners', label: 'Notification Banners', type: 'checkbox' },
          { key: 'bannerSound', label: 'Banner Sound', type: 'checkbox' }
        ]),
        LD.el('div', 'group-footer', LD.t('Safari plays sounds only after a tap, so Banner Sound starts once you have touched the screen since the dashboard opened.')),
        LD.el('div', 'group-label', LD.t('About')),
        group([
          cell(LD.t('Version'), LD.el('div', 'cell-value', about.version)),
          cell('Mac', LD.el('div', 'cell-value ellipsis', about.host)),
          cell(LD.t('Author'), LD.el('div', 'cell-value', 'Braggiouy')),
          cell(LD.t('License'), LD.el('div', 'cell-value', 'MIT')),
          cell(LD.t('Source Code'), LD.el('div', 'cell-value', 'github.com/Braggiouy/afterdeck')),
          tapCell(LD.t('Reload Afterdeck'), function () { window.location.reload(); }, 'accent')
        ]),
        LD.el('div', 'group-footer', LD.t('Afterdeck reloads by itself when the agent on the Mac is updated and restarted, and once a night while dimmed.'))
      ] }
    ];

    body.appendChild(LD.tabs(tabs.map(function (tab) {
      var pane = LD.el('div');
      LD.each(tab.parts, function (part) { pane.appendChild(part); });
      return { label: LD.t(tab.label), el: pane };
    }), 0));

    LD.sheet(LD.t('Settings'), body, {
      onDone: function () {
        var values = merge(s, { wallpaper: chosen });
        LD.each(forms, function (f) { values = merge(values, f.read()); });
        var relabel = values.language !== s.language || values.hour24 !== s.hour24;
        layout.settings = values;
        saveLayout();
        if (relabel) {
          LD.setLanguage(values.language);
          LD.hour24 = values.hour24;
          render();
        }
        applyDim();
        watchNotifications();
        watchIdle();
      },
      onCancel: function () { LD.setWallpaper(s.wallpaper); }
    });
  }

  // ---- Notification banners ----

  function watchNotifications() {
    if (notifOff) { notifOff(); }
    notifOff = null;
    // Subscribed even with banners off: the agent raises meeting, battery and goal alerts only while someone listens.
    if (!permissions.notifications) { return; }
    notifOff = LD.subscribe('notifications', function (d) {
      if (d.error) { return; }
      var newest = d.items[0];
      var seen = notifSeen;
      notifSeen = newest ? Math.max(newest.id, seen || 0) : (seen || 0);
      if (layout.settings.banners === false || seen === null || !newest || newest.id <= seen) { return; }
      LD.clear(notifEl);
      var card = LD.notificationCard(newest);
      LD.onTap(card, hideBanner); // the card's own tap (Join) stops the banner's
      notifEl.appendChild(card);
      notifEl.className = '';
      clearTimeout(notifTimer);
      notifTimer = setTimeout(hideBanner, 6000);
      if (layout.settings.bannerSound) { LD.chime(); }
    });
  }

  function hideBanner() { notifEl.className = 'hidden'; }

  // ---- Meeting mic in the dock ----

  // While a meeting is on, the dock gets a mic button, so muting works from any page.
  function watchMeeting() {
    if (!permissions.calendar || !permissions.meeting || !permissions.volume) { return; }
    LD.api('GET', '/api/calendar?days=2', null, function (err, data) {
      if (err) { return; }
      var live = false;
      LD.each(data.events, function (e) {
        if (!e.allDay && e.start <= data.now && e.end > data.now) { live = true; }
      });
      if (live === meetingLive) { return; }
      meetingLive = live;
      // The audio topic polls the Mac every 2 s, so only follow it during a meeting.
      if (live) {
        audioOff = LD.subscribe('audio', function (d) {
          if (!d.error && d.mic !== null) { setMic(d.micMuted); }
        });
      } else if (audioOff) {
        audioOff();
        audioOff = null;
      }
      renderDock();
      applyDim(); // idle dimming waits while a meeting is on
    });
  }

  function setMic(muted) {
    if (muted === micMuted) { return; }
    micMuted = muted;
    renderDock();
  }

  // ---- Dimming and burn-in protection ----

  // The hour on the Mac's clock: the iPad's own clock and time zone may be off.
  function macHour() { return LD.macWall().getUTCHours(); }

  function isNight() {
    var s = layout.settings;
    var h = macHour();
    if (s.nightStart === s.nightEnd) { return false; }
    return s.nightStart < s.nightEnd ? (h >= s.nightStart && h < s.nightEnd) : (h >= s.nightStart || h < s.nightEnd);
  }

  function applyDim() {
    if (!layout) { return; }
    var night = isNight();
    if (night !== lastNight) {
      dimOverride = null;
      lastNight = night;
    }
    var theme = layout.settings.theme;
    LD.setTheme(theme === 'light' || (theme === 'auto' && !night));
    var idle = layout.settings.idleDim > 0 && macIdle >= layout.settings.idleDim && !meetingLive;
    var screen = ''; // '' shows the dashboard; 'dim' darkens it; 'photos' and 'clock' cover it
    if (Date.now() >= wakeUntil && (dimOverride === null ? night : dimOverride)) {
      screen = layout.settings.nightScreen === 'clock' ? 'clock' : 'dim';
    } else if (Date.now() >= wakeUntil && idle) {
      screen = layout.settings.idleScreen === 'photos' && permissions.photos ? 'photos' : 'dim';
    }
    var darken = screen === 'dim' || screen === 'clock'; // the dim layer also softens the night clock
    dimEl.style.opacity = darken ? layout.settings.dimOpacity : 0;
    LD.showAmbient(screen);
    LD.setDimmed(screen !== '');
    dimEl.style.pointerEvents = darken ? 'auto' : 'none'; // the first tap only wakes, it never presses what's underneath
  }

  function wake() {
    if (dimOverride === true) { dimOverride = null; }
    wakeUntil = Date.now() + WAKE_MS;
    applyDim();
    setTimeout(applyDim, WAKE_MS + 100);
  }

  function watchIdle() {
    if (idleOff) { idleOff(); }
    idleOff = null;
    macIdle = 0;
    if (!permissions.stats || !(layout.settings.idleDim > 0)) { return; }
    idleOff = LD.subscribe('idle', function (d) {
      if (d.error || d.minutes === macIdle) { return; }
      macIdle = d.minutes;
      applyDim();
    });
  }

  function toggleDim() {
    dimOverride = !(dimOverride === null ? isNight() : dimOverride);
    applyDim();
  }

  function pixelShift() {
    if (!layout) { return; }
    var next = layout.settings.pixelShift ? (shiftIndex + 1) % SHIFTS.length : 0;
    if (next === shiftIndex) { return; }
    shiftIndex = next;
    var s = SHIFTS[shiftIndex];
    appEl.style.webkitTransform = 'translate(' + s[0] + 'px,' + s[1] + 'px)';
    LD.repaintGlass();
  }

  // ---- Reloading ----

  // Reload when nothing would be lost: not while editing, a sheet is open, or someone is typing.
  function busy() {
    var tag = document.activeElement && document.activeElement.tagName;
    return editing || promptOpen || /\bmodal-open\b/.test(document.body.className) || tag === 'INPUT' || tag === 'TEXTAREA';
  }

  function reloadWhenIdle() {
    reloadWanted = true;
    if (busy()) {
      setTimeout(reloadWhenIdle, 15000);
      return;
    }
    window.location.reload();
  }

  // After the agent is updated and restarted, the stream reconnects with a new version: load the new dashboard too.
  LD.onAgentVersion(function (version) {
    if (about.version && version !== about.version && !reloadWanted) { reloadWhenIdle(); }
  });

  function nightlyReload() {
    if (!layout || reloadWanted || Date.now() - bootedAt < NIGHTLY_RELOAD_AFTER) { return; }
    if (macHour() === NIGHTLY_RELOAD_HOUR && LD.dimmed && Date.now() >= wakeUntil) { reloadWhenIdle(); }
  }

  // ---- Boot ----

  LD.onTap(notifEl, hideBanner);
  LD.onTap(dimEl, wake);
  LD.onTap(document.getElementById('ambient'), wake);
  LD.onStatus(function (status) {
    document.getElementById('banner-text').textContent = LD.t('Mac unreachable') + ' \u00B7 ' + LD.t('Reconnecting\u2026');
    bannerEl.className = status === 'offline' ? '' : 'hidden';
    if (status === 'unauthorized') { showTokenPrompt(); }
  });
  attachSwipe();
  window.addEventListener('resize', onResize, false);
  setInterval(function () {
    applyDim();
    nightlyReload();
  }, 30000);
  setInterval(function () { if (layout) { watchMeeting(); } }, 60000);
  // Hourly, so a change of time zone or daylight saving on the Mac reaches the night schedule.
  setInterval(function () {
    LD.api('GET', '/api/time', null, function (err, data) { if (!err) { LD.setMacTime(data.now, data.offset); } });
  }, 3600000);
  setInterval(pixelShift, 120000);
  setInterval(showScheduledPage, 30000);
  load();
})();
