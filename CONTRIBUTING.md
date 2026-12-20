# Contributing to Afterdeck

Thanks for helping! Bug reports, ideas and pull requests are all welcome.

## Ground rules

- **The iPad side must run in Safari 9 (iOS 9.3.5).** Plain ES5: no `let`/`const`, arrow functions, template literals,
  `fetch`, Promises or CSS grid. ESLint and the tests enforce most of this.
- **The Mac agent uses only the Python standard library.** No new dependencies.
- **Keep it small.** Prefer the helpers in `web/js/core.js` (`LD.*`) and the existing patterns over new abstractions.
- **Never widen what the iPad can do on the Mac** without a permission in `config.json` and a check on the agent side.

## Getting started

```sh
npm install      # ESLint only
python3 -m agent --verbose
npm run check    # lint and tests: run before every pull request
```

To add a widget, read [docs/widgets.md](docs/widgets.md). If you change anything the iPad renders, go through the relevant
parts of [docs/ipad-test-checklist.md](docs/ipad-test-checklist.md) on a real iPad if you have one, or say so in the
pull request if you don't.

## Pull requests

- One change per pull request, with a short description of what and why, and screenshots for visual changes.
- Add or update tests for agent changes.
- Update the README, or the [guide](docs/guide.md) for details, when behaviour changes.

Security issues: please follow the [Security Policy](SECURITY.md) instead of opening an issue.
