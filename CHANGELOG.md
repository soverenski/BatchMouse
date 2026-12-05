# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/), versions
follow `MAJOR.MINOR.PATCH`.

## [1.3.0] - 2026-12-05
First public release of the new interface (the previous 1.3.0 alpha previews are listed below).
### Added
- "Support the project" block in Settings → About: a Boosty link and a TRON (USDT/TRX) address with a copy button, separate from the program description.
- GitHub funding link (`.github/FUNDING.yml`), release notes with the platform status, and a Linux test report issue template.
### Changed
- Redesigned single-window interface with Lucide icons, settings and photo viewer as in-window modal cards, and live interface scale (100%, 110%, 125%).
- Many Russian interface texts rewritten to describe the terms more precisely. The other languages have not been reworked this way yet and still need a review for each country, language and its conventions.
- On macOS, modal windows dim the background instead of blurring it (blur remains on Windows).
- Documentation for macOS and Linux is now in English (the Russian versions are kept as `*.ru.md`).
### Fixed
- macOS: Settings → General no longer fails with a `'popdown'` error after opening a drop-down list. The cause was tkinter's `KeyError` when asking for the focus or mouse-grab owner while a Combobox list is open. All such lookups now go through safe wrappers.
- macOS trackpad: choosing an item in a drop-down list (for example the language) works with a single tap, without having to press, move slightly and release.
### Testing status
- Windows and macOS: tested by the author; builds are considered stable.
- Linux: **not tested on a real desktop.** Only automated tests on a virtual X11 display and unit tests were run. Help with testing is welcome, see [README_LINUX.md](README_LINUX.md).

## [1.3.0-alpha.7] - 2026-12-04 (development preview)
### Fixed
- Wrap About text to the available width beside the logo instead of a fixed narrow column. Reflow on resize and interface scaling.
- Align the three About actions in an equal-width row with even gaps; stack them when necessary to keep localized labels readable. Preserve all existing wording and callbacks.

## [1.3.0-alpha.6] - 2026-12-04 (development preview)
### Fixed
- Show export warning tooltips to the left when space allows; measure all tooltips and keep them within the owning window. Preserve the in-window tooltip implementation on macOS to avoid focus changes.
- Reduce the photo viewer header font from 24 to 16 points at 100% scale, without changing other page/modal headings or fullscreen/close controls.

## [1.3.0-alpha.5] - 2026-12-04 (development preview)
### Changed
- Open individual photos in a large application-owned modal over the gallery (94% of available client width and height, with a minimum margin). Preserve the sidebar and gallery state in ordinary viewing mode.
- Keep a visible close cross and fullscreen toggle in the header, even for long filenames. Fullscreen expands the same card; Esc first exits fullscreen, then closes the viewer. Keep the existing Return to gallery button, editing, navigation and zoom controls.
- Reuse the optional Windows in-memory blurred backdrop. Keep the previous unblurred, input-blocking fallback on macOS/Linux or if capture fails. Make the viewer side panel scrollable and responsive at high interface scale.
### Testing status
- User confirmed Alpha 4 backdrop and live interface scale on Windows. Alpha 5 viewer tested with real Tk/X11, including a virtual window manager and a simulated Windows backdrop; physical Windows and macOS viewer checks still required.

## [1.3.0-alpha.4] - 2026-12-04 (development preview)
### Changed
- Apply interface scale (100%, 110%, 125%) immediately through a state-preserving UI rebuild; keep the selected scale on restart. During a background archive/export operation, scale changes are blocked rather than destroying the active controller.
- Merge language, theme and interface scale into General settings; retain Data and About. Keep all existing Lucide artwork unchanged.
- Tighten onboarding title/description spacing and adapt illustration size to available screen height at large DPI. Keep the controls at the bottom.
- Experimental Windows modal backdrop: render only BatchMouse's own client area using PrintWindow, blur/dim in memory, discard on close. If capture fails or on macOS/Linux, retain the existing unblurred modal. No desktop capture, new dependency, or permission request.
### Testing status
- Non-graphical regression suites and real Tk/X11 navigation, live scale, onboarding and modal tests. Windows capture simulated for overlay tests; actual Windows and macOS device checks still required.

## [1.3.0-alpha.3] - 2026-12-04 (development preview)
### Changed
- Replace sidebar, settings, onboarding and marking pictograms with local Lucide 0.468.0 icons. Bundle source SVGs, antialiased alpha masks and ISC/MIT notices. No new runtime dependencies.
- Settings and Pinterest rules open as centered application-owned modal cards. The underlying page remains in place; background input is blocked until closing. Settings has four internal sections.
- Keep native short-lived dialogs, and restore the application-owned grab after a nested dialog closes. Maintain platform click handling; constrain fallback click/wheel routing to the modal while open.
- Tk 8.6 cannot provide a portable translucent child overlay; the background is visible but not dimmed. No screen capture or new toolkit.

## [1.3.0-alpha.2] - 2026-12-04 (development preview)
### Changed
- Sidebar tooltips are shown only in collapsed mode. Antialias the existing outline paths, pending approval of a replacement icon library.
- Constrain embedded Pinterest rules and disclaimer to readable content width.
- Add a saved interface scale preference (100%, 110%, 125%); applies on restart. Enlarged viewer settings panel can scroll. System dialogs retain native scaling.
- Replace the system title preview message with a themed scrollable example dialog; group examples by photo and explain missing EXIF dates once.
- Use a themed command dropdown for More in My exports; existing action and confirmation handlers retained.
- Center onboarding pictograms as raster images instead of platform-dependent font glyphs. Preserve the app logo.
### Testing status
- Focused UI checks on virtual Linux/X11 and existing non-graphical tests. Re-test on physical Windows and macOS, including high DPI. Final icon library not yet selected; no new third-party icons distributed.

## [1.3.0-alpha.1] - 2026-12-04 (development preview)
### Added
- Single-window navigation with collapsible, persistent sidebar, outline icons and localized labels.
- Embedded gallery, photo viewer, export pages, storage, settings and Pinterest rules; temporary dialogs remain separate.
- Full-screen viewer toggle and return to gallery; the viewer automatically collapses the sidebar and restores it on exit.
- Persistent export form, selected batch and gallery position across ordinary page changes; background jobs continue when switching pages.
- Integration test `tests/test_navigation.py` using a temporary archive and real Tk.
### Changed
- Prevent concurrent archive/export mutations and closing the application while a foreground worker is running; navigation remains available.
- Theme updates redraw cached gallery card backgrounds and embedded widgets; scroll containers release callbacks on destruction.
- No changes to database schema, CSV generation, original images, secret storage or network provider implementations.
### Testing status
- Alpha only. Linux/X11 virtual display and platform unit tests; macOS and Windows physical-device testing is pending. No release binaries or installer published.

## [1.2.12] - 2026-12-04
### Added
- Four new interface languages (beta): Spanish, Portuguese (Brazil), German and French. The language is chosen
  automatically from the system language on first launch (any other language falls back to English) and can be
  changed in Settings.
- Titles and descriptions of pins can be generated in these languages too (months, seasons, date formats, templates);
  the list of text languages is now separate from the interface languages.
- Schedule phrases such as "cada hora 08:00-22:00", "stündlich 08:00-22:00" or "toutes les heures 08:00-22:00" work in the
  new languages (the English and Russian phrases still work).
### Changed
- A missing translation now falls back to English (Russian only for the Russian interface).
- Tests check every language for matching keys, placeholders and line breaks.

## [1.2.11] - 2026-12-02
### Changed
- Renamed from PinCrate to **BatchMouse**. Existing data (folder `PinCrate` or `Pacepost`) and saved tokens are migrated
  automatically. The debug variable is now `BATCHMOUSE_DEBUG_KEYS`; Linux shortcuts under old names are removed
  by `install_linux.sh`.
- New logo (a sleeping mouse) used at every size, including the small 16/24/32 px icons; the old logo is retired.
- New purple color palette (#976BAC) for the whole interface, in both light and dark themes.
### Added
- A non-affiliation notice in About: "Unofficial open-source tool. Not affiliated with or endorsed by Pinterest."

## [1.2.10] - 2026-11-29
### Added
- GitHub-ready documentation: README (EN/RU), privacy policy, third-party notices, license (GPL-3.0-or-later),
  contributing and security guides, issue templates, CI and release workflows.
- License and "Source code" button in the About section.

## [1.2.9] - 2026-11-29
### Added
- Author credit "by Egor Soverensky" in About, the welcome screen, README, the installer and the executable properties.

## [1.2.8] - 2026-11-29
### Changed
- Rescanning a folder now removes records of photos that no longer exist, so counters match the real archive. Records of
  already exported photos are kept as export history; nothing is removed if the folder is missing or looks empty
  (for example, a disconnected drive).

## [1.2.7] - 2026-11-29
### Changed
- Photo viewer: much wider arrow zones; a repeated click at the edge always turns the page instead of zooming.
- "Back" / "Next" buttons stay in one fixed place at the top of the side panel.

## [1.2.6] - 2026-11-28
### Fixed
- macOS: clicks lost by Tk 8.6 on a touchpad are now also handled for notebook tabs, lists, the photo viewer,
  checkboxes, entries and links.

## [1.2.5] - 2026-11-28
### Fixed
- macOS: a click on a stationary pointer is no longer lost (system click counter used as a fallback).

## [1.2.4] - 2026-11-28
### Fixed
- macOS: clicking the Dock icon restores a minimized window.
- Opening the same window twice (gallery, export, settings) brings the existing one forward.

## [1.2.3] - 2026-11-28
### Changed
- macOS: buttons react on press; large Dock icon.
- Faster loading: fewer database connections and writes, cached folder sizes and keychain reads, fewer redraws.

## [1.2.2] - 2026-11-28
### Fixed
- Button clicks no longer depend on spurious "pointer left" events between press and release.

## [1.2.1] - 2026-11-28
### Changed
- Renamed from Pacepost to **PinCrate**. Existing data and saved tokens are migrated automatically.
- New logo and icons (including a simplified icon for small sizes); logo in the welcome screen and About.
- Touchpad scrolling works from anywhere in a window.

Earlier versions (named Pacepost) were pre-release and are not listed. Entries up to 1.2.10 use the name PinCrate.
