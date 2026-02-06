# Resource-Light Adaptive Typing Tutor (Python / Tkinter)

A fast, offline typing coach that adapts to **your** errors and slowdowns.

- **Adaptive practice**: targets weak keys + weak transitions (bigrams/trigrams like `th`, `ing`)
- **Keyboard heatmap**: Combined / Accuracy / Latency / Shift modes
- **Shift-aware**: visualizes Shift misses + recommended left/right Shift load
- **Lesson plans**: home row -> rows -> numbers -> symbols -> mixed, with auto-progression
- **Micro-drills**: one-click weak keys / weak n-grams / numbers / punctuation drills
- **Persistent progress**: SQLite-backed sessions, char stats, n-gram stats, lesson history

## Run
```bash
python caller.py
```

## Configure
Edit `config/app_config.json` (no hardcoding). Key progression knobs:
- Advance after **3 consecutive sessions** in the same lesson with **>= 95% accuracy** (WPM gate optional).

## Repo layout (high level)
- `ui/` Tkinter UI + heatmap
- `utils/` analysis, practice engine, lessons, storage, logging
- `data/` SQLite database (auto-created)
- `logs/` rotated logs per run

## Why it works
Accuracy-first metrics + targeted repetition + immediate visual feedback.
