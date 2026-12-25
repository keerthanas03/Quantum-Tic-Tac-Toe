# Technical Baseline Audit — Quantum Tic-Tac-Toe

**Audit Date:** 2026-12-24  
**Repository:** `https://github.com/keerthanas03/Quantum-Tic-Tac-Toe` (commit `42114cd` on `main`)  
**Purpose:** Establish a verified technical baseline of the current Quantum Tic-Tac-Toe codebase before upgrading it into a full Quantum Gaming and Simulation Platform.

---

## 1. Current Architecture

The application is a two-tier web app organized in a single repository:

- **Backend (`/`):** Python 3.12 + FastAPI + Qiskit v2.x (`StatevectorSampler`) + NetworkX. A single global `QuantumTicTacToeEngine` instance is created at module load time in `main.py` and held in memory.
- **Frontend (`/frontend`):** React 19 + Vite 8 + Tailwind CSS v4 single-page application communicating with the backend over HTTP/JSON at `http://localhost:8000` (configurable via `VITE_API_URL`).

```mermaid
flowchart LR
    U["User Browser (React 19 + Tailwind CSS v4)"]
    API["frontend/src/api.js (fetch JSON)"]
    FA["FastAPI Server (main.py, CORSMiddleware)"]
    ENG["QuantumTicTacToeEngine (quantum_engine.py)"]
    QC["Qiskit QuantumCircuit (18 qubits, 9 clbits) + StatevectorSampler"]
    NX["NetworkX Graph (9 nodes, spooky edges)"]

    U --> API
    API -- "GET /state, /circuit | POST /move, /new-game" --> FA
    FA --> ENG
    ENG --> QC
    ENG --> NX
```

### Key Architectural Characteristics
- **Stateful Singleton Backend:** All game state (`board`, `graph`, `qc`, `current_player`, `winner`, `event_log`, `last_collapse`) lives in a single in-memory `engine` object inside `main.py`.
- **Stateless Request / Stateful Server:** The frontend does not compute quantum rules or collapse logic; it sends `{cell_a, cell_b}` to `POST /move` and renders the authoritative JSON state returned by FastAPI.
- **No Database / No Authentication / No Multi-Room Support:** Refreshing the browser preserves the active global game until `POST /new-game` or a server restart.

---

## 2. Existing Features

1. **Quantum Superposition Moves:** Players select two distinct non-collapsed cells on a 3×3 grid (`0–8`) to place subscripted spooky marks (e.g., `X₁`, `O₂`) linked by entanglement.
2. **Interactive Board UX:**
   - First-cell selection highlights with a player-colored glowing border (`cyan` for `X`, `fuchsia` for `O`) and can be deselected by clicking again.
   - Hovering any cell with spooky marks highlights its entangled partner cells across the board.
   - Multiple spooky marks coexist as pill badges (`X₁ ↔4`) inside uncollapsed cells.
   - Collapsed cells lock into bold solid `X` or `O` marks with a `"Locked"` tag.
3. **Live Entanglement Graph (`EntanglementGraph.jsx`):**
   - SVG circular 9-node graph (`0–8`) showing classical marks inside nodes.
   - Active spooky moves rendered as labeled curved edges (blue for `X`, purple for `O`), with quadratic Bézier offsets separating parallel edges between the same two cells.
   - Amber glow/pulse highlight on loop edges and nodes during a collapse.
4. **Cycle Detection & Quantum Collapse (`quantum_engine.py`):**
   - Detects both length $\ge 3$ cycles (`nx.cycle_basis`) and 2-node parallel-edge cycles.
   - Appends measurement gates on the entangled component and samples 1 shot via Qiskit `StatevectorSampler`.
   - Resolves the cycle and cascades forced assignments to any attached tree branches in the same connected component.
   - Displays a dismissible collapse banner (`CollapseBanner.jsx`) with cycle nodes, collapsed cell assignments, and the 9-bit measurement bitstring `|...⟩`.
5. **Classical Win & Draw Detection:**
   - Evaluates rows, columns, and diagonals on classical marks only.
   - Detects simultaneous 3-in-a-row wins as `"DRAW"`, full boards as `"DRAW"`, and unplayable endgames (`< 2` empty cells with 0 active edges) as `"DRAW"`.
   - Displays `WinnerModal` with `"Play Again"` and `"Inspect Board"` actions.
6. **Quantum Circuit Inspector & Rules Explainer (`SidePanel.jsx`):**
   - Fetches `GET /circuit` and renders the ASCII/Unicode Qiskit circuit diagram with qubit, classical bit, and circuit depth metadata.
   - Includes a 3-bullet explainer card covering Superposition (`H`), Entanglement (`CX`), and Collapse (`shots=1`).
7. **Plain-English Move History (`EventLog.jsx`):**
   - Chronological, auto-scrolling log below the board displaying `Start`, `Move`, `Collapse`, `Win`, and `Draw` events.

---

## 3. Backend API Documentation

Defined in `main.py` with `CORSMiddleware` (`allow_origins=["*"]`, `allow_credentials=True`, `allow_methods=["*"]`, `allow_headers=["*"]`).

### `POST /new-game`
Resets the board, NetworkX graph, Qiskit circuit, move counter, winner state, and event log.
- **Request Body:** None
- **Response (`200 OK`):** Full state object (identical schema to `GET /state`).

### `GET /state`
Returns the current game state.
- **Response (`200 OK`):**
```json
{
  "classical_marks": [null, null, null, null, null, null, null, null, null],
  "quantum_marks": [
    [{"move_id": 1, "player": "X", "paired_cell": 1}],
    [{"move_id": 1, "player": "X", "paired_cell": 0}],
    [], [], [], [], [], [], []
  ],
  "graph": {
    "nodes": [{"id": 0, "classical_mark": null}],
    "edges": [{"source": 0, "target": 1, "move_id": 1, "player": "X"}]
  },
  "current_player": "O",
  "winner": null,
  "winning_line": null,
  "game_over": false,
  "move_count": 1,
  "last_event": "Player X placed quantum move #1 on cells (0, 1).",
  "event_log": [
    {"id": 0, "type": "info", "message": "New game started. Player X goes first."},
    {"id": 1, "type": "move", "player": "X", "move_id": 1, "message": "Move #1: Player X placed a spooky mark on Cell 0 and Cell 1."}
  ],
  "last_collapse": null
}
```
When a collapse occurs, `last_collapse` contains:
```json
{
  "bitstring": "000000001",
  "board": ["X", "O", "X", null, null, null, null, null, null],
  "cycle_nodes": [1, 0, 2],
  "component_nodes": [0, 1, 2],
  "measured_bits": {"0": 1, "1": 0, "2": 0},
  "collapsed_cells": {"0": "X", "2": "X", "1": "O"}
}
```

### `POST /move`
Validates and applies a quantum move for `engine.current_player`, checks for cycles, resolves collapse if needed, checks win/draw, and advances the turn.
- **Request Body (`MoveRequest`):**
  - `cell_a`: `int` (`0 <= cell_a <= 8`, Pydantic `Field(..., ge=0, le=8)`)
  - `cell_b`: `int` (`0 <= cell_b <= 8`, Pydantic `Field(..., ge=0, le=8)`)
- **Error Responses:**
  - `422 Unprocessable Entity`: Non-integer or out-of-range cell index (`< 0` or `> 8`).
  - `400 Bad Request`: Game already over, `cell_a == cell_b`, either cell already classically marked, invalid player, or `move_count >= 9`.

### `GET /circuit`
Returns the text diagram and structural metadata of `engine.qc`.
- **Response (`200 OK`):**
```json
{
  "circuit": "<text diagram from qc.draw(output='text')>",
  "num_qubits": 18,
  "num_clbits": 9,
  "depth": 4
}
```

---

## 4. Frontend Page and Component Inventory

| File | Role | Notes |
|---|---|---|
| `frontend/index.html` | HTML entry | Loads Google Fonts (`Space Grotesk`, `JetBrains Mono`) and `#root`. |
| `frontend/src/main.jsx` | React mount | Mounts `<App />` inside `<StrictMode>`. |
| `frontend/src/index.css` | Styles & animations | Tailwind CSS v4 (`@import "tailwindcss"`) + keyframes (`collapse-flash`, `spooky-pop`, `classical-lock`). |
| `frontend/src/api.js` | HTTP client | `fetchState`, `startNewGame`, `postMove`, `fetchCircuit` targeting `VITE_API_URL` or `http://localhost:8000`. |
| `frontend/src/App.jsx` | Main page container | Manages game state, two-click selection, collapse flash timers, edge snapshots, error banner, and layout. |
| `frontend/src/components/BoardCell.jsx` | 3×3 cell tile | Renders classical mark, spooky pill badges, selection ring, hover highlight, and exports `toSubscript`. |
| `frontend/src/components/SidePanel.jsx` | Right-side tab host | Switches between `"Entanglement Graph"` and `"Quantum Circuit & Rules"`. |
| `frontend/src/components/EntanglementGraph.jsx` | SVG graph viewer | 9-node circular layout, color-coded quadratic Bézier edges, parallel-edge splitting, collapse glow. |
| `frontend/src/components/CollapseBanner.jsx` | Collapse toast/banner | Shows cycle nodes, `StatevectorSampler` bitstring, and collapsed cell assignments. |
| `frontend/src/components/EventLog.jsx` | Move history list | Auto-scrolling ordered list of plain-English events below the board. |
| `frontend/src/components/WinnerModal.jsx` | Endgame overlay | Displays winner (`X`/`O`) or draw with `"Play Again"` and `"Inspect Board"` buttons. |
| `frontend/src/App.css`, `frontend/README.md`, `frontend/public/icons.svg`, `frontend/src/assets/hero.png`, `frontend/src/assets/react.svg` | Unused template files | Leftover Vite starter files not imported by `App.jsx`. |

---

## 5. Quantum Engine Explanation (`quantum_engine.py`)

### Circuit Layout
`QuantumTicTacToeEngine` constructs a `QuantumCircuit` with 18 qubits and 9 classical bits:
- `q` (`QuantumRegister(9, "q")`): Represents board cells `0..8`, initialized in $|0\rangle$.
- `m` (`QuantumRegister(9, "m")`): Ancilla move qubits `m[0]..m[8]`, one per quantum move (`MAX_MOVES = 9`).
- `c` (`ClassicalRegister(9, "c")`): Classical measurement targets for cells `0..8`.

### Complete Move & Collapse Trace
1. **Cell Selection (Frontend):** Player clicks `cell_a` (`selectedCell` state set, glowing border shown), then clicks a distinct non-collapsed `cell_b`, triggering `POST /move` with `{cell_a, cell_b}`.
2. **Validation (`_validate_move_inputs`):** Backend verifies game is not over, `0 <= cell_a, cell_b <= 8`, `cell_a != cell_b`, both cells have `board[cell] is None`, and `move_count < 9`.
3. **Quantum Gate Application (`apply_quantum_move`):** On ancilla `m[move_count]`:
   ```
   H(m) -> CX(m, q[cell_a]) -> X(m) -> CX(m, q[cell_b]) -> X(m)
   ```
   Starting from $|0\rangle_m |00\rangle_{q_a q_b}$, this creates $\frac{1}{\sqrt{2}}\left(|0\rangle_m |01\rangle_{q_a q_b} + |1\rangle_m |10\rangle_{q_a q_b}\right)$, entangling the ancilla with the two cells so exactly one branch flips per move.
4. **Entanglement Graph Update:** `self.graph` (`networkx.Graph` with persistent nodes `0..8`) adds an edge `(cell_a, cell_b)` storing `move_id`, `player`, and a `moves` list (supporting parallel edges on the same pair). `self.move_count` increments.
5. **Cycle Detection (`check_cycle`):**
   - Calls `nx.cycle_basis(self.graph)` to detect any cycle of length $\ge 3$.
   - Checks `len(data["moves"]) >= 2` on edges to catch 2-node parallel-edge cycles (since `nx.Graph` is a simple graph and does not natively represent multiedges).
6. **Measurement & Collapse (`resolve_collapse`):**
   - Computes the full connected component (`nx.node_connected_component`) containing `cycle_nodes` so cascading tree branches attached to the cycle also collapse.
   - Adds `qc.measure(q[node], c[node])` for every node in `component_nodes`.
   - Executes `StatevectorSampler().run([self.qc], shots=1)` and reads the 9-bit big-endian bitstring (`c[8]..c[0]`), mapping cell `i` to `int(bitstring[8 - i])`.
   - `_assign_component_moves` seeds the cycle orientation from `(u0, u1)` using `measured_bits[u0]` (50/50 quantum probability), then runs a BFS cascade over `remaining_moves` to uniquely assign every move in the component to a distinct cell, locking `self.board[cell] = player` and removing all component edges from `self.graph`.
7. **Win / Draw Evaluation (`check_winner`):**
   - Checks `WINNING_LINES` against `self.board` (classical marks only).
   - Both `X` and `O` having lines -> `"DRAW"`; single player line -> `"X"` or `"O"`; fewer than 2 empty cells with 0 active edges -> `"DRAW"`; otherwise `None` and turn toggles.

---

## 6. Current Limitations, Duplicated Logic, and Missing Validations

### Architectural Problems & Limitations
1. **Single Global Game Instance:** `main.py` holds one `engine` in memory. Multiple tabs, concurrent users, or multi-game simulation runs collide on the same state, and server restarts wipe all games.
2. **No Concurrency Locking:** Simultaneous `POST /move` or `POST /new-game` requests mutate `engine` without synchronization.
3. **Full-Circuit Re-Simulation on Subsequent Collapses:** `resolve_collapse` appends `measure` instructions to `self.qc` and re-runs the full circuit from $|0\rangle$ on later collapses. Because collapsed components are disjoint, earlier components do not affect the new component's statistics, **but** the 9-bit `bitstring` returned on a second collapse re-samples classical bits belonging to previously collapsed cells (potentially differing from the first collapse's bitstring for those bits).
4. **Fixed 18-Qubit / 3×3 Scaling Limit:** `StatevectorSampler` simulates $2^{18} = 262,144$ amplitudes. Scaling to larger boards (e.g., 4×4 = 32 qubits) or batch Monte Carlo simulations with a single monolithic circuit will hit exponential memory/time limits unless partitioned per connected component.
5. **Simultaneous-Win Tiebreak Rule:** `check_winner()` returns `"DRAW"` when both `X` and `O` complete a 3-in-a-row in the same collapse, whereas classic Quantum Tic-Tac-Toe awards victory to the player whose winning line has the lower maximum move subscript. Notably, `quantum_engine.py` already populates `self._collapsed_cells_info[cell]["move_id"]` (lines 149–152) but never reads it.
6. **Transient Collapse Edge Highlight Depends on Client Memory:** Because `POST /move` removes collapsed edges before returning state, `App.jsx` reconstructs `collapsingEdges` in memory (`prevEdges + pendingEdge`); reloading during the 2.8s flash loses the graph highlight.
7. **No Simulation Controls:** Hardcoded `shots=1`, ideal noiseless statevector execution only, no probability distribution / statevector amplitude inspection, no AI opponent, and no replay/export.

### Duplicated Logic & Dead Code
- `toSubscript` helper is defined inside `BoardCell.jsx` (a UI component) and imported by `App.jsx` and `EntanglementGraph.jsx` (causing an `oxlint` warning).
- `self._collapsed_cells_info` in `quantum_engine.py` is written but never consumed.
- `last_event` string assembly and `event_log` list construction duplicate formatting in `quantum_engine.py:make_move()`.
- Unused Vite starter files (`frontend/src/App.css`, `frontend/src/assets/hero.png`, `frontend/src/assets/react.svg`, `frontend/public/icons.svg`, `frontend/README.md`) remain in the repository.

### Missing Validations & Guardrails
- `MoveRequest` in `main.py` validates `0 <= cell_a, cell_b <= 8`, but does not enforce `cell_a != cell_b` at the Pydantic schema level (delegated to `_validate_move_inputs`).
- No `game_id` / `session_id` or `expected_player` field in `POST /move` to reject stale double-clicks or out-of-turn requests cleanly.
- `CORSMiddleware` sets `allow_origins=["*"]` with `allow_credentials=True` (invalid combination for credentialed browser requests in production).
- `frontend/src/api.js` lacks request timeouts (`AbortController`) and structured error codes.
- Frontend lacks TypeScript (`tsconfig.json` / `typescript` not installed) despite `@types/react` and `@types/react-dom` existing in `devDependencies`.

---

## 7. Reusable Existing Functionality

- **`QuantumTicTacToeEngine` core primitives:** `apply_quantum_move`, `check_cycle`, `resolve_collapse` (with connected-component cascade), `check_winner`, and `get_circuit_diagram` are cleanly modularized and covered by 8 unit/API tests.
- **Serialization contract:** `get_state()`, `get_graph_data()`, and `get_quantum_marks()` already emit clean JSON suitable for WebSocket broadcasts or session storage snapshots.
- **Frontend UI components:** `BoardCell`, `EntanglementGraph`, `SidePanel`, `CollapseBanner`, `EventLog`, and `WinnerModal` are decoupled presentation components ready to consume multi-game or simulation-mode props.

---

## 8. Recommended Target Architecture

To evolve this baseline into a **Quantum Gaming and Simulation Platform**:

1. **Session & Game Registry Layer (`backend/sessions/`):**
   - Introduce `game_id` scoped state (`GameSessionManager` backed by in-memory store + optional SQLite/PostgreSQL persistence) with per-game `asyncio.Lock`.
   - Define an abstract `QuantumGameEngine` base interface so Quantum Tic-Tac-Toe, future games (e.g., Quantum Connect-4, Quantum Battleship), and a Circuit Sandbox share lifecycle hooks (`apply_move`, `get_state`, `get_circuit`, `reset`).
2. **Pluggable Quantum Simulation Service (`backend/simulation/`):**
   - Decouple circuit execution behind a `SimulationBackend` interface supporting:
     - Ideal `StatevectorSampler` (single-shot gameplay + multi-shot `shots=N` statistical mode).
     - Statevector / measurement probability distribution (`quasi_dists` / amplitudes) and noise-model simulation (optional `qiskit-aer`).
     - Component-isolated subcircuits for larger boards so qubit count scales with component size rather than total board size.
   - Optionally return `collapsed_edges` inside `last_collapse` so graph collapse animations are stateless and replayable.
3. **Real-Time & Replay APIs:**
   - Scope routes under `/api/games/{game_id}/...` (keeping `/state`, `/move`, `/new-game`, `/circuit` aliases if backward compatibility is needed).
   - Add WebSocket endpoint (`/ws/games/{game_id}`) for remote 2-player matches and spectator mode, plus `/api/simulate` for multi-shot probability sweeps.
4. **Frontend Platform Shell (`frontend/src/`):**
   - Adopt TypeScript (`tsconfig.json` + strict types matching Pydantic schemas) or JSDoc type checking, extract `src/utils/format.js`, and remove unused Vite template assets.
   - Add client-side routing (`Lobby / Game Selector`, `Play Arena`, `Simulation Lab`, `Match Replay`) while keeping the existing Quantum Tic-Tac-Toe board and side panel intact.

---

## 9. Dependency, Compatibility, and Baseline Verification Record

### Baseline Execution Results (Observed 2026-12-24)

| Check | Command | Result | Details |
|---|---|---|---|
| Backend Tests | `pytest -v test_quantum_ttt.py` | **PASSED (8/8)** | `2.45s` — all unit and `TestClient` API tests passed. |
| Frontend Build | `npm run build` (`vite build`) | **PASSED** | `245ms` — `23 modules transformed`, `dist/assets/index-vOg4bnm5.css` (47.42 kB), `dist/assets/index-DzBw0aL0.js` (243.37 kB). |
| Frontend Lint | `npm run lint` (`oxlint`) | **PASSED (0 errors, 2 warnings)** | `23ms` on 10 files (104 rules). Warnings recorded below. |
| TypeScript Check | `npx --no-install tsc --version` | **NOT CONFIGURED** | `typescript` is not installed and no `tsconfig.json` exists (codebase is `.js`/`.jsx`). |

### Recorded Baseline Warnings / Issues
1. **`oxlint` Warning 1 (`BoardCell.jsx:3:17`):** `react(only-export-components)` — `toSubscript` helper is exported from a component file.
2. **`oxlint` Warning 2 (`App.jsx:50:5`):** `react(set-state-in-effect)` — `loadGameState()` is invoked inside `useEffect`, causing React Compiler to skip optimizing `App`.
3. **Host Qiskit Native DLL Restriction (Windows Application Control):**
   - `qiskit==2.6.3` previously failed on import with: `ImportError: DLL load failed while importing _accelerate: An Application Control policy has blocked this file.`
   - `qiskit==2.0.0` loads and runs `StatevectorSampler` cleanly on this machine.
   - `requirements.txt` currently specifies `qiskit>=2.0.0,<3.0.0`, which satisfies the installed `2.0.0` locally, but fresh installs on Windows machines with Application Control / Smart App Control may pull `2.6.x` and hit the DLL block unless pinned or run inside Linux/WSL2/Docker.

### Installed Runtime & Package Inventory
- **Python Runtime:** `3.12.10` (`fastapi 0.168.3`, `uvicorn 0.58.0`, `qiskit 2.0.0`, `networkx 3.7`, `pydantic 2.14.4`, `pytest 9.2.0`).
- **Node / Frontend Tooling:** `npm 11.6.2`, `react ^19.3.1`, `react-dom ^19.3.1`, `vite ^8.4.6`, `tailwindcss ^4.3.5`, `@tailwindcss/vite ^4.3.5`, `oxlint ^1.98.0`.
