/* Afterdeck ambient screens: the photo slideshow, and the screensaver shown over the dashboard. ES5 only. */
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

  // ---- Screensaver: photos with the time, over the dashboard ----

  var screenEl = document.getElementById('ambient');
  var stopSlides = null;
  var clockTimer = null;

  function renderClock(clock, wall) {
    var d = wall();
    var time = LD.clockTime(LD.pad2(d.getUTCHours()) + ':' + LD.pad2(d.getUTCMinutes()));
    if (clock.firstChild.textContent === time) { return; }
    clock.firstChild.textContent = time;
    clock.lastChild.textContent = LD.longDate(d.getUTCDay(), d.getUTCMonth(), d.getUTCDate());
    // Nudged a little each minute, so the same pixels never stay lit.
    clock.style.webkitTransform = 'translate(' + Math.round(Math.random() * 24) + 'px,' + Math.round(Math.random() * -24) + 'px)';
  }

  /** Shows the screensaver ('photos') or hides it (''). wall() is the Mac's time, read with getUTCHours() and the like. */
  LD.showAmbient = function (mode, wall) {
    var on = mode === 'photos';
    if (on === !!stopSlides) { return; }
    clearInterval(clockTimer);
    if (stopSlides) { stopSlides(); }
    stopSlides = null;
    LD.clear(screenEl);
    screenEl.className = on ? '' : 'hidden';
    if (!on) { return; }
    var clock = LD.el('div', 'ambient-clock');
    clock.appendChild(LD.el('div', 'ambient-time'));
    clock.appendChild(LD.el('div', 'ambient-date'));
    stopSlides = LD.slideshow(screenEl, SCREENSAVER_SECONDS);
    screenEl.appendChild(clock);
    renderClock(clock, wall);
    clockTimer = setInterval(function () { renderClock(clock, wall); }, 10000);
  };
})();
