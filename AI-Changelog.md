# AI Changelog

Changes made to this fork with AI assistance (Claude Code, model Claude Opus 5.5). Sleep Climate itself was created
by **[papptronix](https://github.com/papptronix)** ([upstream](https://github.com/papptronix/ha-sleep-climate)); this
file only lists what the AI-assisted work changed on top of their version 0.6.17.

## 0.10.3 (2026-12-16): the bed is switched off even when its cloud is down for a moment

**Request:** check the program's logs for errors.

- **Switching the bed off at a program's end is tried again** (`runner.py`, `const.py`). On Dec 15 the one try failed
  because Eight Sleep's cloud was down for half a minute, and the bed stayed on. Now a failed or impossible switch-off
  is tried again every 60 s, up to 10 times. The tries stop once the bed is seen off, a program starts, or Home
  Assistant shuts down. A warning is logged at the first failure and if every try fails.
- Three new tests (`tests/test_init.py`).

## 0.10.2 (2026-12-14): passes HACS's own check

- The drawings the icon and logo are made from (`icon.svg`, `logo.svg`) moved from `brand/` to `docs/brand/`. HACS
  turns down an integration with files in `brand/` that Home Assistant does not use. Nothing else changed.

## 0.10.1 (2026-12-14): the card, the pop-up and the controls fit a phone

**Request:** make the dashboards work on mobile.

- **The chart is drawn at the width it has** (`frontend/sleep-climate-card.js`) instead of being shrunk to fit, so its
  text is 11 px on every phone (it was 7.5 to 9.4 px). It draws again when the phone is turned, and shows fewer hour
  labels where there is little room.
- **Buttons are at least 44 px high**, the size a finger needs: the gear, the modes, the fan speeds, Turn off, Back to
  plan and OK. The "Tonight's steps" line and the study links have a larger area to tap.
- **Mode and fan names are never cut**: a long one ("Heat/Cool") gets a wider button, and the row wraps.
- **With the phone on its side** the controls are in two columns, and the pop-up is wider with its OK always in view.
  Before, Turn off, Back to plan and OK were below the edge of the screen.
- The card asks for the full width of a dashboard section by default.
- Tests, at 320, 360 and 390 px wide and at 844 × 390: `test_card_fits_a_phone`, `test_popup_fits_a_phone`,
  `test_sheet_fits_a_phone`, `test_long_button_names_fit_a_phone`, `test_chart_redraws_when_the_phone_turns`.

**Requests:** give this plugin an icon; publish this plugin to HACS.

- **An icon of its own** (`brand/`): a bed under a moon, with a line going from cool blue to warm orange. The icon
  before it is the original project's, which is in HACS too, so the two could not be told apart.
- **Links go to this fork**: the manifest's code owner, documentation and issue tracker, the card's help link, the
  README badges and the "Open in HACS" button. The credit to papptronix is unchanged.

## 0.10.0 (2026-12-13): a program an automation cut short resumes by itself

**Request:** add an auto resume if the cycle doesn't complete (an automation, "Turn Off 8 Sleep", had switched the bed
off at 8:05 AM, before the wake-up ramp was over, and that ended the program).

- **An automation's switch-off no longer ends the program** (`runner.py`): after the 30-second grace the bed is
  switched back on with the step running now, and tried again every 5 minutes until it is on. A temperature set by
  hand that was holding is kept. Within 2 minutes of the planned end it counts as finished, as before.
- **How an automation is told from a person:** the context id of the bed's `off` state, or of the last call that
  switched this bed off (within 60 s, for cloud beds that report it late), belongs to an automation and has no user.
  Everything else (a person in Home Assistant, the card, the bed's app or remote) still ends the program, as does a
  bed found off after a restart.
- **At most 12 resumes a night** (`const.py` `MAX_RESUMES`), then the program ends with the new reason "switched off by
  an automation" and a warning in the log.
- Tests: `test_automation_switching_the_bed_off_resumes`, `test_automation_off_reported_late_resumes`,
  `test_persons_off_still_ends`, `test_resume_limit`, `test_automation_off_at_the_end_is_finished`,
  `test_resume_keeps_the_held_temperature`.

## 0.9.1 (2026-12-11): the wake-up ramp ends at the start of the wake-up window

**Request:** make the ramp-up start at the beginning of the wake-up time (in AI mode, the 110° step was due at
8:05 AM for an 8:35 AM "usual" wake-up, and the bed was switched off at 8:00 before it ran).

- **With a wake-up ramp, the night ends at the wake-up window's earliest time** (`engine/program.py`
  `window_start`, `runner.py`): the whole ramp, warmest step last, is done by the earliest time you might get up,
  whatever picked the morning (your usual wake-up, the best time, the sleep target, or the AI mode's plan). "A fixed
  time" keeps its time; a window starting after the planned end never makes the night longer; old saves without
  times use the window the Mornings page shows (6:00 AM weekdays, 7:30 AM weekends). The rule's own wake-up note
  is left out when the ramp moved the end.
- Tests: `test_window_start_ends_the_ramp_at_the_earliest_wake_up`,
  `test_wake_up_ramp_ends_at_the_start_of_the_wake_up_window`.

## 0.9.0 (2026-12-10): change the sleep-data source any time; 14, 24 or 34 nights for the AI; app changes hold

**Requests:** make app changes hold too, like the card; let the health provider be changed at any time; let the
health data be chosen for 14, 24 or 34 days.

- **Changes on the bed's own app or remote hold** (`runner.py`, `devices.py`): a new target temperature (or fan
  speed) the program didn't set holds for the step running now, like a change from the card's controls, so the
  5-minute resend doesn't undo it; the next step (or Back to plan) sets the plan again. In the 2 minutes after a step
  is sent, the bed showing its previous target again is taken as a cloud bed catching up, not a change.
- **Reconfigure: where the nights come from** (`config_flow.py`): Devices & services → Sleep Climate → ⋮ →
  Reconfigure. Pick Oura, Google Health or Google Fit and sign in; the same entry is updated (unique id, entities,
  card, automations and settings stay). The account is saved as `account` in the entry data; signing in again checks
  that account. The saved nights are tagged with their account and read afresh after a switch (`coordinator.py`). An
  account already used by another bed is refused.
- **AI biorhythm: 14, 24 or 34 nights** (Pop-up and AI page, option `ai_nights`, default 14): how many recent nights
  the AI reads night by night (`engine/ai_program.py` `prompt(recent_nights=...)`). Changing it asks for a new design.
  The Night program page and the AI consent page show the number chosen.
- **README:** Reconfigure, the nights choice, the 5-minute resend and holds; corrected "changes apply from the next
  start" (since 0.8.2 they apply at once).
- **Tests:** 3 new (bed change holds, reconfigure Oura → Google Health then re-sign-in, AI nights), 1 updated.
  119 passed, ruff clean.

## 0.8.4 (2026-12-10): the step running now is sent again every 5 minutes

**Request:** send the temperature requests every 5 minutes.

- **Runner:** while a program runs, the step running now (mode, temperature, fan) is sent to the bed again every 5
  minutes (`RESEND`), so a bed that dropped a command, or came back from being unreachable (the Eight Sleep entity
  often does) with another target, is set as planned again within minutes. A step that couldn't be sent counts as
  sent once a resend gets through.
- **Not sent again:** while the bed is off (switching off by hand ends the program; it is never turned back on),
  while it can't be reached, while a step is being sent, or over a change made from the card's controls during that
  step (until the next step or Back to plan). A change made on the bed's own remote or app is set back to the plan
  within 5 minutes.
- **Tests:** 1 new. 116 passed, ruff clean.

## 0.8.3 (2026-12-09): wake-up times and pop-up people stick

**Request:** the wake-up times and the people (person entities) didn't stick.

- **Wake-up times** (Configure → Mornings): with the rule "My usual wake time" the page saved no times at all, so
  the times entered were dropped and the page showed the defaults again. The window's times are now always saved
  with the rule and shown again as entered. New times together with "My usual wake time" (which doesn't use them)
  now give an error saying to pick "A fixed time" or a window rule, instead of being quietly ignored.
- **Pop-up people** (Configure → Pop-up and AI): the people were thrown away unless "Show the pop-up to" was also
  switched to the second choice. Picking people now selects that choice; emptying the field with the first choice
  removes them.
- **Tests:** 2 new; 3 updated (setup forms entered new times with "usual"). 115 passed, ruff clean.

## 0.8.2 (2026-12-09): settings saved during a night apply to it

**Request:** make the settings stick; they didn't.

- **Cause:** the settings were saved (they were in Home Assistant's config entry), but saving reloads the sleeper and a
  program already running carried on with the schedule it was started with. So a change made during the night (the
  wake-up ramp, temperatures, mornings, limits) only showed up the next night, and looked like it hadn't stuck.
- **Fix** (`runner.py`): each run remembers which settings it was planned with. When it resumes after a reload with
  different ones, the night is rebuilt as if it had started with them (same start time): steps already over stay over,
  the rest follow the new settings, and the step running now is sent to the bed again. The rebuilt run is saved. A plain
  restart, or a change only to the pop-up or the AI-note task, carries on unchanged.
- **Tests:** 1 new (saving the wake-up ramp mid-night changes tonight's remaining steps, keeps the start and end,
  re-sends the current step and survives a restart). 113 passed.

## 0.8.1 (2026-12-08): wake-up ramp

**Request:** warm the bed to about 87°F for an hour, then 95°F for two hours, then 110°F for the last 30 minutes before
waking: 3 h 30 min of warming in all.

- **New settings page "Wake-up ramp"** (Configure → Wake-up ramp): up to four steps (temperature + minutes), run in
  order, the last one ending at the wake-up time. Saved as the option `wake_ramp`; each step is checked against the
  bed's own range (Eight Sleep: 55–110°F). All empty removes it.
- **Engine** (`engine/program.py`): `validate_ramp`, `apply_ramp` (the ramp's last step becomes the wake phase; the
  others ride in the before-waking phase) and `schedule()` laying the ramp out as numbered steps (`part` "1/2", "2/2").
  On a late start the ramp's earliest (coolest) steps give up their time first.
- **Runner:** the ramp replaces the before-waking and wake phases of whichever program runs (recommended, your
  biorhythm or the AI's), in tonight's schedule and in the "normal" comparison line. The nightly rules' changes that
  only touch those two phases are dropped from the list, since they no longer happen. The ramp steps aren't used to
  learn from manual changes.
- **Card:** ramp steps are named "Before waking 1/2", "2/2".
- **Interpretation:** "87° for 1 hour, 95° for 2 hours, 110° for 30 minutes" read as one rising ramp, coolest first:
  87°F from 3 h 30 min before waking, 95°F from 2 h 30 min before, 110°F for the last 30 min.
- **Tests:** 4 new (layout, late start, validation, settings page to bed end to end). 112 passed, ruff clean.

## 0.8.0 (2026-12-07): integration id renamed to `sleep_climate_ctp`

So this fork can be installed next to the original Sleep Climate without clashing.

- **Domain** `sleep_climate` → `sleep_climate_ctp`: folder `custom_components/sleep_climate_ctp`, `manifest.json`,
  `const.DOMAIN`. Everything built from `DOMAIN` follows: services (`sleep_climate_ctp.adjust`, `.back_to_plan`),
  events (`sleep_climate_ctp_started` / `_finished` / `_note`), the card's websocket command
  (`sleep_climate_ctp/card`), the card's URL and the storage files (`.storage/sleep_climate_ctp.*`).
- **Card** renamed to `custom:sleep-climate-ctp-card`, and its controls event to `sleep_climate_ctp_controls`. Two
  copies can't register the same element name, so the old name would have clashed with the original integration.
- **Unchanged:** the display name, and entity ids (`switch.sleep_climate_<name>_night_program`). Entity ids come from
  the device name, not the domain.
- **Breaking for existing installs:** an entry made under `sleep_climate` doesn't load under the new id. Either set it
  up again, or (as on the deployment server) move the entry, its application credential, entity and device registry
  entries, and its `.storage/sleep_climate.*` files to the new id while Home Assistant is stopped.
- Tests and README updated; 108 passed, ruff clean. The browser tests in `tests_frontend/` were updated but not run.

## 0.7.0 follow-up (2026-12-06, evening): heart rate froze Home Assistant at setup

Found when the first real Google Health account was set up on the deployment server.

- **Bug:** Google stores heart rate as often as once a second (~28,800 readings a night). The clients read and parsed
  every reading of the last 16 nights (~460,000) on Home Assistant's event loop, which froze all of Home Assistant
  for 1–2 minutes at setup and after every restart (100% CPU, not answering even locally).
- **Fix:** heart rate is read for the **last 3 nights** only (the plan uses last night's), and parsed in a worker
  thread into **5-minute averages** (`providers/base.py: heart_rate_buckets`). Night average and lowest 5-minute
  value come out the same, and about 100 values a night are kept instead of ~28,800. Same change for Google Fit.
  Daily HRV is still read for 16 nights (it's one value a day).
- **Measured:** on HA's own runtime, 3 nights of per-second heart rate now block the event loop for at most 23 ms
  (was over a minute). After deployment, HA answered in 2–7 ms during a Sleep Climate refresh.
- **Debug logging** in the Google Health client: point counts and field names per data type (no health values).
- **Tests:** 2 new (heart rate only for recent nights; bucketing keeps average and lowest). 108 passed, lint clean.
- **Live check of the filters** (real account): they work. Empty heart rate, HRV and skin temperature came from the
  account's data, not the code: newest HRV 2026-07-27, newest heart rate 2026-11-30, no skin temperature at all.

## 0.7.0 (2026-12-06): choose your sleep data source: Oura, Google Health or Google Fit

**Request** (from [AI-Prompt.txt](AI-Prompt.txt)): make the project work with Google Fit or Google Health, chosen by
the user, instead of only the Oura ring; write a README.md and this changelog; credit the original author.

### What changed for users

- **New first setup step: "Where your nights come from"**, with Oura ring, Google Health (Fitbit, Pixel Watch) or
  Google Fit. Each sleeper (config entry) has its own source, so two sleepers can use different ones.
- **Google sign-in** through Home Assistant's application credentials. A credential whose client ID ends in
  `.apps.googleusercontent.com` is used as a Google sign-in, any other as an Oura one. The setup only offers the
  credentials of the source you picked, and says what to add if there are none.
- **Clear errors:** "your Google account isn't linked to Google Health yet" (Google's `ACCOUNT_NOT_LINKED`), and an
  API that isn't enabled in your Cloud project is reported as such instead of starting an endless re-authentication.
- **Provider-neutral wording** in the setup, settings, card, pop-up, AI note and AI biorhythm ("your sleep data"
  instead of "your Oura data"). The AI-biorhythm consent dialog and the AI's prompt name the actual source.
- **Existing Oura setups are untouched:** entries without a stored source are Oura. The saved 2-year history keeps
  its storage key, so nothing is read again. Unique IDs and entity IDs are unchanged.

### How it works

- New package `custom_components/sleep_climate/providers/`:
  - `base.py`: shared errors (`ProviderAuthError`, `ProviderError`, `AccountNotLinkedError`), one GET helper that
    tells "sign in again" from "API disabled" from "account not linked", and `night_document()`. That function turns
    any source's sleep-stage segments into the **Oura-shaped `sleep` document the engine already reads** (5-minute
    hypnogram string, latency, deep/REM/awake/total durations, efficiency, average and lowest-5-minute heart rate,
    HRV). The planner's tested rules didn't need rewriting.
  - `oura.py`: the original Oura client, moved here unchanged except for the shared error classes.
  - `google_health.py`: Google Health API v4. Sleep via `dataPoints:reconcile` (merges overlapping sources; pages of
    25), filtered on `sleep.interval.civil_end_time`. Stages DEEP/LIGHT/REM/AWAKE map to Oura's 1/2/3/4; classic
    nights (ASLEEP/RESTLESS/AWAKE) are marked unstaged. It also reads heart rate for recent nights (cached per night
    and update time), daily HRV, and skin temperature (`daily-sleep-temperature-derivations`, nightly minus baseline
    = Oura's `temperature_deviation`). The account id comes from `users/me/identity` (`healthUserId`). Local times
    use the UTC offset Google stored with each night.
  - `google_fit.py`: Google Fit REST. Sleep sessions (activity type 72), stages from the merged
    `com.google.sleep.segment` source (1 awake, 2 asleep, 3 out of bed, 4 light, 5 deep, 6 REM), heart rate from the
    merged heart-rate source. Long ranges are read a month at a time. The account id comes from OpenID `userinfo`
    (`sub`). Fit has no skin temperature or HRV, so readiness is empty.
  - `__init__.py`: the provider list, names, scopes, and `client_for()`.
- `engine/planner.py`: a `staged` flag per night. Unstaged nights still count for wake times, latency and late
  waking, but are left out of the deep-sleep rule, the deep-sleep timing, the "enough sleep" wake target, the "best
  wake time" search and the AI hypnograms. Counted as zero deep sleep, they would have fired the "less deep sleep"
  rule wrongly. Oura nights are always staged, so Oura behaviour is unchanged.
- `engine/ai_program.py`: the prompt names the source (new optional `source` argument) and says `None` means "not
  measured".
- `config_flow.py`: provider step (`async_step_user`), a filtered `async_step_pick_implementation`, per-provider
  scopes plus `access_type=offline&prompt=consent` for Google (without these Google gives no refresh token), the
  provider stored in entry data, and re-authentication that keeps the provider.
- `application_credentials.py`: `GoogleImplementation` (Google's authorize/token endpoints) next to the existing
  `OuraImplementation`.
- `const.py`: provider ids, Google endpoints and scopes.
- `manifest.json`: version 0.7.0.

### Decisions and trade-offs

- **Oura was kept** rather than replaced: removing it would break every existing install. "Instead of Oura" is
  delivered as a choice.
- **The Oura HRV-balance / resting-HR score rule is not emulated for Google.** Google has no such scores. Inventing
  one with the same "under 60" threshold would be a rule nobody has validated, so it stays quiet for Google sources.
  The README says so.
- **Google Fit is implemented but flagged.** Google closed new Fit API sign-ups in 2024 and supports the REST API only
  until the end of 2026 (about three weeks after this change). The setup and README steer users to Google Health.
- The original rules were validated on Oura nights. They have **not** been re-validated on Google Health nights;
  that's on the roadmap.

### Not verified against live Google accounts

The Google clients were written from Google's published API reference and tested against recorded-shape responses,
not a live account. Points to watch on a first real sign-in:
- The main-sleep flag: the docs show both `metadata.mainSleep` and `metadata.main`. Both are read, and the longest
  sleep of each day is used either way.
- The filter on `daily-sleep-temperature-derivations` uses the documented `{type}.date` pattern, not yet confirmed
  for that type.
- Google Fit's session paging (`hasMoreData` / `nextPageToken`) is bounded to avoid loops.

### Tests

- New `tests/test_providers.py` (9 tests): night-document conversion, unstaged nights, naps, the planner ignoring
  unstaged nights for the deep-sleep rule, the Google Health client (stages, local times, HRV, heart-rate caching,
  paging, skin temperature, identity, 401 / not-linked / API-disabled errors), and the Google Fit client (staged and
  unstaged sessions, non-sleep sessions ignored, account id).
- New flow tests in `tests/test_init.py`: Google Health end-to-end setup (only the Google credential offered, Google's
  sign-in URL with the right scopes and offline access, entry stores provider and id), Google picked without a Google
  credential, and the not-linked abort.
- Existing tests updated for the new first step, the `staged` history field, and the AI-consent placeholder.
- Result: **106 passed** (was 94) on Home Assistant 2026.10.4 / Python 3.14; `ruff check` clean. The browser (card)
  tests in `tests_frontend/` were not run; only three card strings changed.

### Docs

- `README.md`: credits to the original author at the top and in "Credits and licence"; a new "Sleep data sources"
  section (what each source provides and which rules apply); "Setting up Google Health or Google Fit"; install notes
  for this fork; provider-neutral wording throughout.
- `AI-Changelog.md`: this file.
