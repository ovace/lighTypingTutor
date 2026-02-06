# Resource-Light Adaptive Typing Tutor (Python / Tkinter)

A **modular, resource-light, Python-based typing tutor** with a GUI, designed for **deliberate practice** rather than rote drills.

This application adapts to your typing behavior by tracking **per-key accuracy**, **latency**, **bigrams/trigrams**, and **Shift usage**, then progressively generates targeted drills and lesson content to strengthen weak areas.

Built entirely on the **Python standard library** (Tkinter + SQLite), it runs offline and is suitable for long-term daily practice.

---

## Key Features

### 🎯 Adaptive Learning
- Tracks **per-key accuracy and latency**
- Tracks **bigrams & trigrams** (e.g., `th`, `ing`)
- Automatically biases practice text toward **your weakest keys and transitions**
- Supports **numbers and punctuation**, not just letters

### ⌨️ Keyboard Heatmap (Visual Feedback)
- Canvas-based **QWERTY keyboard heatmap**
- Heatmap modes:
  - **Combined** (errors + latency)
  - **Accuracy** (errors only)
  - **Latency** (slow keys)
  - **Shift** (Shift usage & strain)
- Live **session overlay** + long-term historical data

### ⇧ Shift-Aware Analysis
- Detects when Shift **was required**
- Flags **Shift misses** (uppercase/symbol typed without Shift)
- Visualizes **recommended left/right Shift load** to reduce strain

### 📚 Lesson Plans (Progressive)
Structured lessons with automatic gating:
1. Home row (lowercase)
2. Top row
3. Bottom row
4. Numbers
5. Symbols / punctuation
6. Mixed (letters + numbers + punctuation)

Lessons are **auto-advanced** after:
- **3 consecutive sessions**
- **≥ 95% accuracy**
- (Optional WPM threshold supported via config)

### ⚡ One-Click Micro-Drills
Instant drills without breaking flow:
- Weak keys (characters)
- Weak transitions (bigrams/trigrams)
- Numbers drill
- Punctuation drill

### 💾 Persistent Progress
- SQLite-backed storage
- Resume anytime or reset completely
- Tracks:
  - Sessions
  - Character stats
  - N-gram stats
  - Lesson performance

---

## Project Philosophy

- **Accuracy before speed**
- **Feedback drives improvement**
- **Short, focused sessions beat long marathons**
- **Data-guided practice > generic drills**

This tool is meant to behave like a **personal typing coach**, not a game.

---

## Project Structure
TypingTutor/
├── caller.py # Entry point
├── app.py # App composition
├── README.md
│
├── config/
│ └── app_config.json # All configuration (no hardcoding)
│
├── data/
│ └── typing_tutor.db # SQLite database (auto-created)
│
├── logs/
│ └── <app>.log # Rotated logs per run
│
├── ui/
│ ├── main_window.py # Main Tkinter UI
│ └── keyboard_heatmap.py # Canvas-based keyboard heatmap
│
└── utils/
├── analysis.py # Live typing metrics
├── config.py # Typed config loader
├── lesson.py # Lesson definitions & progression
├── logger.py # Logging + rotation
├── ngram.py # Bigram/trigram analysis
├── practice.py # Adaptive prompt + drills
└── storage.py # SQLite persistence


---

## Requirements

- Python **3.10+**
- No third-party libraries required
- Windows, macOS, Linux (Tkinter required)

---

## Running the Application

From the project root:

```bash
python caller.py

On first run:

The SQLite database is created automatically

Logs are initialized in /logs

Lessons start at mixed by default

Configuration

All configuration lives in:

config/app_config.json

Key Settings
"progression": {
  "enabled": true,
  "advance_streak": 3,
  "min_accuracy": 95.0,
  "min_wpm": 0.0
}


advance_streak: number of consecutive sessions required

min_accuracy: accuracy threshold to advance lessons

min_wpm: optional speed gate (0 disables it)

Other configurable areas:

UI font

Update frequency

Drill ratios

Prompt length

Diagnostics / logging verbosity

How Weakness Detection Works
Character-Level

Each expected character records:

Attempts

Errors

Latency (ms)

Weakness score prioritizes errors, then slowness

N-Grams

Tracks overlapping bigrams (2) and trigrams (3)

An n-gram is marked incorrect if any character fails

Latency accumulates across the n-gram window

Shift Analysis

Shift is required for:

Uppercase letters

Shifted symbols (!@#$%^&*()_+{}|:"<>?)

Tracks:

Required Shift presses

Missed Shift presses

Recommended Shift side usage

Heatmap Modes Explained
Mode	Meaning
Combined	Errors + latency (default coaching view)
Accuracy	Pure error rate per key
Latency	Slow keys even if accurate
Shift	Shift strain, imbalance, and misses

Darker keys = more attention needed.

Resetting Progress

Use the Reset Progress button to:

Clear all sessions

Clear character and n-gram stats

Restart lessons from scratch

Intended Usage Pattern

Recommended daily routine:

Start with Adaptive Prompt

Watch the heatmap

Use micro-drills for weak areas

Let lessons advance automatically

Keep sessions short (5–15 minutes)

Extensibility

The project is intentionally modular. Easy extensions include:

Multiple user profiles

Export stats to CSV/XLSX

Keyboard layout variants (DVORAK, COLEMAK)

On-screen finger guides

Per-lesson achievement badges

License

This project is intended for personal and educational use.
You are free to modify and extend it for your own learning.

Final Note

This is not a “typing game.”

It is a practice instrument—designed to make weaknesses visible, measurable, and correctable.

Consistent, mindful use will compound into speed naturally.

