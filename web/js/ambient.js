/* Afterdeck ambient screens: the photo slideshow, and the screensaver and night clock shown over the dashboard. ES5 only. */
(function () {
  'use strict';

  var FADE_MS = 2000; // keep in step with .slide's transition
  var SCREENSAVER_SECONDS = 30;

  function shuffled(list) {
    var out = list.slice();
    for (var i = out.length - 1; i > 0; i -= 1) {
      var j = Math.floor(Math.random() * (i + 1));
      var t = out[i];
      out[i] = out[j];
      out[j] = t;
    }
    return out;
  }

  /** Photos from the Mac's photo folder in el, in shuffled order, fading to the next every `seconds`.
   *  While paused() is true it waits on the current photo. Returns a function that stops it. */
  LD.slideshow = function (el, seconds, paused) {
    var layers = [LD.el('div', 'slide'), LD.el('div', 'slide')];
    var front = 0;
    var queue = [];
    var misses = 0; // photos in a row the Mac couldn't make
    var timer = null;
    var stopped = false;
    el.appendChild(layers[0]);
    el.appendChild(layers[1]);

    function later(ms) {
      clearTimeout(timer);
      if (!stopped) { timer = setTimeout(next, ms); }
    }

    function say(text) {
      LD.each(layers, function (layer) { layer.style.opacity = 0; });
      var note = el.querySelector('.widget-msg');
      if (!note) {
        note = LD.el('div', 'widget-msg');
        el.appendChild(note);
      }
      note.textContent = text;
    }

    function hush() {
      var note = el.querySelector('.widget-msg');
      if (note) { el.removeChild(note); }
    }

    // A new shuffle each time round, so photos added to the folder join in.
    function refill() {
      LD.api('GET', '/api/photos', null, function (err, data) {
        if (stopped) { return; }
        if (err || !data.photos.length) {
          say(err || LD.t('Add photos to {folder} on your Mac', { folder: data.folder }));
          later(60000);
          return;
        }
        queue = shuffled(data.photos);
        misses = 0;
        next();
      });
    }

    function next() {
      if (paused && paused()) {
        later(seconds * 1000);
        return;
      }
      if (!queue.length) {
        refill();
        return;
      }
      var img = new Image();
      img.onload = function () {
        if (stopped) { return; }
        misses = 0;
        hush();
        front = 1 - front;
        layers[front].style.backgroundImage = 'url("' + img.src + '")';
        layers[front].style.opacity = 1;
        layers[1 - front].style.opacity = 0;
        later(seconds * 1000);
      };
      img.onerror = function () {
        misses += 1;
        if (misses >= 5) {
          say(LD.t('Couldn\'t load the photos from your Mac'));
          later(60000);
        } else {
          later(FADE_MS);
        }
      };
      img.src = LD.tokenUrl('/api/photos/photo', 'name', queue.shift());
    }

    refill();
    return function () {
      stopped = true;
      clearTimeout(timer);
    };
  };

  // ---- Screens over the dashboard: photos with the time, or the night clock ----

  var screenEl = document.getElementById('ambient');
  var shown = '';
  var stops = []; // what the shown screen keeps running, stopped when it goes

  function every(ms, fn) {
    fn();
    var timer = setInterval(fn, ms);
    stops.push(function () { clearInterval(timer); });
  }

  function clockFace(wall) {
    var face = LD.el('div', 'ambient-clock');
    var time = LD.el('div', 'ambient-time');
    var date = LD.el('div', 'ambient-date');
    face.appendChild(time);
    face.appendChild(date);
    every(10000, function () {
      var d = wall();
      var text = LD.clockTime(LD.pad2(d.getUTCHours()) + ':' + LD.pad2(d.getUTCMinutes()));
      if (time.textContent === text) { return; }
      time.textContent = text;
      date.textContent = LD.longDate(d.getUTCDay(), d.getUTCMonth(), d.getUTCDate());
      // Nudged a little each minute, so the same pixels never stay lit.
      face.style.webkitTransform = 'translate(' + Math.round(Math.random() * 24) + 'px,' + Math.round(Math.random() * -24) + 'px)';
    });
    return face;
  }

  /** The next timed event on the Mac's calendar as "Tomorrow 09:30 · Standup", or '' when there is none. */
  LD.nextEventText = function (data) {
    for (var i = 0; i < data.events.length; i += 1) {
      var e = data.events[i];
      if (!e.allDay && e.start > data.now) { return LD.dayLabel(e.day, data.today) + ' ' + LD.clockTime(e.from) + ' \u00B7 ' + e.title; }
    }
    return '';
  };

  // Left empty without calendar access.
  function nextEvent() {
    var line = LD.el('div', 'ambient-next');
    every(600000, function () {
      LD.api('GET', '/api/calendar?days=2', null, function (err, data) {
        line.textContent = err ? '' : LD.nextEventText(data);
      });
    });
    return line;
  }

  /** Covers the dashboard with the photo screensaver ('photos') or the night clock ('clock'); any other mode uncovers it.
   *  wall() is the Mac's time, read with getUTCHours() and the like. */
  LD.showAmbient = function (mode, wall) {
    if (mode !== 'photos' && mode !== 'clock') { mode = ''; }
    if (mode === shown) { return; }
    shown = mode;
    LD.each(stops, function (stop) { stop(); });
    stops = [];
    LD.clear(screenEl);
    screenEl.className = mode || 'hidden';
    if (!mode) { return; }
    var face = clockFace(wall);
    if (mode === 'photos') {
      stops.push(LD.slideshow(screenEl, SCREENSAVER_SECONDS));
    } else {
      face.appendChild(nextEvent());
    }
    screenEl.appendChild(face);
  };
})();
