# Quantum Tic-Tac-Toe

A full-stack **Quantum Tic-Tac-Toe** web application powered by **Qiskit v2.x** (`StatevectorSampler`), **NetworkX**, **FastAPI**, **React**, and **Tailwind CSS**.

Players place quantum ("spooky") marks across two board cells at once using Hadamard (`H`) and CNOT (`CX`) gates. When overlapping moves form a closed loop in the entanglement graph, Qiskit measures the entangled qubits (`shots=1`) and collapses those cells into classical `X` and `O` marks.

---

## Project Structure

- `quantum_engine.py` — Qiskit quantum circuit, NetworkX entanglement graph, cycle detection (`cycle_basis`), `StatevectorSampler` collapse resolution, classical win/draw checks, and plain-English event log.
- `main.py` — FastAPI server with CORS and REST endpoints (`/new-game`, `/state`, `/move`, `/circuit`).
- `requirements.txt` — Python dependencies.
- `test_quantum_ttt.py` — Automated pytest suite for the quantum engine and API endpoints.
- `frontend/` — React + Vite + Tailwind CSS web UI (3×3 board, live SVG Entanglement Graph, Quantum Circuit & Rules panel, and Move History log).

---

## Prerequisites

- **Python 3.10+**
- **Node.js 18+** and **npm**

---

## Running Locally

### 1. Start the Backend (FastAPI + Qiskit)

Open a terminal in the project root directory (`Quantum Tic Tac Toe`):

```bash
# (Optional) Create and activate a virtual environment
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt

# Start the FastAPI server on http://localhost:8000
uvicorn main:app --reload --port 8000
```

You can verify the API is running by visiting `http://localhost:8000/docs` or `http://localhost:8000/state`.

### 2. Start the Frontend (React + Tailwind CSS)

Open a **second terminal** in the `frontend` folder:

```bash
cd frontend

# Install Node dependencies
npm install

# Start the Vite dev server
npm run dev
```

Open the URL printed by Vite (typically `http://localhost:5173`) in your browser. The frontend automatically connects to `http://localhost:8000`.

---

## Running Tests

From the project root:

```bash
pytest -v test_quantum_ttt.py
```

To create a production build of the frontend:

```bash
cd frontend
npm run build
```
