// The iPad's shared helpers, run in Node against the real core.js, i18n.js and es.js with a minimal stand-in DOM.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const WEB = path.join(__dirname, '..', '..', 'web', 'js');

function load(extra = []) {
  const timers = [];
  const streams = [];
  const requests = [];
  const images = [];
  let now = 0;
  const add = (t) => { timers.push(t); return t; };
  const el = () => ({
    style: {}, className: '', textContent: '', children: [], setAttribute() {}, addEventListener() {},
    appendChild(child) { this.children.push(child); },
    removeChild(child) { this.children.splice(this.children.indexOf(child), 1); },
    querySelector(selector) { return this.children.find((c) => '.' + c.className === selector) || null; },
  });
  class FakeEventSource {
    constructor(url) { this.url = url; this.readyState = 1; this.listeners = {}; streams.push(this); }
    addEventListener(type, fn) { this.listeners[type] = fn; }
    close() { this.readyState = 2; this.closed = true; }
    emit(type, data) { this.listeners[type]({ data: JSON.stringify(data) }); }
  }
  const sandbox = {
    document: { createElement: el, createElementNS: el, addEventListener() {}, getElementById: el, documentElement: {}, body: { className: '' } },
    location: { search: '' },
    localStorage: { getItem: () => 'token', setItem() {} },
    EventSource: FakeEventSource,
    XMLHttpRequest: class {
      constructor() { requests.push(this); }
      open(method, url) { this.url = url; }
      setRequestHeader() {}
      send() {}
      respond(data) {
        Object.assign(this, { readyState: 4, status: 200, responseText: JSON.stringify(data) });
        this.onreadystatechange();
      }
    },
    Image: class { constructor() { images.push(this); } },
    navigator: {},
    Date: Object.assign(function (...a) { return new Date(...a); }, { now: () => now, UTC: Date.UTC }),
    setTimeout: (fn, ms) => add({ at: now + ms, fn }),
    clearTimeout: (t) => { if (timers.includes(t)) { timers.splice(timers.indexOf(t), 1); } },
    setInterval: (fn, ms) => add({ at: now + ms, fn, every: ms }),
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  for (const file of ['core.js', 'i18n.js', 'i18n/es.js'].concat(extra)) {
    vm.runInContext(fs.readFileSync(path.join(WEB, file), 'utf8'), sandbox, { filename: file });
  }
  function advance(ms) {
    const end = now + ms;
    for (;;) {
      timers.sort((a, b) => a.at - b.at);
      const t = timers[0];
      if (!t || t.at > end) { break; }
      now = t.at;
      if (t.every) { t.at += t.every; } else { timers.shift(); }
      t.fn();
    }
    now = end;
  }
  return { LD: sandbox.LD, streams, requests, images, advance, el };
}

test('day labels name today, tomorrow, yesterday, then the weekday', () => {
  const { LD } = load();
  assert.strictEqual(LD.dayLabel('2026-12-13', '2026-12-13'), 'Today');
  assert.strictEqual(LD.dayLabel('2026-12-14', '2026-12-13'), 'Tomorrow');
  assert.strictEqual(LD.dayLabel('2026-12-12', '2026-12-13'), 'Yesterday');
  assert.strictEqual(LD.dayLabel('2026-12-17', '2026-12-13'), 'Thursday');
  LD.setLanguage('es');
  assert.strictEqual(LD.dayLabel('2026-12-14', '2026-12-13'), 'Mañana');
});

test('when something happened: day and time this week, the date before', () => {
  const { LD } = load();
  assert.strictEqual(LD.dayTime('2026-12-13', '09:05', '2026-12-13'), 'Today 09:05');
  assert.strictEqual(LD.dayTime('2026-12-07', '21:30', '2026-12-13'), 'Monday 21:30');
  assert.strictEqual(LD.dayTime('2026-12-06', '21:30', '2026-12-13'), 'December 6');
  LD.setLanguage('es');
  assert.strictEqual(LD.dayTime('2026-12-06', '21:30', '2026-12-13'), '6 de diciembre');
});

test('times follow the 24-hour setting', () => {
  const { LD } = load();
  assert.strictEqual(LD.clockTime('21:05'), '21:05');
  LD.hour24 = false;
  assert.strictEqual(LD.clockTime('21:05'), '9:05 PM');
  assert.strictEqual(LD.clockTime('00:30'), '12:30 AM');
});

test('changed() is true only for new data, and again after reset()', () => {
  const { LD } = load();
  const isNew = LD.changed();
  assert.strictEqual(isNew({ a: 1 }), true);
  assert.strictEqual(isNew({ a: 1 }), false);
  assert.strictEqual(isNew({ a: 2 }), true);
  isNew.reset();
  assert.strictEqual(isNew({ a: 2 }), true);
});

test("the agent's errors are worded in the iPad's language, values included", () => {
  const { LD } = load();
  LD.setLanguage('es');
  assert.strictEqual(LD.errorText({ error: 'x', i18n: ['No team called "{team}" in this league', { team: 'Getafe' }] }),
    'No hay ningún equipo llamado "Getafe" en esta competición');
  assert.strictEqual(LD.errorText({ error: 'x', i18n: ['Allow calendar access on the Mac: {pane}',
    { pane: 'System Settings > Privacy & Security > Calendars' }] }),
  'Permite el acceso a los calendarios en el Mac: Ajustes del Sistema > Privacidad y seguridad > Calendarios');
  assert.strictEqual(LD.errorText({ error: "The Mac's clipboard is empty" }), 'El portapapeles del Mac está vacío');
});

test('a live stream that goes quiet is replaced, and each connection reports the agent version', () => {
  const { LD, streams, advance } = load();
  const versions = [];
  LD.onAgentVersion((v) => versions.push(v));
  LD.subscribe('stats', () => {});
  advance(100);
  assert.strictEqual(streams.length, 1);
  streams[0].emit('hello', { version: '1.3.0' });
  for (let i = 0; i < 6; i += 1) { advance(15000); streams[0].emit('ping', {}); }
  assert.strictEqual(streams.length, 1); // pings keep it
  advance(60000);
  assert.strictEqual(streams.length, 2); // silence replaces it
  assert.strictEqual(streams[0].closed, true);
  streams[1].emit('hello', { version: '1.3.1' });
  assert.deepStrictEqual(versions, ['1.3.0', '1.3.1']);
});

test('the Mac clock corrects a drifting iPad and gives the wall time in a zone', () => {
  const { LD, advance } = load();
  LD.setMacTime(5000); // the iPad says 0: it is 5 s behind the Mac
  advance(1000);
  assert.strictEqual(LD.macNow(), 6000);
  assert.strictEqual(LD.macDate(3600).getUTCHours(), 1);
});

test('settings lines split into label and value, the label defaulting to the value', () => {
  const { LD } = load();
  assert.deepStrictEqual(JSON.parse(JSON.stringify(LD.parseLines('Mail | Mail\nSafari\n\n | https://github.com\nMum |'))), [
    { label: 'Mail', value: 'Mail' },
    { label: 'Safari', value: 'Safari' },
    { label: 'https://github.com', value: 'https://github.com' }
  ]);
});

test('requests the Mac may take long over wait longer than the rest', () => {
  const { LD, requests } = load();
  LD.api('POST', '/api/shortcuts/run', { id: 'x' });
  LD.api('GET', '/api/reminders?list=', null);
  LD.api('GET', '/api/stats', null);
  assert.deepStrictEqual(requests.map((r) => r.timeout), [65000, 25000, 10000]);
});

test('the slideshow fades through every photo, skips one that fails and says when the folder is empty', () => {
  const { LD, requests, images, advance, el } = load(['ambient.js']);
  const frame = el();
  const stop = LD.slideshow(frame, 60);
  requests[0].respond({ photos: ['a.jpg', 'b.jpg'], folder: '~/Pictures/Afterdeck' });
  images[0].onload();
  const layers = frame.children;
  assert.deepStrictEqual([layers[0].style.opacity, layers[1].style.opacity], [0, 1]);
  assert.strictEqual(layers[1].style.backgroundImage, 'url("' + images[0].src + '")');
  advance(60000);
  images[1].onerror();
  assert.deepStrictEqual(images.map((i) => i.src.split('name=')[1]).sort(), ['a.jpg', 'b.jpg']);
  advance(2000); // both shown: a new shuffle
  requests[1].respond({ photos: [], folder: '~/Pictures/Afterdeck' });
  assert.strictEqual(frame.querySelector('.widget-msg').textContent, 'Add photos to ~/Pictures/Afterdeck on your Mac');
  stop();
  advance(120000);
  assert.strictEqual(requests.length, 2);
});

test('the night clock names the next timed event, skipping all-day and past ones', () => {
  const { LD } = load(['ambient.js']);
  const data = { now: 1000, today: '2026-12-19', events: [
    { allDay: false, start: 900, day: '2026-12-19', from: '08:00', title: 'Gym' },
    { allDay: true, start: 1100, day: '2026-12-20', from: '00:00', title: 'Holiday' },
    { allDay: false, start: 1200, day: '2026-12-20', from: '09:30', title: 'Standup' }
  ] };
  assert.strictEqual(LD.nextEventText(data), 'Tomorrow 09:30 · Standup');
  LD.setLanguage('es');
  assert.strictEqual(LD.nextEventText(data), 'Mañana 09:30 · Standup');
  assert.strictEqual(LD.nextEventText({ now: 1000, today: '2026-12-19', events: [] }), '');
});

test('countdowns count days to a date, or to the next one every year', () => {
  const { LD } = load(['widgets/countdown.js']);
  assert.strictEqual(LD.daysUntil('2026-12-31', '2026-12-19'), 12);
  assert.strictEqual(LD.daysUntil('2026-12-19', '2026-12-19'), 0);
  assert.strictEqual(LD.daysUntil('2026-12-01', '2026-12-19'), -18); // passed: not shown
  assert.strictEqual(LD.daysUntil('12-25', '2026-12-19'), 6);
  assert.strictEqual(LD.daysUntil('01-01', '2026-12-19'), 13); // next year's
  assert.strictEqual(LD.daysUntil('3-1', '2027-02-27'), 2);
  for (const bad of ['13-01', '2027-02-40', 'next friday', '']) { assert.strictEqual(LD.daysUntil(bad, '2026-12-19'), null); }
});

test("the Mac's wall time and day follow its own zone once known", () => {
  const { LD } = load();
  LD.setMacTime(Date.UTC(2026, 11, 19, 23, 30), 3600); // 00:30 on the 20th in a zone an hour ahead
  assert.strictEqual(LD.macWall().getUTCHours(), 0);
  assert.strictEqual(LD.isoDay(LD.macWall()), '2026-12-20');
  LD.setMacTime(Date.UTC(2026, 11, 19, 23, 30)); // a clock answer without a zone keeps the zone
  assert.strictEqual(LD.isoDay(LD.macWall()), '2026-12-20');
  assert.strictEqual(LD.wallTime(LD.macWall()), '00:30');
  LD.hour24 = false;
  assert.strictEqual(LD.wallTime(LD.macWall()), '12:30 AM');
});

test('a page set for an hour is due then, on the days it is set for', () => {
  const { LD } = load();
  const pages = [{ name: 'Desk' }, { name: 'Work', showAt: 9, showOn: 'weekdays' }, { name: 'Weekend', showAt: 9, showOn: 'weekends' },
    { name: 'Evening', showAt: 18 }];
  const at = (day, hour) => new Date(Date.UTC(2026, 11, day, hour, 30)); // December 2026: the 21st is a Monday
  assert.strictEqual(LD.scheduledPage(pages, at(21, 9)), 1);
  assert.strictEqual(LD.scheduledPage(pages, at(20, 9)), 2); // Sunday
  assert.strictEqual(LD.scheduledPage(pages, at(20, 18)), 3); // no showOn: every day
  assert.strictEqual(LD.scheduledPage(pages, at(21, 10)), -1);
  assert.strictEqual(LD.scheduledPage([{ name: 'Desk', showAt: 0 }], at(21, 0)), 0); // midnight is an hour too
});

test("a zone's offset comes from the Mac, which also sets the Mac's time", () => {
  const { LD, requests } = load();
  let got = null;
  LD.zoneOffset('Asia/Kolkata', (err, offset) => { got = [err, offset]; });
  assert.strictEqual(requests[0].url.split('?')[1].split('&')[0], 'tz=Asia%2FKolkata');
  requests[0].respond({ now: 7000, offset: 19800 });
  assert.deepStrictEqual(got, [null, 19800]);
  assert.strictEqual(LD.macNow(), 7000);
});

test('sunrise and sunset by the sunrise equation, and the days the sun never rises or sets', () => {
  const { LD } = load(['widgets/sky.js']);
  const hhmm = (ms, hours) => new Date(ms + hours * 3600000).toISOString().slice(11, 16);
  const london = LD.sunTimes('2026-06-21', 51.5074, -0.1278);
  assert.deepStrictEqual([hhmm(london.rise, 1), hhmm(london.set, 1)], ['04:43', '21:21']); // published: 04:43, 21:21 BST
  const winter = LD.sunTimes('2026-12-19', 51.5074, -0.1278);
  assert.deepStrictEqual([hhmm(winter.rise, 0), hhmm(winter.set, 0)], ['08:02', '15:52']);
  assert.deepStrictEqual(JSON.parse(JSON.stringify(LD.sunTimes('2026-12-19', 69.65, 18.96))), { always: 'down' }); // Tromsø
  assert.deepStrictEqual(JSON.parse(JSON.stringify(LD.sunTimes('2026-06-21', 69.65, 18.96))), { always: 'up' });
});

test('the moon phase, part lit and name', () => {
  const { LD } = load(['widgets/sky.js']);
  const full = LD.moonPhase(Date.UTC(2026, 11, 24, 1, 28));
  assert.strictEqual(full.name, 'Full Moon');
  assert.ok(full.lit > 0.99);
  assert.strictEqual(LD.moonPhase(Date.UTC(2026, 11, 9, 0, 52)).name, 'New Moon');
  assert.strictEqual(LD.moonPhase(Date.UTC(2026, 11, 13)).name, 'Waxing Crescent');
  assert.strictEqual(LD.moonPhase(Date.UTC(2026, 11, 31)).name, 'Last Quarter');
});

test("world clocks say how far each city's clock is from the Mac's", () => {
  const { LD } = load(['widgets/clock.js']);
  assert.strictEqual(LD.timeDifference(180), '+3 h');
  assert.strictEqual(LD.timeDifference(-270), '−4:30 h');
  assert.strictEqual(LD.timeDifference(330), '+5:30 h');
  assert.strictEqual(LD.timeDifference(0), 'Same time');
  LD.setLanguage('es');
  assert.strictEqual(LD.timeDifference(0), 'Misma hora');
});

test('a habit streak counts days in a row, still alive until today is over', () => {
  const { LD } = load(['widgets/habits.js']);
  assert.strictEqual(LD.habitStreak(['2026-12-28', '2026-12-27', '2026-12-26'], '2026-12-28'), 3);
  assert.strictEqual(LD.habitStreak(['2026-12-27', '2026-12-26'], '2026-12-28'), 2); // not done yet today
  assert.strictEqual(LD.habitStreak(['2026-12-26', '2026-12-25'], '2026-12-28'), 0); // missed yesterday
  assert.strictEqual(LD.habitStreak(['2026-12-28', '2026-12-26'], '2026-12-28'), 1);
  assert.strictEqual(LD.habitStreak(['2027-01-01', '2026-12-31'], '2027-01-01'), 2); // across a year
  assert.strictEqual(LD.habitStreak([], '2026-12-28'), 0);
  assert.strictEqual(LD.daysBetween('2026-12-28', '2026-12-25'), -3);
});
