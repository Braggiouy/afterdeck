/* Translations. English text is the key, so English needs no dictionary and the code stays readable. */
(function () {
  'use strict';

  var DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
    'September', 'October', 'November', 'December'];
  var dictionaries = { en: {} };
  var current = dictionaries.en;

  LD.LANGUAGES = [{ value: 'en', label: 'English' }, { value: 'es', label: 'Español' }];
  LD.lang = 'en';

  /** Marks English text for translation where it is defined; LD.t translates it where it is shown. */
  LD.N = function (text) { return text; };

  LD.addStrings = function (lang, strings) { dictionaries[lang] = strings; };

  LD.setLanguage = function (lang) {
    LD.lang = dictionaries[lang] ? lang : 'en';
    current = dictionaries[LD.lang];
    document.documentElement.lang = LD.lang;
  };

  /** The text in the current language, with {name} placeholders filled from vars. */
  LD.t = function (text, vars) {
    var out = current.hasOwnProperty(text) ? current[text] : text;
    if (LD.platform === 'windows') { out = out.replace(/\bMac\b/g, 'PC'); }  // on Windows "your Mac" reads "your PC", in Spanish too
    if (!vars) { return out; }
    return out.replace(/\{(\w+)\}/g, function (match, key) { return vars.hasOwnProperty(key) ? String(vars[key]) : match; });
  };

  /** Weekday name for Date#getDay(); short gives three letters ("Mon"). */
  LD.dayName = function (day, short) {
    return LD.t(short ? DAYS[day].slice(0, 3) : DAYS[day]);
  };

  LD.monthName = function (month) { return LD.t(MONTHS[month]); };

  LD.hour24 = true; // Settings › General › 24-Hour Time

  /** A 'YYYY-MM-DD' day from the Mac as a local Date at midnight. */
  LD.parseDay = function (day) {
    var p = day.split('-');
    return new Date(+p[0], +p[1] - 1, +p[2]);
  };

  /** Whole days from one 'YYYY-MM-DD' day to another: negative when `to` comes first. */
  LD.daysBetween = function (from, to) {
    return Math.round((LD.parseDay(to) - LD.parseDay(from)) / 86400000);
  };

  /** "Today", "Tomorrow", "Yesterday" or the weekday, for a 'YYYY-MM-DD' day on the Mac's calendar. */
  LD.dayLabel = function (day, today) {
    var diff = LD.daysBetween(today, day);
    if (diff === 0) { return LD.t('Today'); }
    if (diff === 1) { return LD.t('Tomorrow'); }
    if (diff === -1) { return LD.t('Yesterday'); }
    return LD.dayName(LD.parseDay(day).getDay());
  };

  /** When something happened on the Mac's calendar: "Today 10:32", "Monday 10:32", or "December 3" over a week ago. */
  LD.dayTime = function (day, hhmm, today) {
    var date = LD.parseDay(day);
    if (LD.daysBetween(day, today) < 7) { return LD.dayLabel(day, today) + ' ' + LD.clockTime(hhmm); }
    return LD.t('{month} {date}', { month: LD.monthName(date.getMonth()), date: date.getDate() });
  };

  /** The Mac's 'HH:MM' as "21:05", or "9:05 PM" with 24-hour time off. */
  LD.clockTime = function (hhmm) {
    if (LD.hour24 || !hhmm) { return hhmm; }
    var h = +hhmm.slice(0, 2);
    return (h % 12 || 12) + hhmm.slice(2) + ' ' + LD.t(h < 12 ? 'AM' : 'PM');
  };

  /** "Monday, December 10" / "Lunes, 10 de diciembre". */
  LD.longDate = function (day, month, date) {
    return LD.t('{weekday}, {month} {date}', { weekday: LD.dayName(day), month: LD.monthName(month), date: date });
  };
})();
