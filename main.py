"""FastAPI backend server for Quantum Tic-Tac-Toe."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from quantum_engine import QuantumTicTacToeEngine

app = FastAPI(
    title="Quantum Tic-Tac-Toe API",
    description="Backend API for Quantum Tic-Tac-Toe using Qiskit v2.x and NetworkX.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

engine = QuantumTicTacToeEngine()


class MoveRequest(BaseModel):
    """Payload for placing a quantum superposition move on two cells."""

    cell_a: int = Field(..., ge=0, le=8, description="First target cell index (0-8).")
    cell_b: int = Field(..., ge=0, le=8, description="Second target cell index (0-8).")


@app.post("/new-game")
def new_game() -> dict[str, Any]:
    """Reset board, entanglement graph, and quantum circuit for a new game."""
    engine.reset()
    return engine.get_state()


@app.get("/state")
def get_state() -> dict[str, Any]:
    """Return classical marks, quantum marks per cell, graph, turn, winner, and event log."""
    return engine.get_state()


@app.post("/move")
def make_move(payload: MoveRequest) -> dict[str, Any]:
    """Validate and apply a quantum move, resolving any cycle collapse if detected."""
    try:
        return engine.make_move(payload.cell_a, payload.cell_b)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/circuit")
def get_circuit() -> dict[str, Any]:
    """Return a text diagram and metadata of the current Qiskit QuantumCircuit."""
    return {
        "circuit": engine.get_circuit_diagram(),
        "num_qubits": engine.qc.num_qubits,
        "num_clbits": engine.qc.num_clbits,
        "depth": engine.qc.depth(),
    }
