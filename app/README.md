# vim-trainer app

Vite + TypeScript, no framework. CodeMirror 6 + `@replit/codemirror-vim`.
The repo-level `Makefile` wraps all of this (`make setup`, `make dev`, `make test`, `make e2e`).

```
cd app
npm ci
PLAYWRIGHT_BROWSERS_PATH=0 npx playwright install chromium   # once; add firefox webkit for --all
npm run dev            # http://localhost:5173/
npm test               # node --test: grading, the build/ contract, the TS model mirror
                       #   (needs ../build from `make content` and ../model/.cache/vectors from `make vectors`;
                       #    `make test-app` from the repo root runs both first)
npm run typecheck
npm run e2e            # Playwright on the bundled sample (forces /build/ to 404); `-- --all` for Firefox + WebKit
npm run e2e:session    # Playwright on the real ../build: placement + a 15-exercise session, export/import
npm run e2e:editor     # Playwright: editor key sequences checked against nvim (`.` repeats, block insert, <Tab>)
npm run emulator       # replay every par in the browser; `-- --alternates`, `-- --write`
npm run build          # typecheck + dist/ (copies ../build in)
```

Content: the app fetches `build/index.json` and `build/exercises/<lang>/<skill>/<id-leaf>.json`
from the repo's `build/` (served at `/build/` by `vite.config.ts`). If it is missing it falls back
to `public/build-sample/` (3 hand-written Python exercises) and logs a console warning.

Model: `src/model/model.ts` (TypeScript mirror of `model/vimtrainer_model`, tested against the shared
vectors that `make vectors` generates into `model/.cache/vectors/`), imported through `src/modelApi.ts`. The skill graph `src/model/skill-graph.json`
is bundled; `src/graph.ts` applies the editor profile and disables skills that have no exercises
in the current language, so the model only rotates through drillable skills (a TODO in `graph.ts`).

Emulator: `src/vimfixes.ts` patches the places where codemirror-vim differs from `nvim --clean`
(numbered fixes in its header: exclusive and linewise ranges, a failing motion aborting its
operator, `>`/`<` on empty lines, cursor placement after `y`/`g~`/`p`, `J`, counts, `:m` / `:t` /
`:copy`, case-sensitive search, block objects, `\r` and the cursor after `:s`). It reaches codemirror-vim's private motion,
operator and action tables through `grabTable()` and wraps entries. `src/vimfixes-macros-indent.ts`
(installed by `installVimFixes()`) handles macros and `:normal` (a failing command aborts them,
with a recursion guard), Python/C++/JavaScript/TypeScript/Go/Rust/Lua/Bash auto-indent, Insert-mode `<C-w>`, `:j` and ex errors. Pure
helpers are unit-tested in `src/vimfixes.test.ts`. `e2e/editor.mjs` types the key sequences in
`e2e/cases/*.json` and compares the result with Neovim's. The cases are inputs only: a buffer, a
start cursor and keys. Before the browser starts, the harness runs `uv run vimtrainer-content
expect` in `content/` once (about 3 s), which replays every case in headless Neovim. So
`npm run e2e:editor` needs `nvim` and `uv` on PATH, as `make content` does. A case may carry
`oracle: "typed"` (replay as typed keys, so a failing motion aborts a macro), `skip: ["cursor"]`
with a `why` (an open divergence), or `xfailIn: ["firefox"]` (an engine-specific failure that
is reported but not counted).
`e2e/emulator.mjs` + `emulator-check.html` replay every par in the browser;
`make content` runs it with `--write`, which sets `emulator.web` and drops browser mismatches from the index.

Keys: in the editor every key goes to Vim, except `F1` (hint). `Esc Esc` in normal mode gives up.
On the result strip: `space` next, `r` retry, `?` hints, `!` flag, `q` end session,
`s` stats, `,` settings. Stats (`src/stats/`): `tab` / `1` `2` `3` skills grid / progress / sessions,
`h` `j` `k` `l` move, `enter` history chart, `f` drill this next, `t` test out of the selected skill, `Esc` back. Straight after placement
`enter` starts the session. Browser Back and Forward move between the same views (see Reading note: routing). `stats-demo.html` renders the view on a simulated learner (`npm run e2e:stats`).

State lives in `localStorage["vim-trainer.v1"]`; export/import JSON in settings.

## Reading note: skill test and levels

A skill test lets a player master a skill in one sitting (model decision 20). It starts from
`t` on a stats tile, or from `t` on the result strip once the last three counted attempts
of the skill were right within 1.25x par (`testOffer`, `CLEAN_RUN`). The code path in `src/main.ts`:

1. `startSkillTest(skill)` sets `skillTest = { skill, id, lang }`, where `id` is the start time.
2. `nextExercise` serves the skill with role `"test"` and no warm-up. `pickTestExercise` prefers
   exercises the log has never seen.
3. `revealMidHint` and the `r` key do nothing in a test, so no attempt is hinted or retried.
4. `finish` writes `record.test = skillTest.id` and calls `M.applyAttempt`. The model masters
   the skill on the attempt that completes a passed test.
5. `testProgress` words the strip ("test 2 of 5: 1 right. No misses left to spare.") and
   `finish` clears `skillTest` when the test is over, so the next exercise is practice again.

`skillTest` is kept in memory only. A reload, `q` or a language change ends the test, and
the attempts it logged stay as practice.

Levels (`src/stats/levels.ts`) are names over what the model already stores, so nothing new is saved:

| level | when |
|---|---|
| untested | no attempts in this language |
| learning | in practice, confidence below 0.5 |
| practiced | in practice, confidence 0.5 or more |
| solid | mastered, 0 or 1 reviews passed (next review in 1 or 2 days) |
| fluent | 2 or 3 reviews passed (4 or 8 days) |
| automatic | 4 or 5 reviews passed (16 or 32 days) |
| second nature | 6 or more reviews passed (60 days) |

The stats tile's pill shows the level, and the history card adds what it means ("reviewed every 4 days").

## Reading guide: the flag code path

A walk through one feature, top to bottom, for reading the TypeScript. Pressing `!` on the
result strip flags the attempt and opens a prefilled GitHub issue. The functions run in this order:

1. `onKey(e)` in `src/main.ts`. The single `keydown` listener for the whole page. In the
   `"practice"` view with `cur.phase === "result"`, the key `!` calls `openFlagPicker()`. While
   the picker is open, the same branch sends `1`-`4` to `pickFlagReason`, `Tab` to the note
   field, `Enter` to `confirmFlag` and `Esc` to `closeFlagPicker`, and swallows every other key.
2. `openFlagPicker()` sets `cur.flagging = true` and calls `renderResult()`. `renderResult`
   puts `flagPickerHtml()` where the key legend was, then `wireFlagPicker()` adds the click
   handlers and the note field's `Enter` handler. `onKey` ignores keys aimed at an `<input>`,
   so the note field needs its own handler.
3. `pickFlagReason(reason)` stores the reason in `cur.flagReason` and marks it in the DOM.
   Focus stays on the strip, so another digit changes the reason; `Tab`, or a click on the note
   field, moves into it.
4. `confirmFlag()` builds `{reason, note}` and finds the logged copy of the attempt by
   exercise id and time `t`. A practice attempt is in `saved.model.log`. A first placement
   attempt waits in `placement.records` until placement ends. Warm-ups and placement
   retries are not logged, so for them only the issue form opens. It sets `flag` on the
   logged copy and calls `persist()`.
5. `persist()` in `src/main.ts` calls `save()` in `src/storage.ts`, which writes `saved` to
   localStorage as JSON. The flag is a field on the attempt record (`AttemptRecord.flag` in
   `src/model/model.ts`), so export carries it with no schema change.
6. `issueUrl(report)` in `src/feedback.ts` returns the new-issue URL. The title and body
   are URL-encoded and the encoded body is capped at 6000 characters. `confirmFlag` passes
   it to `window.open`, then `closeFlagPicker()` redraws the strip as flagged, with a link
   to the form (and "popup blocked" when `window.open` returned null).

## Reading note: small functions added for the QA fixes

- `renderNav()` in `src/main.ts` hides the header link for the page you are on and shows
  the `s` / `,` key only on screens where `onKey` handles it.
- `importAskHtml(next)` / `answerImport(yes)` in `src/main.ts`: an import file is checked by
  `parseImport`, held in `pendingImport`, and saved only after `y` (or the button); `n`
  drops it.
- `flashSettingsMsg(text)` in `src/main.ts` shows a settings message that fades out, used
  for the export confirmation; `exportJson()` in `src/storage.ts` returns the file name.
- `clearPendingInput(view)` in `src/editor.ts` gives each exercise an empty codemirror-vim
  input state, so no count or operator carries over.
- `neutralFoundMessage(cm)` in `src/vimfixes.ts` recolours codemirror-vim's red
  "Found N matches" message after `:s` to the muted colour.

## Reading note: placement per language

`saved.placementDone` is a map such as `{python: true, cpp: true}`, one entry per
language whose placement ran or was skipped. `load()` and `parseImport()` in
`src/storage.ts` call `normalize()`, which turns an old save's `true` into
`{<saved language>: true}`.

- `placed(lang = S().lang)` in `src/main.ts` answers "has this language been placed?".
  `lang = S().lang` is a default parameter, as in Python: `placed()` asks about the
  current language. `boot()`, `goBack()`, the header and the stats page call it.
- `placementQueue()` picks up to 12 `{skill, id}` pairs. `masteredElsewhere(lang)` lists
  the skills that are mastered or due for review in another language, and the queue
  skips them. On a first visit that set is empty and the queue is one skill per tier 1–9,
  then three more from tiers 3–4. For a second language it keeps one per tier and fills
  the rest by the new language's `langWeights`, highest first.
- `startPlacement()` stores the language in `placement.lang`; `finishPlacement()` sets
  `saved.placementDone[placement.lang]`, or the current language when `x` skipped it.
- `onLangChange()` puts a message in settings for a language with no placement yet;
  `Esc` then goes through `goBack()` to `#practice`, whose guard opens the placement intro.
  A placement still running is finished first by `closePlacement()` with the samples it
  has, so the new language starts its own intro and counter.
- `persist()` copies the running `placement` into `saved.placement`, so a reload resumes
  at the same exercise with the records kept. `finish()` sets a placement record's `ok`
  with `placementPass(ok, keys, par)` from `src/grading.ts`: a correct answer over
  `max(2 * par, par + 6)` keys is logged as not passed.

## Reading note: routing

`location.hash` decides the view: `#practice` (the default), `#stats`, `#settings`,
`#placement` and `#placement-intro`. Three functions in `src/main.ts` change it:

- `navigate(route)` is for a key or link the player used (`s`, `,`, the header links). It
  pushes a history entry, so browser Back returns to the previous view.
- `redirect(route)` is for internal hops (end of placement, a guard). It replaces the
  current entry, so Back never lands on it.
- `render()` draws the view for the current hash. It runs after both, and on `hashchange`
  (Back, Forward, an edited URL). Its guards make every hash safe to load directly:
  `#practice` while a placement runs goes to `#placement`, `#placement-intro` for a placed
  language goes to `#practice`, and on a first visit everything except `#settings` shows
  the setup questions.

`Esc` on stats or settings calls `goBack()`: `history.back()` when the app pushed the
current entry (so `Esc` and Back agree), otherwise `redirect("practice")`.

## Reading note: JavaScript and TypeScript indent

- Neovim indents the two languages with different scripts, so `src/vimfixes-macros-indent.ts`
  has two ports. `jsIndent` follows `indent/javascript.vim`: it starts from the enclosing
  `(` `[` `{` and adds levels for a switch body, a trailing operator or `=>`, and an unbraced
  `if (...)` body. `tsIndent` follows `indent/typescript.vim`, which looks at the previous
  code line instead. So after `case 1:` / `f();` the next line is at 8 in JavaScript but 4
  in TypeScript. That is Neovim's behaviour, and `e2e/cases/js-indent.json` checks both.
- `maskCode` treats JavaScript template literals as strings that span lines. It leaves
  TypeScript ones as code, because Neovim's TypeScript indent does not see them as strings.
- On a new `//` line, JavaScript and TypeScript put the comment leader at the indent their
  indentexpr gives (`newLineIndent`). C++ keeps the leader under the comment above.
- The `typescript` indent keys have no `:` or `#`, so typing them never re-indents
  (`typeElectric`).
- `usableLang` in `src/main.ts`: a saved or imported language that build/ has no exercises
  for falls back to Python. Without it, the placement intro would offer zero
  exercises.

## Reading note: Go, Rust and Lua indent

- The Neovim oracle runs without syntax highlighting. `indent/lua.vim` and `indent/rust.vim`
  ask the syntax groups whether a word sits in a string or comment, so in the oracle that
  test always says no. `goIndent` and `luaIndent` therefore read the raw lines: a `{` at the
  end of a string or comment still indents, as `e2e/cases/go-rust-lua-indent.json` shows.
- `rustIndent` ports the few cases `GetRustIndent` handles itself, such as a `}` alone on a
  line, match arms and fields after a trailing comma, and a `.method()` chain. Everything else
  goes to cindent. The port is `cppIndent(lines, n, "rust")`, with rust's `cinoptions`
  `(s,m1,j1`: an open `(` indents one level and `)` lines up with the line of its `(`.
- Lua's `end`, `until` and `else` re-indent when their last letter is typed (`0=end`,
  `0=until`, `e` in `indentkeys`), so `e`, `d` and `l` are Insert-mode keys
  (`MAYBE_ELECTRIC_KEYS`). They are recorded for `.` as a key only when they re-indent and
  as plain text otherwise, so a plain `e` stays text in `.` and in the `".` register.
- Go's `formatoptions` (`cqj`) have no `r` or `o`, so a new line after `//` gets no comment
  leader. Lua continues `--` only when it starts the line; rust, like C++, also continues a
  trailing `//` comment, because Neovim does that only when `cindent` is set.

## Reading note: Bash indent

- The editor uses CodeMirror's legacy `shell` mode for Bash. That mode reports its name as
  `shell`, so `langOf` in `src/vimfixes-macros-indent.ts` maps it to `bash`, the name the
  exercises use.
- Neovim indents the `bash` filetype with `indent/sh.vim` (`GetShIndent`). `shIndent` is a
  port of it. The previous non-blank line decides first: one level in after `{`, `(`, a line
  starting with `if`, `then`, `do`, `else`, `for`, `while` or `case`, a case label, or the
  first line of a command continued with `\`, `|`, `&&` or `||`. Then the line itself: `fi`
  goes under its `if`, `then` / `do` / `else` / `done` go one level out, and a lone `}` goes
  under its `{`.
- The oracle runs without syntax highlighting, so `sh.vim` cannot tell a string or a comment
  from code. A `{` at the end of a string still indents the next line, and the port does the
  same.
- Some results look odd and are Neovim's: after a `}` on its own line the next line goes one
  level out again, so the line after a nested function lands in column 0. The port follows
  Neovim, and `e2e/cases/bash-indent.json` has that case.
- `sh.vim` re-indents a line when a keyword is completed at its start: `then`, `do`, `else`,
  `elif`, `fi`, `esac`, `done`, `;;`. `WORD_KEYS.bash` lists them. It also lists `fin`,
  `fil`, `fip`, `fir` and `fix`: typing `find` first reads as `fi` and moves the line out, and
  the next letter moves it back. Their last letters are Insert-mode keys
  (`MAYBE_ELECTRIC_KEYS`), recorded as a key only when they re-indent.
- Any `)` re-indents its line, not only one typed first on the line.
- A new line after a comment line starts with `# `. The `#` must be followed by a blank, so
  a `#!` line is not continued.
- Known gap: `%` in Bash. codemirror-vim skips a bracket that the highlighter marks as part
  of a string, and the legacy shell mode marks some `${name[@]}` brackets and some function
  bodies differently from the way Neovim pairs them. Five `%` drills fail the browser
  replay for that reason and are not served.

## Reading note: register drills

An exercise may preload registers (`start.registers`) and may grade them
(`expect.registers`); `src/types.ts` documents both. The path through the code:

- `mountEditor` in `src/editor.ts` resets Vim's global state, then `loadRegisters` fills
  the registers. A text that ends in a newline is loaded linewise, so `p` puts it on its
  own line.
- `attachRecorder` in `src/recorder.ts` is told which registers the exercise grades. Its
  `snapshot()` then carries their text in `snap.registers` (`readRegisters`).
- The recorder reports a finished command when the buffer or the cursor changed. A yank
  changes neither, so it also compares the graded registers with what they held last time
  (`registersKey`). Without that, a drill that ends on `"Ayy` would never be graded.
- `checkPass` in `src/grading.ts` returns false until `registersMatch` holds. `main.ts`
  uses `registerNames` to name the graded registers under the task, and shows a note when
  the buffer is right and a register is not.
- `e2e/editor.mjs` types a collect drill in the browser and checks that the final yank
  passes it, and that `"ayy` in place of `"Ayy` does not.

## Reading note: line breaks in `:s`

The split drill types `:s/, /,\r    /g`. In Vim a `\r` in the replacement breaks the line.
codemirror-vim inserted a carriage return character and left the line whole. The fix is in
`substituteNeedsPattern` in `src/vimfixes.ts`, the wrapper around the `:s` command:

- `breakLinesInReplacement(arg)` walks the argument (`/pattern/replacement/flags`) and turns
  each `\r` in the replacement into a real newline. It reads a backslash together with the
  character after it, so `\\r` (an escaped backslash, then an `r`) is left alone, and so is
  a `\r` in the pattern. It is a pure function, tested in `src/vimfixes.test.ts`.
- After the command the wrapper puts the cursor on the first non-blank of the last
  substituted line, as Vim does. codemirror-vim left it at the start of the last match,
  which is one line too high once the replacement has broken the line.
- `e2e/cases/editor.json` has three cases that type such a substitution in the browser and
  compare lines and cursor with Neovim.

## Reading note: errors and version

There is no telemetry. `window` `error` and `unhandledrejection` handlers in `src/main.ts`
call `recordError()`, which keeps the last 20 as `saved.errors` (`pushError` in
`src/storage.ts`): time, version, route, message and the first 5 stack lines. Export
writes them, the "!" issue body lists the newest three while they fit under the URL cap,
and the footer says "something broke" once. `VERSION` in `src/feedback.ts` is
`__APP_VERSION__`, which `vite.config.ts` defines as `package.json` "version" plus the
short commit sha; settings shows it at the bottom.

What each file is for:

- `src/main.ts`: screens, the practice loop, the result strip and the key handler. `finish()`
  builds the attempt record, including `seq` (the keys typed, from `replayKeys`) and `beatPar`.
- `src/feedback.ts`: the issue URL. `REPO` is the one place that names the GitHub repo.
- `src/grading.ts`: pure functions. Key tokens, pass checks and the efficiency `band()`
  (`"beat"` when keys < par). `placementPass()` is the placement key cap (a pass needs keys <= max(2 × par, par + 6));
  `unrecoverable()` gives the reason for the "not quite — u to undo" nudge, or null. `displayKeys` is what the strip shows; `replayKeys` is the
  same string with a `jk` escape written as `<Esc>`, so Neovim can replay the logged `seq`.
- `src/storage.ts`: localStorage load/save and JSON export/import.
- `src/model/model.ts`: the adaptive model (TypeScript mirror of the Python model). It
  ignores `seq`, `beatPar` and `flag`.
- `src/dom.ts`: `$` (querySelector) and HTML-escaping helpers.
