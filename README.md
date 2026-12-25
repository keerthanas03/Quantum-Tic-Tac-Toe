# Quantum Tic-Tac-Toe — Quantum Gaming, Simulation & Learning Platform

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Qiskit](https://img.shields.io/badge/Qiskit-2.x-6929C4?logo=qiskit&logoColor=white)](https://www.ibm.com/quantum/qiskit)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-v4-06B6D4?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![SQLite](https://img.shields.io/badge/SQLite-WAL_Persistence-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)

A full-stack **Quantum Tic-Tac-Toe**, **Interactive Quantum Computing Lab**, **Experiment Studio**, **Beginner Learning Platform**, and **Persistent Analytics Dashboard** built on **Qiskit v2.x** (`StatevectorSampler`, `Statevector`, `DensityMatrix`, `QuantumCircuit`), **NetworkX**, **FastAPI**, **React 19**, and **Tailwind CSS v4** with a light ocean-blue glassmorphic UI.

---

## Table of Contents

- [Core Features](#core-features)
- [System Architecture](#system-architecture)
- [Security & Engineering Guarantees](#security--engineering-guarantees)
- [Project Structure](#project-structure)
- [Quick Start (Installation & Execution)](#quick-start-installation--execution)
- [API Reference](#api-reference)
- [Testing & Quality Verification](#testing--quality-verification)

---

## Core Features

### 1. Gameplay & AI
- **Quantum Tic-Tac-Toe Engine (`quantum_engine.py`)**: 18-qubit Qiskit quantum circuits (`H` + `CX`), spooky superposition moves across two cells (`X₁`, `O₂`), live NetworkX entanglement graph, 2-cycle & general `cycle_basis` loop detection, `StatevectorSampler` (`shots=1`) measurement collapse, recursive tree cascade resolution, and classical win/draw checks.
- **Classical vs. Quantum Modes (`classical_engine.py`)**: Side-by-side comparison mode switching between deterministic Classical 3×3 rules and Quantum superposition gameplay.
- **Multi-Tier Explainable AI (`quantum_ai.py`, `strategy_evaluator.py`)**:
  - **Classical AI**: Optimal Minimax solver.
  - **Quantum AI**: **Beginner**, **Intermediate** (1-ply Expectimax over collapse branches), and **Advanced** (Expectimax + seeded Monte Carlo quantum rollouts) operating strictly on observable public board/graph state with move explanations and latency guardrails.
- **Private 2-Player WebSocket Rooms (`room_manager.py`, `websocket_manager.py`)**: Room codes, per-player secret tokens, out-of-turn/stale-move enforcement, real-time presence/reconnection synchronization, and mutual rematch voting.

### 2. Non-Mutating Quantum Simulation Lab
- **Quantum State Inspector (`state_inspector.py`)**: Exact complex amplitudes, probabilities, purity $\mathrm{Tr}(\rho^2)$, MSB-first statevectors, and partial-trace reduced density matrices.
- **Interactive 3D Bloch Sphere (`bloch_sphere.py`)**: Per-qubit Bloch vectors $(\langle X \rangle, \langle Y \rangle, \langle Z \rangle)$ from reduced density matrices plus animated single-qubit `H` / `X` / `Y` / `Z` gate demonstrations.
- **Step-by-Step Circuit Explorer (`circuit_executor.py`)**: Play/pause gate timeline showing before-and-after quantum states at every gate and measurement boundary.
- **Measurement Probability Simulator**: Multi-shot `Z` / `X` / `Y` basis sampling comparing exact theoretical probabilities with finite-shot convergence.
- **Quantum Noise Laboratory (`noise_simulator.py`)**: Ideal vs. noisy Kraus-channel density matrix simulation (`bit_flip`, `phase_flip`, `depolarizing`, `amplitude_damping`, `phase_damping`) with state fidelity and purity-drop metrics.

### 3. Replay, Experiment Studio, Learning & Analytics
- **Game Replay & Quantum Timeline (`replay_service.py`)**: Immutable ordered event snapshots (`move_selection`, `player_turn`, `gate_operation`, `entanglement_change`, `cycle_detection`, `measurement`, `collapse_result`, `game_win`, `game_draw`) supporting forward/backward timeline scrubbing without reconstructing past quantum states from the final board.
- **Quantum Experiment Studio (`experiment_studio.py`)**: Isolated 1–8 qubit sandbox (`H`, `X`, `Y`, `Z`, `S`, `T`, `CX`, custom initial kets, measurement bases, noise channels, run history, and multi-experiment fidelity/TVD comparison).
- **Interactive Beginner Learning Mode (`learning_mode.py`)**: 10 guided modules (Introduction to Qubits, Classical Bit vs. Qubit, Superposition, Hadamard Gate, Entanglement, CNOT Gate, Measurement, Wavefunction Collapse, Quantum Noise, Quantum Circuits) with real Qiskit hands-on widgets and graded knowledge-check quizzes.
- **Analytics Dashboard & Experiment Reports (`analytics_service.py`)**: SQLite WAL persistence keyed by isolated `player_id` (`X-Player-Id`), incomplete-game exclusion, date-range filtering, structured Qiskit reports (probabilities, Bloch vectors, conclusions), and downloadable **CSV** and **multi-page vector PDF (`%PDF-1.4`)** exports.

---

## System Architecture

```mermaid
flowchart TB
    FE["React 19 + Vite 8 + Tailwind CSS v4 (frontend/src)"]
    API["FastAPI REST + WebSocket API (main.py & backend/routers/*)"]

    subgraph Core["Gameplay & Multi-Session Layer"]
        GM["GameManager & GameSession (backend/game_manager.py)"]
        QE["QuantumTicTacToeEngine (quantum_engine.py)"]
        CE["ClassicalTicTacToeEngine (classical_engine.py)"]
        AI["QuantumAI & StrategyEvaluator (quantum_ai.py, strategy_evaluator.py)"]
        RM["RoomManager & WebSocketManager (room_manager.py, websocket_manager.py)"]
    end

    subgraph Lab["Non-Mutating Simulation & Education Layer"]
        CS["circuit_service.py / circuit_executor.py"]
        SI["state_inspector.py / bloch_sphere.py"]
        NS["noise_simulator.py"]
        ES["ExperimentStudioService (experiment_studio.py)"]
        LM["LearningModeService (learning_mode.py)"]
    end

    subgraph Persistence["Replay & Persistent Storage"]
        RS["ReplayService (replay_service.py)"]
        AS["AnalyticsService (analytics_service.py -> SQLite WAL)"]
    end

    FE -- "HTTP/JSON (X-Player-Id) & WebSocket" --> API
    API --> GM & RM & ES & LM & RS & AS
    GM --> QE & CE & AI & CS & SI & NS & RS & AS
    RM --> GM & RS & AS
    ES --> SI & NS & AS
```

### Security & Engineering Guarantees
- **Session & Simulation Isolation**: Each `/games/{game_id}` session owns an independent engine and lock; Quantum Lab, Experiment Studio, and Learning Mode clone or construct standalone circuits and never mutate live gameplay state.
- **No Arbitrary Code Execution**: Experiment Studio validates circuits strictly against declarative allowlists for gates, initial basis states, measurement bases, qubit bounds (`1–8`), and noise parameters.
- **Multiplayer Integrity**: Private room tokens use `secrets.compare_digest`, while WebSocket frames discard any client-supplied `winner`, `current_player`, or `classical_marks` overrides.
- **SQLite & Input Safety**: `player_id` values are regex-validated (`^[A-Za-z0-9_.:@-]+$`, max 64 chars), SQL statements are parameterized, and `APP_ENV=production` strips wildcard (`*`) CORS origins.

---

## Project Structure

```text
.
├── main.py                        # FastAPI app factory & router wiring
├── requirements.txt               # Backend Python dependencies
├── TECHNICAL_AUDIT.md             # Baseline architectural audit record
├── quantum_engine.py              # Quantum Tic-Tac-Toe Qiskit/NetworkX engine
├── classical_engine.py            # Classical 3x3 engine + Minimax AI
├── quantum_ai.py                  # Multi-tier Quantum AI (Beginner/Intermediate/Advanced)
├── strategy_evaluator.py          # Public-snapshot heuristic & branch evaluator
├── state_inspector.py             # Qiskit Statevector & DensityMatrix serialization
├── bloch_sphere.py                # Reduced Bloch sphere calculations & gate demos
├── circuit_executor.py            # Gate-by-gate timeline & state diff inspector
├── noise_simulator.py             # Kraus quantum noise channels
├── replay_service.py              # Immutable historical replay timelines
├── experiment_studio.py           # Isolated Quantum Experiment Studio backend
├── learning_mode.py               # 10 beginner quantum modules & quizzes
├── analytics_service.py           # SQLite persistence + PDF 1.4 & CSV report builder
├── room_manager.py                # Private 2-player rooms & rematch logic
├── websocket_manager.py           # Thread/loop-safe WebSocket room broadcaster
├── backend/
│   ├── config.py                  # Environment configuration (APP_ENV, CORS, DB path)
│   ├── game_manager.py            # Thread-safe GameManager & GameSession facade
│   ├── circuit_service.py         # Qiskit circuit builder & sampling utilities
│   ├── schemas.py                 # Pydantic v2 API schemas
│   └── routers/                   # Modular FastAPI routers (sessions, rooms, experiments, learning, analytics, legacy, health)
├── frontend/
│   ├── package.json
│   └── src/
│       ├── api.js                 # REST & WebSocket client with X-Player-Id injection
│       ├── App.jsx                # 11-view glassmorphic shell
│       └── components/            # Board, Graph, Inspector, Bloch, Simulator, Noise Lab, Multiplayer, Replay, Studio, Learning, Analytics & Reports
└── test_*.py                      # 14 automated unit, WebSocket, isolation, and performance test suites (64 tests)
```

---

## Quick Start (Installation & Execution)

### Prerequisites
- **Python 3.10+** (verified on Python 3.12)
- **Node.js 18+** and **npm**

### 1. Start the Backend (`FastAPI` + `Qiskit` + `SQLite`)

```bash
# Create and activate a virtual environment (recommended)
python -m venv .venv

# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Launch the API server on http://localhost:8000
uvicorn main:app --reload --port 8000
```

Verify health and interactive docs:
- Health endpoint: `http://localhost:8000/health`
- Swagger UI / OpenAPI: `http://localhost:8000/docs`

#### Environment Variables (Optional)

| Variable | Default | Description |
| --- | --- | --- |
| `APP_ENV` | `development` | Set to `production` to disable dev localhost defaults and strip wildcard `*` CORS origins. |
| `CORS_ORIGINS` | local Vite/React origins | Comma-separated list of allowed frontend origins. |
| `ANALYTICS_DB_PATH` | `data/analytics.db` | Path to the SQLite WAL database file. |

### 2. Start the Frontend (`React 19` + `Vite 8` + `Tailwind CSS v4`)

```bash
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (typically `http://localhost:5173`). Configure `VITE_API_URL` in `frontend/.env` if deploying the API on a different host/port.

---

## API Reference

All player-isolated Analytics and Experiment Studio endpoints accept the optional `X-Player-Id` header (or `player_id` query parameter), defaulting to `"default"`.

### Game Sessions & Quantum Lab (`/games`)

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Service health status, environment, active session count |
| `POST` | `/games` | Create isolated session (`mode`, `opponent`, `difficulty`, `ai_seed`, optional `game_id`) |
| `GET` | `/games` | List active sessions |
| `GET` | `/games/{game_id}` | Retrieve full session state |
| `POST` | `/games/{game_id}/move` | Make classical (`{ "cell": 0..8 }`) or quantum (`{ "cell_a": 0..8, "cell_b": 0..8 }`) move |
| `POST` | `/games/{game_id}/reset` | Reset session for a new round (preserves prior round in analytics DB) |
| `DELETE` | `/games/{game_id}` | Delete a session |
| `GET` | `/games/{game_id}/circuit` | Qiskit circuit diagram & qubit/gate metadata |
| `GET` | `/games/{game_id}/quantum-state` | Complex statevector or partial-trace density matrix (`?qubits=0,1`) |
| `GET` | `/games/{game_id}/bloch-sphere` | Single-qubit Bloch vector and purity (`?qubit=0`) |
| `POST` | `/games/{game_id}/bloch-sphere/gate-demo` | Non-mutating `H`/`X`/`Y`/`Z` Bloch animation |
| `GET` | `/games/{game_id}/circuit-execution` | Gate-by-gate execution timeline |
| `GET` | `/games/{game_id}/circuit-execution/step/{step}` | Before/after quantum state inspection for step `step` |
| `POST` | `/games/{game_id}/simulate-measurement` | Repeated-shot sampling (`shots`, `basis`: `Z\|X\|Y`, `qubits`) |
| `POST` | `/games/{game_id}/simulate-noise` | Ideal vs. noisy Kraus-channel experiment |

### Replay & Multiplayer (`/replays`, `/rooms`, `/ws/rooms`)

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/replays` | List all recorded replay timelines |
| `GET` | `/games/{game_id}/replay` | Full immutable replay timeline |
| `GET` | `/games/{game_id}/replay/start` | Replay starting from event index `0` |
| `GET` | `/games/{game_id}/replay/events/{event_index}` | Single historical event with preserved Qiskit state snapshot |
| `POST` | `/rooms` | Create private room (`room_code`, `player_symbol: "X"`, `player_token`) |
| `POST` | `/rooms/{room_code}/join` | Join room as `"O"` and obtain secret token |
| `GET` | `/rooms/{room_code}` | Fetch authenticated room snapshot (`X-Player-Token`) |
| `POST` | `/rooms/{room_code}/rematch` | Vote for mutual rematch reset |
| `WS` | `/ws/rooms/{room_code}?token=...` | Live synchronized gameplay (`ping`, `move`, `rematch`) |

### Experiment Studio, Learning Mode & Analytics (`/experiments`, `/learning`, `/analytics`)

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/experiments/metadata` | Supported gates, initial kets, measurement bases, noise channels |
| `POST` | `/experiments/preview` | Validate and render circuit preview |
| `POST` | `/experiments/run` | Execute ad-hoc circuit without saving |
| `GET` / `POST` | `/experiments` | List or create SQLite-persisted player experiments |
| `GET` / `PUT` / `DELETE` | `/experiments/{experiment_id}` | Fetch, update, or delete an owned experiment |
| `POST` | `/experiments/{experiment_id}/execute` | Re-execute saved experiment & append run history |
| `POST` | `/experiments/compare` | Compare 2+ saved experiments (state fidelity, TVD, purity delta) |
| `GET` | `/learning/modules` | List all 10 interactive modules and quiz progress |
| `GET` | `/learning/modules/{lesson_id}` | Fetch lesson guide + live initial Qiskit simulation |
| `POST` | `/learning/modules/{lesson_id}/run` | Run lesson experiment (`option_id`, `shots`, `noise_probability`) |
| `POST` | `/learning/modules/{lesson_id}/quiz` | Grade knowledge-check answer & update score |
| `POST` | `/learning/progress/reset` | Reset learner completion and quiz scores |
| `GET` | `/analytics/dashboard` | Player-isolated completed game metrics (`start_date`, `end_date`) |
| `GET` | `/analytics/reports` | List saved experiments available for report generation |
| `GET` | `/analytics/reports/{experiment_id}` | Generate structured Qiskit report & derived conclusions |
| `GET` | `/analytics/reports/{experiment_id}/export` | Download report as CSV (`?format=csv`) or PDF (`?format=pdf`) |

*(Legacy single-session endpoints `/new-game`, `/state`, `/move`, `/circuit`, `/replay`, `/replay/start`, `/replay/events/{event_index}`, `/quantum-state`, `/bloch-sphere`, `/circuit-execution`, `/simulate-measurement`, `/simulate-noise` remain available for backward compatibility.)*

---

## Testing & Quality Verification

Run the automated backend suite (64 unit, API, WebSocket, SQLite, isolation, and latency tests across 14 files):

```bash
python -m pytest -v
```

Run frontend linting and production bundling:

```bash
cd frontend
npm run lint
npm run build
```

*(Note: On Windows hosts with Application Control policies blocking standalone `pytest.exe`, use `python -m pytest`.)*
