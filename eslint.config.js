// The iPad runs Safari 9 (iOS 9.3.5): parse client code as ES5 and forbid
// later built-ins that Safari 9 lacks, since we cannot test on an iOS 9 emulator.
const SAFARI9_MISSING_GLOBALS = [
  'Promise', 'fetch', 'Map', 'Set', 'WeakMap', 'WeakSet', 'Symbol', 'Proxy', 'Reflect',
  'Intl', 'URLSearchParams', 'IntersectionObserver', 'ResizeObserver', 'requestIdleCallback'
].map((name) => ({ name, message: name + ' is not available in Safari 9.' }));

const SAFARI9_MISSING_PROPERTIES = [
  { object: 'Object', property: 'assign' },
  { object: 'Object', property: 'values' },
  { object: 'Object', property: 'entries' },
  { object: 'Array', property: 'from' },
  { object: 'Array', property: 'of' },
  { object: 'Number', property: 'isNaN' },
  { object: 'Number', property: 'isInteger' },
  { object: 'String', property: 'raw' },
  { property: 'includes' },
  { property: 'startsWith' },
  { property: 'endsWith' },
  { property: 'padStart' },
  { property: 'padEnd' },
  { property: 'repeat' },
  { property: 'find' },
  { property: 'findIndex' },
  { property: 'fill' },
  { property: 'closest' },
  { property: 'append' },
  { property: 'prepend' }
].map((rule) => Object.assign({ message: 'Not available in Safari 9.' }, rule));

module.exports = [
  {
    files: ['web/js/**/*.js'],
    languageOptions: {
      ecmaVersion: 5,
      sourceType: 'script',
      globals: {
        window: 'readonly',
        document: 'readonly',
        location: 'readonly',
        localStorage: 'readonly',
        XMLHttpRequest: 'readonly',
        setTimeout: 'readonly',
        clearTimeout: 'readonly',
        setInterval: 'readonly',
        clearInterval: 'readonly',
        navigator: 'readonly',
        Image: 'readonly',
        EventSource: 'readonly',
        console: 'readonly',
        LD: 'readonly'
      }
    },
    rules: {
      'no-undef': 'error',
      'no-redeclare': 'error',
      'no-unused-vars': ['error', { caughtErrors: 'none' }], // ES5 catch needs a parameter
      strict: ['error', 'function'],
      'no-restricted-globals': ['error', ...SAFARI9_MISSING_GLOBALS],
      'no-restricted-properties': ['error', ...SAFARI9_MISSING_PROPERTIES],
      'no-restricted-syntax': ['error', {
        selector: "CallExpression[callee.property.name='forEach'][callee.object.callee.property.name=/^(querySelectorAll|getElementsBy)/]",
        message: 'NodeList.forEach is not available in Safari 9; use LD.each.'
      }]
    }
  }
];
