
# Mystery Port

An interactive maritime mystery game powered by discrete mathematics,
logical deduction and constraint-solving algorithms.

Developed as a group project for CSC510 — Discrete Structures
at Universiti Teknologi MARA (UiTM).

## Live Demo

Play the game here:

https://hafeezdev11.pythonanywhere.com

## Overview

Mystery Port challenges players to investigate five mysterious ships
anchored at a harbour. Using 17 clues, players must determine the
country of origin, departure time, cargo, chimney colour and
destination of each ship.

The objective is to complete the deduction board and answer two
final questions using logical reasoning.

## Features

- Interactive deduction board
- Visual ship representations
- Evidence and clue checklist
- Intelligent hint system
- Investigation timer and scoring system
- Undo and redo functionality
- Automatic progress saving
- Congratulations screen
- Shared online leaderboard
- Investigation history
- Background music and sound effects
- Responsive desktop and mobile interface
- Automatic puzzle solver
- Algorithm performance comparison

## Solving Algorithms

The project implements three approaches to solving the logic puzzle.

| Algorithm | Approach |
|-----------|----------|
| Brute Force | Exhaustive search with configurable search limits |
| Backtracking | Rejects invalid partial assignments during search |
| Constraint Satisfaction Problem (CSP) | Uses constraint propagation and domain reduction |

Backtracking and CSP successfully identify the same unique solution.

## Technologies

| Technology | Purpose |
|------------|---------|
| Python | Puzzle logic and solving algorithms |
| Flask | Web application and backend |
| HTML | Application structure |
| CSS | Interface design and responsive layout |
| JavaScript | Gameplay and user interactions |
| SQLite | Persistent online leaderboard |
| PythonAnywhere | Cloud hosting |
| GitHub | Version control |

## Getting Started

### Requirements

- Python 3.12
- Git

### Installation

Clone the repository:

```bash
git clone https://github.com/HafeezDev11/mystery-port.git
cd mystery-port
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate the environment on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

Or on Linux and macOS:

```bash
source .venv/bin/activate
```

Install Flask:

```bash
python -m pip install Flask==3.1.2
```

Run the application:

```bash
python -m flask --app app run
```

Open http://127.0.0.1:5000 in your browser.

## Puzzle Validation

Run the following command to verify puzzle consistency
and solution uniqueness:

```bash
python validate_puzzle.py
```

## Testing

The project passed 66 automated tests in the local development
environment, covering puzzle validation, solver behaviour,
gameplay, scoring, hints, leaderboard persistence and
browser interactions.

The hosted application was also manually tested for gameplay,
mobile access, shared rankings and database persistence.

## Known Limitations

- Audio playback may experience latency on the hosted version.
- The free hosting environment has limited server resources.
- Leaderboard names are display identities rather than
  authenticated user accounts.

## Academic Information

- Institution: Universiti Teknologi MARA (UiTM)
- Programme: Bachelor of Computer Science (Hons.)
- Course: CSC510 — Discrete Structures
- Project: Mystery Port

## Contributors

Developed collaboratively as an academic group project.

## Project Status

Development completed and deployed.

Academic documentation and presentation preparation are in progress.
