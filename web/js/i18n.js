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

  /** "Monday, December 10" / "Lunes, 10 de diciembre". */
  LD.longDate = function (day, month, date) {
    return LD.t('{weekday}, {month} {date}', { weekday: LD.dayName(day), month: LD.monthName(month), date: date });
  };
})();
