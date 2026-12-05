# Contributing to BatchMouse

Thanks for helping! Bug reports, ideas and pull requests are welcome.

## Help wanted: Linux testing

The Linux version has **not been tested on a real desktop**; only automated tests on a virtual X11 display were run.
If you use Linux, please follow the checklist in [README_LINUX.md](README_LINUX.md) and submit a
[Linux test report](https://github.com/soverenski/BatchMouse/issues/new?template=linux_test_report.yml). Fixes for what you find are very welcome.

## Reporting bugs

Use the bug report template. Please include the BatchMouse version (Settings → About), your operating system, and for
interface problems on macOS or Linux the Tk version. For click or scroll problems run the program with
`BATCHMOUSE_DEBUG_KEYS=1` and attach the last lines of `app.log`, after removing personal paths.

## Development setup

```bash
git clone https://github.com/soverenski/BatchMouse.git && cd BatchMouse
python3 -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Python 3.10+ with Tk is required.

## Tests

Tests are plain scripts and use a fake Tk, so they run without a display:

```bash
for t in tests/test_*.py; do python "$t" || exit 1; done
```

Please add or update a test for behavior you change. Interface text must exist in both `publisher/strings_ru.py`
and `publisher/strings_en.py`; `tests/test_i18n.py` checks this and also flags unused keys.

## Translations

The interface is available in Russian, English, Spanish, Portuguese (Brazil), German and French. Spanish, Portuguese,
German and French are beta translations; native speakers' corrections are very welcome (edit `publisher/strings_xx.py`
and open a pull request, or open an issue with the wording you suggest).

To add a language:

1. Copy `publisher/strings_en.py` to `publisher/strings_xx.py` and translate the values. Keep the keys, the
   `{placeholders}` and the line breaks (`\n`) exactly as they are. Keep the Pinterest button names that appear in
   quotes (for example “Bulk create Pins”), because they are shown by Pinterest itself.
2. Register the language in `publisher/i18n.py`: `LANGUAGE_NAMES`, `STRINGS` and, until a native speaker has reviewed it,
   `BETA_LANGUAGES`. Add the system-language mapping in `language_from_tag` if the usual two-letter code is not enough.
3. Add its data for titles and descriptions to `LANG_DATA` in `publisher/exporter.py`: months, seasons, date format
   and the four default templates. If the language has its own way to say "every hour" or "every 30 minutes", add the
   words to the schedule pattern there as well (the phrase in the `exp.times_hint` text must work).
4. Run `python tests/test_i18n.py`, `python tests/test_languages.py` and the other tests. They check that all keys,
   placeholders and line breaks match, and that the example schedule phrase of every language is accepted.

Right-to-left languages (Arabic, Hebrew) are not supported yet, because Tk has no right-to-left layout.

## Guidelines

- Keep changes focused; describe the problem and how you checked the fix.
- The program must stay local-first: no telemetry, no hidden network requests, originals are never modified.
- Be careful with platform differences (Windows, macOS with Tk 8.6, Linux); mention which systems you tested.
- User-visible changes go into `CHANGELOG.md`.

## License of contributions

By submitting a contribution you agree that it is licensed under GPL-3.0-or-later, the same as the project, and that
you have the right to submit it.
