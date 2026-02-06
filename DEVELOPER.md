# Developer README

This document describes the architecture, data model, and extension points for the Resource-Light Adaptive Typing Tutor.

## Design goals
- **Resource-light**: standard library only (Tkinter + SQLite).
- **Modular**: each module has a single responsibility.
- **Deterministic persistence**: SQLite schema is created/migrated via `CREATE TABLE IF NOT EXISTS`.
- **Actionable feedback**: emphasize accuracy and consistency; speed follows.

## Architecture
The codebase is organized into three layers:

### 1) UI (presentation)
- `ui/main_window.py`
  - Owns Tkinter widgets, event binding, and rendering (prompt highlighting, metrics labels).
  - Calls application services for prompt generation and persistence.
- `ui/keyboard_heatmap.py`
  - Canvas-based keyboard heatmap.
  - Renders four modes: `combined`, `accuracy`, `latency`, `shift`.

### 2) Application services (domain orchestration)
- `utils/practice.py`
  - Chooses next prompts using weak-key and weak-n-gram signals, scoped by lesson gates.
  - Generates micro-drills (chars, n-grams, numbers, punctuation).
- `utils/analysis.py`
  - Computes live metrics: WPM, accuracy, elapsed, errors.
  - Produces per-character deltas (attempts/errors/latency).
- `utils/ngram.py`
  - Produces bigram/trigram deltas and scoring functions used by `PracticeEngine`.
- `utils/lesson.py`
  - Defines lesson gates (allowed character sets).
  - Defines `LESSON_ORDER` and `next_lesson_id()` for progression.

### 3) Infrastructure adapters
- `utils/storage.py`
  - SQLite persistence for sessions, char stats, n-grams, and lesson progress.
- `utils/logger.py`
  - Rotating logs per run (archives previous log to `logs/archive/`).
- `utils/config.py`
  - Typed config loader for `config/app_config.json`.

## Event flow
1. UI loads a prompt from `PracticeEngine.next_prompt(lesson_id, custom_text=None)`.
2. User types in the input textbox.
3. On each key release:
   - Input is read; a per-index latency sample is stored.
   - Error mask is updated against the prompt.
   - Shift telemetry is updated (required vs missing; recommended side load).
   - Heatmap session overlay is updated.
4. When typed length reaches prompt length:
   - Metrics + deltas are computed.
   - Persistence is updated (sessions, char stats, n-grams, lesson progress).
   - Progression rule is evaluated (advance streak with accuracy/WPM thresholds).
   - Next prompt is loaded.

## Metrics
### WPM
- Computed from typed character count using configurable word length `typing.wpm_word_len` (default 5):
  - `words = typed_len / wpm_word_len`
  - `wpm = words / minutes_elapsed`

### Accuracy
- Position-based correctness among typed positions.
- Extra typed characters beyond prompt length count as errors.

### Latency
- `per_index_latency_ms[i]` is time between consecutive key releases, attributed to expected `prompt[i]`.

## Weakness scoring
### Character weakness
- Errors dominate; latency breaks ties:
- `score = (error_rate * 10.0) + (avg_latency_seconds * 1.5)`

### N-gram weakness
- Similar, with slightly higher weighting on error rate:
- `score = (error_rate * 12.0) + (avg_latency_seconds * 1.2) + (0.2 if trigram else 0.0)`

An n-gram attempt is counted for each prompt window; it is an error if **any** position in that window is incorrect.

## Shift analysis
Shift is considered required when expected output is:
- Uppercase alpha, or
- One of: `~!@#$%^&*()_+{}|:"<>?`

Telemetry:
- `shift_required`: count of required-shift expected outputs
- `shift_missing`: count where Shift was not held while required
- `shift_left_load` / `shift_right_load`: recommended Shift side load based on which side the base key is on
  - Left-hand key -> use Right Shift (recommended)
  - Right-hand key -> use Left Shift (recommended)

## Persistence model (SQLite)
Database file path: `data/typing_tutor.db` (configurable).

### Tables
#### `sessions`
Stores one row per completed exercise.
- `ts_unix` INTEGER
- `prompt_len` INTEGER
- `typed_len` INTEGER
- `elapsed_ms` INTEGER
- `wpm` REAL
- `accuracy` REAL
- `errors` INTEGER
- `lesson_id` TEXT

#### `char_stats`
Aggregated stats per expected character.
- `ch` TEXT PRIMARY KEY
- `attempts` INTEGER
- `errors` INTEGER
- `total_latency_ms` INTEGER

#### `ngram_stats`
Aggregated stats for 2- and 3-grams.
- `gram` TEXT PRIMARY KEY
- `n` INTEGER (2 or 3)
- `attempts` INTEGER
- `errors` INTEGER
- `total_latency_ms` INTEGER

#### `lesson_progress`
Best-of and attempts per lesson (simple summary table).
- `lesson_id` TEXT PRIMARY KEY
- `best_wpm` REAL
- `best_accuracy` REAL
- `attempts` INTEGER
- `last_ts_unix` INTEGER

## Lesson progression
Configured in `app_config.json` under `progression`:
- `enabled`
- `advance_streak` (default 3)
- `min_accuracy` (default 95.0)
- `min_wpm` (0 disables speed gate)

Implementation: query most recent `N` sessions for the active lesson and require all to satisfy thresholds.

## Extension points
- Add keyboard layouts: replace `_ROWS` in `ui/keyboard_heatmap.py` and update side heuristics.
- Add multi-user profiles: introduce `profile_id` in tables and add a profile selector in UI.
- Add exports: read from SQLite and export to CSV/XLSX (keep as optional dependency if desired).
- Add analytics: session charts (matplotlib optional) without impacting core runtime.

## Dev tips
- Turn on diagnostics logging via `config/app_config.json`:
  - `"diagnostics": true`
- Logs rotate per run into `logs/archive/`.
