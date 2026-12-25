"""Persistent SQLite Analytics Dashboard and Quantum Experiment Report generator."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any
from uuid import uuid4

from experiment_studio import (
    SUPPORTED_INITIAL_STATES,
    execute_experiment_config,
)
from noise_simulator import NOISE_CHANNELS

DEFAULT_PLAYER_ID = "default"
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ReportNotFoundError(KeyError):
    """Raised when an experiment report cannot be found for the requested player."""


def normalize_player_id(raw_player_id: str | None) -> str:
    """Normalize and validate a player identifier for strict data isolation."""
    if raw_player_id is None:
        return DEFAULT_PLAYER_ID
    cleaned = raw_player_id.strip()
    if not cleaned:
        return DEFAULT_PLAYER_ID
    if len(cleaned) > 64:
        raise ValueError("player_id must be at most 64 characters.")
    if not re.match(r"^[A-Za-z0-9_.:@-]+$", cleaned):
        raise ValueError(
            "player_id may only contain alphanumeric characters and _ . : @ -"
        )
    return cleaned


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(dt: datetime | None = None) -> str:
    resolved = dt or _utc_now()
    if resolved.tzinfo is None:
        resolved = resolved.replace(tzinfo=timezone.utc)
    return resolved.astimezone(timezone.utc).isoformat()


def _parse_date_bounds(
    start_date: str | None,
    end_date: str | None,
) -> tuple[datetime | None, datetime | None]:
    """Parse optional start/end date filters into UTC datetimes."""
    start_dt: datetime | None = None
    end_dt: datetime | None = None

    if start_date is not None and start_date.strip():
        raw = start_date.strip()
        if _DATE_ONLY_RE.match(raw):
            start_dt = datetime.fromisoformat(f"{raw}T00:00:00+00:00")
        else:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            start_dt = (
                parsed.replace(tzinfo=timezone.utc)
                if parsed.tzinfo is None
                else parsed.astimezone(timezone.utc)
            )

    if end_date is not None and end_date.strip():
        raw = end_date.strip()
        if _DATE_ONLY_RE.match(raw):
            end_dt = datetime.fromisoformat(f"{raw}T23:59:59.999999+00:00")
        else:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            end_dt = (
                parsed.replace(tzinfo=timezone.utc)
                if parsed.tzinfo is None
                else parsed.astimezone(timezone.utc)
            )

    if start_dt is not None and end_dt is not None and start_dt > end_dt:
        raise ValueError("start_date must not be later than end_date.")

    return start_dt, end_dt


def _parse_stored_iso(raw: str | None) -> datetime | None:
    if not raw:
        return None
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return (
        parsed.replace(tzinfo=timezone.utc)
        if parsed.tzinfo is None
        else parsed.astimezone(timezone.utc)
    )


def _in_date_range(
    timestamp_str: str | None,
    start_dt: datetime | None,
    end_dt: datetime | None,
) -> bool:
    if start_dt is None and end_dt is None:
        return True
    parsed = _parse_stored_iso(timestamp_str)
    if parsed is None:
        return False
    if start_dt is not None and parsed < start_dt:
        return False
    if end_dt is not None and parsed > end_dt:
        return False
    return True


def _pdf_escape(text: str) -> str:
    """Escape ASCII text for PDF Type1 string literals."""
    ascii_safe = (
        text.replace("⟩", ">")
        .replace("⟨", "<")
        .replace("−", "-")
        .replace("→", "->")
        .replace("↔", "<->")
        .replace("·", "|")
        .replace("±", "+/-")
        .replace("¹", "1")
        .replace("²", "^2")
        .replace("ρ", "rho")
        .replace("π", "pi")
        .replace("√", "sqrt")
        .replace("ψ", "psi")
        .replace("φ", "phi")
        .replace("₀", "0")
        .replace("₁", "1")
        .replace("₂", "2")
    )
    ascii_safe = ascii_safe.encode("latin-1", "replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class _SimplePdfBuilder:
    """Pure-Python multi-page PDF 1.4 builder with vector bar chart support."""

    PAGE_WIDTH = 612
    PAGE_HEIGHT = 792
    MARGIN_X = 46
    TOP_Y = 746
    BOTTOM_Y = 50

    def __init__(self) -> None:
        self._pages: list[list[str]] = [[]]
        self.y = float(self.TOP_Y)

    def _cur(self) -> list[str]:
        return self._pages[-1]

    def ensure_space(self, needed_height: float) -> None:
        if self.y - needed_height < self.BOTTOM_Y:
            self._pages.append([])
            self.y = float(self.TOP_Y)

    def draw_header_banner(self, title: str, subtitle: str) -> None:
        self.ensure_space(64)
        cmds = self._cur()
        # Soft ocean blue banner
        cmds.append("0.01 0.52 0.78 rg")
        cmds.append(f"{self.MARGIN_X} {self.y - 44:.1f} {self.PAGE_WIDTH - 2 * self.MARGIN_X} 44 re f")
        cmds.append("1 1 1 rg")
        cmds.append("BT /F2 14 Tf")
        cmds.append(f"{self.MARGIN_X + 12} {self.y - 20:.1f} Td ({_pdf_escape(title)}) Tj ET")
        cmds.append("BT /F1 9 Tf")
        cmds.append(f"{self.MARGIN_X + 12} {self.y - 35:.1f} Td ({_pdf_escape(subtitle)}) Tj ET")
        self.y -= 58

    def draw_section_heading(self, heading: str) -> None:
        self.ensure_space(28)
        cmds = self._cur()
        cmds.append("0.04 0.30 0.52 rg")
        cmds.append("BT /F2 11 Tf")
        cmds.append(f"{self.MARGIN_X} {self.y:.1f} Td ({_pdf_escape(heading)}) Tj ET")
        cmds.append("0.73 0.90 0.99 RG 0.8 w")
        cmds.append(
            f"{self.MARGIN_X} {self.y - 4:.1f} m {self.PAGE_WIDTH - self.MARGIN_X} {self.y - 4:.1f} l S"
        )
        self.y -= 18

    def draw_text_line(
        self,
        text: str,
        font: str = "/F1",
        size: float = 9.5,
        indent: float = 0.0,
        leading: float = 13.5,
        rgb: tuple[float, float, float] = (0.08, 0.16, 0.26),
    ) -> None:
        max_chars = int((self.PAGE_WIDTH - 2 * self.MARGIN_X - indent) / (size * 0.52))
        words = text.split(" ")
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if len(candidate) <= max_chars or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)

        for line in lines:
            self.ensure_space(leading + 2)
            cmds = self._cur()
            cmds.append(f"{rgb[0]:.2f} {rgb[1]:.2f} {rgb[2]:.2f} rg")
            cmds.append(f"BT {font} {size:.1f} Tf")
            cmds.append(f"{self.MARGIN_X + indent:.1f} {self.y:.1f} Td ({_pdf_escape(line)}) Tj ET")
            self.y -= leading

    def draw_mono_block(self, block_text: str) -> None:
        for raw_line in block_text.splitlines():
            self.ensure_space(12)
            cmds = self._cur()
            cmds.append("0.06 0.22 0.36 rg")
            cmds.append("BT /F3 7.5 Tf")
            cmds.append(
                f"{self.MARGIN_X + 8:.1f} {self.y:.1f} Td ({_pdf_escape(raw_line[:95])}) Tj ET"
            )
            self.y -= 10.5
        self.y -= 4

    def draw_probability_chart(self, outcomes: list[dict[str, Any]]) -> None:
        if not outcomes:
            return
        displayed = outcomes[:16]
        row_h = 22.0
        chart_h = len(displayed) * row_h + 18
        self.ensure_space(chart_h)
        cmds = self._cur()

        # Legend
        cmds.append("0.01 0.52 0.78 rg")
        cmds.append(f"{self.MARGIN_X} {self.y - 6:.1f} 10 7 re f")
        cmds.append("0.08 0.16 0.26 rg BT /F1 8 Tf")
        cmds.append(f"{self.MARGIN_X + 14} {self.y - 5:.1f} Td (Theoretical Prob) Tj ET")

        cmds.append("0.05 0.58 0.53 rg")
        cmds.append(f"{self.MARGIN_X + 110} {self.y - 6:.1f} 10 7 re f")
        cmds.append("0.08 0.16 0.26 rg BT /F1 8 Tf")
        cmds.append(f"{self.MARGIN_X + 124} {self.y - 5:.1f} Td (Observed Freq) Tj ET")
        self.y -= 18

        bar_x = self.MARGIN_X + 68
        max_bar_w = 290.0

        for item in displayed:
            self.ensure_space(row_h)
            cmds = self._cur()
            ket = item["ket"]
            theo = float(item["theoretical_probability"])
            obs = float(item["observed_frequency"])
            count = int(item["observed_count"])

            cmds.append("0.08 0.16 0.26 rg BT /F3 8.5 Tf")
            cmds.append(f"{self.MARGIN_X} {self.y - 8:.1f} Td ({_pdf_escape(ket)}) Tj ET")

            # Track backgrounds
            cmds.append("0.91 0.96 0.99 rg")
            cmds.append(f"{bar_x:.1f} {self.y - 5:.1f} {max_bar_w:.1f} 5 re f")
            cmds.append(f"{bar_x:.1f} {self.y - 12:.1f} {max_bar_w:.1f} 5 re f")

            # Theoretical bar (sky blue)
            if theo > 0:
                cmds.append("0.01 0.52 0.78 rg")
                cmds.append(f"{bar_x:.1f} {self.y - 5:.1f} {max(2.0, theo * max_bar_w):.1f} 5 re f")

            # Observed bar (teal)
            if obs > 0:
                cmds.append("0.05 0.58 0.53 rg")
                cmds.append(f"{bar_x:.1f} {self.y - 12:.1f} {max(2.0, obs * max_bar_w):.1f} 5 re f")

            label = f"T:{theo*100:.1f}%  O:{obs*100:.1f}% ({count})"
            cmds.append("0.20 0.30 0.42 rg BT /F3 7.5 Tf")
            cmds.append(f"{bar_x + max_bar_w + 8:.1f} {self.y - 9:.1f} Td ({_pdf_escape(label)}) Tj ET")

            self.y -= row_h

    def build_bytes(self) -> bytes:
        objects: list[bytes] = []

        def add_obj(body: str | bytes) -> int:
            raw = body.encode("latin-1") if isinstance(body, str) else body
            objects.append(raw)
            return len(objects)

        catalog_id = add_obj("")
        pages_id = add_obj("")
        f1_id = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        f2_id = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
        f3_id = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")

        page_ids: list[int] = []
        for page_cmds in self._pages:
            stream_bytes = "\n".join(page_cmds).encode("latin-1")
            content_id = add_obj(
                f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
                + stream_bytes
                + b"\nendstream"
            )
            page_id = add_obj(
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 {self.PAGE_WIDTH} {self.PAGE_HEIGHT}] "
                f"/Resources << /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R /F3 {f3_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            )
            page_ids.append(page_id)

        kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects[pages_id - 1] = (
            f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>"
        ).encode("latin-1")
        objects[catalog_id - 1] = (
            f"<< /Type /Catalog /Pages {pages_id} 0 R >>"
        ).encode("latin-1")

        out = bytearray(b"%PDF-1.4\n")
        offsets: list[int] = [0]
        for idx, obj_bytes in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("latin-1"))
            out.extend(obj_bytes)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
                f"startxref\n{xref_pos}\n%%EOF\n"
            ).encode("latin-1")
        )
        return bytes(out)


class AnalyticsService:
    """Persistent SQLite-backed store for game analytics and experiment reports."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS game_records (
                    match_uid TEXT PRIMARY KEY,
                    game_id TEXT NOT NULL,
                    player_id TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    opponent TEXT NOT NULL,
                    is_multiplayer INTEGER NOT NULL DEFAULT 0,
                    player_symbol TEXT NOT NULL DEFAULT 'X',
                    is_completed INTEGER NOT NULL DEFAULT 0,
                    winner TEXT,
                    outcome TEXT,
                    quantum_moves INTEGER NOT NULL DEFAULT 0,
                    classical_moves INTEGER NOT NULL DEFAULT 0,
                    entanglement_events INTEGER NOT NULL DEFAULT 0,
                    measurement_events INTEGER NOT NULL DEFAULT 0,
                    collapse_events INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    completed_at TEXT,
                    updated_at TEXT NOT NULL
                );
                """
            )
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_game_records_player_completed
                ON game_records (player_id, is_completed, completed_at);
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS experiment_records (
                    experiment_id TEXT PRIMARY KEY,
                    player_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    latest_result_json TEXT,
                    run_history_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_experiment_records_player_updated
                ON experiment_records (player_id, updated_at);
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def record_game_state(
        self,
        *,
        match_uid: str,
        game_id: str,
        player_id: str | None,
        mode: str,
        opponent: str,
        is_multiplayer: bool,
        player_symbol: str,
        move_count: int,
        winner: str | None,
        measurement_results_count: int,
        created_at: datetime | None = None,
    ) -> None:
        """Idempotently persist one match round under `match_uid` (never double-counts)."""
        resolved_player = normalize_player_id(player_id)
        now_iso = _utc_iso()
        created_iso = _utc_iso(created_at)
        is_completed = 1 if winner is not None else 0

        if not is_completed:
            outcome: str | None = None
        elif winner == "DRAW":
            outcome = "draw"
        elif winner == player_symbol:
            outcome = "win"
        else:
            outcome = "loss"

        quantum_moves = int(move_count) if mode == "quantum" else 0
        classical_moves = int(move_count) if mode == "classical" else 0
        entanglement_events = int(move_count) if mode == "quantum" else 0
        measurement_events = int(measurement_results_count) if mode == "quantum" else 0
        collapse_events = int(measurement_results_count) if mode == "quantum" else 0

        with self._lock:
            existing = self._conn.execute(
                "SELECT is_completed, completed_at, created_at FROM game_records WHERE match_uid = ?",
                (match_uid,),
            ).fetchone()

            if existing is not None:
                # Preserve original created_at and completed_at once completed.
                kept_created = existing["created_at"]
                if existing["is_completed"] == 1 and existing["completed_at"]:
                    completed_iso: str | None = existing["completed_at"]
                else:
                    completed_iso = now_iso if is_completed else None
                self._conn.execute(
                    """
                    UPDATE game_records
                    SET player_id = ?, mode = ?, opponent = ?, is_multiplayer = ?,
                        player_symbol = ?, is_completed = ?, winner = ?, outcome = ?,
                        quantum_moves = ?, classical_moves = ?, entanglement_events = ?,
                        measurement_events = ?, collapse_events = ?,
                        created_at = ?, completed_at = ?, updated_at = ?
                    WHERE match_uid = ?
                    """,
                    (
                        resolved_player,
                        mode,
                        opponent,
                        1 if is_multiplayer else 0,
                        player_symbol,
                        is_completed,
                        winner,
                        outcome,
                        quantum_moves,
                        classical_moves,
                        entanglement_events,
                        measurement_events,
                        collapse_events,
                        kept_created,
                        completed_iso,
                        now_iso,
                        match_uid,
                    ),
                )
            else:
                completed_iso = now_iso if is_completed else None
                self._conn.execute(
                    """
                    INSERT INTO game_records (
                        match_uid, game_id, player_id, mode, opponent, is_multiplayer,
                        player_symbol, is_completed, winner, outcome,
                        quantum_moves, classical_moves, entanglement_events,
                        measurement_events, collapse_events,
                        created_at, completed_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        match_uid,
                        game_id,
                        resolved_player,
                        mode,
                        opponent,
                        1 if is_multiplayer else 0,
                        player_symbol,
                        is_completed,
                        winner,
                        outcome,
                        quantum_moves,
                        classical_moves,
                        entanglement_events,
                        measurement_events,
                        collapse_events,
                        created_iso,
                        completed_iso,
                        now_iso,
                    ),
                )
            self._conn.commit()

    def save_experiment_record(
        self,
        *,
        experiment_id: str,
        player_id: str | None,
        name: str,
        description: str,
        config: dict[str, Any],
        latest_result: dict[str, Any] | None,
        run_history: list[dict[str, Any]],
        created_at: datetime | str | None = None,
        updated_at: datetime | str | None = None,
    ) -> None:
        """Persist a saved experiment in SQLite for the given `player_id`."""
        resolved_player = normalize_player_id(player_id)
        created_iso = (
            created_at
            if isinstance(created_at, str)
            else _utc_iso(created_at)
        )
        updated_iso = (
            updated_at
            if isinstance(updated_at, str)
            else _utc_iso(updated_at)
        )

        with self._lock:
            self._conn.execute(
                """
                INSERT INTO experiment_records (
                    experiment_id, player_id, name, description,
                    config_json, latest_result_json, run_history_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(experiment_id) DO UPDATE SET
                    player_id = excluded.player_id,
                    name = excluded.name,
                    description = excluded.description,
                    config_json = excluded.config_json,
                    latest_result_json = excluded.latest_result_json,
                    run_history_json = excluded.run_history_json,
                    updated_at = excluded.updated_at
                """,
                (
                    experiment_id,
                    resolved_player,
                    name,
                    description,
                    json.dumps(config, default=str),
                    json.dumps(latest_result, default=str)
                    if latest_result is not None
                    else None,
                    json.dumps(run_history, default=str),
                    created_iso,
                    updated_iso,
                ),
            )
            self._conn.commit()

    def delete_experiment_record(self, experiment_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM experiment_records WHERE experiment_id = ?",
                (experiment_id,),
            )
            self._conn.commit()

    def load_all_experiments(self) -> list[dict[str, Any]]:
        """Load persisted experiments from SQLite (used on startup)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM experiment_records ORDER BY updated_at DESC"
            ).fetchall()
            return [self._row_to_experiment_dict(row) for row in rows]

    def _row_to_experiment_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "experiment_id": row["experiment_id"],
            "player_id": row["player_id"],
            "name": row["name"],
            "description": row["description"],
            "config": json.loads(row["config_json"]),
            "latest_result": (
                json.loads(row["latest_result_json"])
                if row["latest_result_json"] is not None
                else None
            ),
            "run_history": json.loads(row["run_history_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def get_dashboard(
        self,
        player_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        """Compute analytics dashboard exclusively from persisted completed games and experiments."""
        resolved_player = normalize_player_id(player_id)
        start_dt, end_dt = _parse_date_bounds(start_date, end_date)

        with self._lock:
            all_game_rows = self._conn.execute(
                "SELECT * FROM game_records WHERE player_id = ?",
                (resolved_player,),
            ).fetchall()
            all_exp_rows = self._conn.execute(
                "SELECT * FROM experiment_records WHERE player_id = ? ORDER BY updated_at DESC",
                (resolved_player,),
            ).fetchall()

        completed_games = [
            row
            for row in all_game_rows
            if row["is_completed"] == 1
            and _in_date_range(row["completed_at"], start_dt, end_dt)
        ]
        incomplete_games = [
            row
            for row in all_game_rows
            if row["is_completed"] == 0
            and _in_date_range(row["created_at"], start_dt, end_dt)
        ]
        filtered_experiments = [
            row
            for row in all_exp_rows
            if _in_date_range(row["created_at"], start_dt, end_dt)
        ]

        total_games = len(completed_games)
        classical_games = sum(1 for r in completed_games if r["mode"] == "classical")
        quantum_games = sum(1 for r in completed_games if r["mode"] == "quantum")
        wins = sum(1 for r in completed_games if r["outcome"] == "win")
        losses = sum(1 for r in completed_games if r["outcome"] == "loss")
        draws = sum(1 for r in completed_games if r["outcome"] == "draw")
        ai_matches = sum(1 for r in completed_games if r["opponent"] == "ai")
        multiplayer_matches = sum(
            1 for r in completed_games if r["is_multiplayer"] == 1
        )
        total_quantum_moves = sum(int(r["quantum_moves"]) for r in completed_games)
        entanglement_events = sum(
            int(r["entanglement_events"]) for r in completed_games
        )
        measurement_events = sum(
            int(r["measurement_events"]) for r in completed_games
        )
        collapse_events = sum(int(r["collapse_events"]) for r in completed_games)
        experiment_count = len(filtered_experiments)

        has_data = total_games > 0 or experiment_count > 0
        if not has_data:
            if start_date or end_date:
                empty_msg = (
                    "No completed games or saved quantum experiments match the selected "
                    f"date range for player '{resolved_player}'."
                )
            else:
                empty_msg = (
                    f"No completed games or saved quantum experiments recorded yet for player '{resolved_player}'. "
                    "Finish a Classical/Quantum game or save an experiment in the Experiment Studio to populate analytics."
                )
        else:
            empty_msg = None

        recent_games = [
            {
                "match_uid": r["match_uid"],
                "game_id": r["game_id"],
                "mode": r["mode"],
                "opponent": r["opponent"],
                "is_multiplayer": bool(r["is_multiplayer"]),
                "player_symbol": r["player_symbol"],
                "winner": r["winner"],
                "outcome": r["outcome"],
                "quantum_moves": int(r["quantum_moves"]),
                "classical_moves": int(r["classical_moves"]),
                "entanglement_events": int(r["entanglement_events"]),
                "measurement_events": int(r["measurement_events"]),
                "collapse_events": int(r["collapse_events"]),
                "completed_at": r["completed_at"],
            }
            for r in sorted(
                completed_games,
                key=lambda row: row["completed_at"] or "",
                reverse=True,
            )[:20]
        ]

        return {
            "player_id": resolved_player,
            "start_date": start_date,
            "end_date": end_date,
            "has_data": has_data,
            "empty_state_message": empty_msg,
            "metrics": {
                "total_games_played": total_games,
                "classical_games": classical_games,
                "quantum_games": quantum_games,
                "wins": wins,
                "losses": losses,
                "draws": draws,
                "ai_matches": ai_matches,
                "multiplayer_matches": multiplayer_matches,
                "total_quantum_moves": total_quantum_moves,
                "entanglement_events": entanglement_events,
                "measurement_events": measurement_events,
                "collapse_events": collapse_events,
                "experiment_count": experiment_count,
                "incomplete_games_excluded": len(incomplete_games),
            },
            "recent_games": recent_games,
        }

    def list_report_experiments(
        self,
        player_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        """List stored experiments eligible for report generation for `player_id`."""
        resolved_player = normalize_player_id(player_id)
        start_dt, end_dt = _parse_date_bounds(start_date, end_date)

        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM experiment_records WHERE player_id = ? ORDER BY updated_at DESC",
                (resolved_player,),
            ).fetchall()

        filtered = [
            self._row_to_experiment_dict(r)
            for r in rows
            if _in_date_range(r["created_at"], start_dt, end_dt)
        ]

        items: list[dict[str, Any]] = []
        for exp in filtered:
            cfg = exp["config"]
            latest = exp["latest_result"]
            items.append(
                {
                    "experiment_id": exp["experiment_id"],
                    "player_id": exp["player_id"],
                    "name": exp["name"],
                    "description": exp["description"],
                    "num_qubits": cfg["num_qubits"],
                    "gate_count": len(cfg.get("gate_sequence", [])),
                    "measurement_basis": cfg["measurement_basis"],
                    "shots": cfg["shots"],
                    "noise_enabled": bool(cfg["noise"]["enabled"]),
                    "noise_channel": (
                        cfg["noise"]["channel"] if cfg["noise"]["enabled"] else None
                    ),
                    "has_executed": latest is not None,
                    "purity": latest["final_state"]["purity"] if latest else None,
                    "created_at": exp["created_at"],
                    "updated_at": exp["updated_at"],
                }
            )

        return {
            "player_id": resolved_player,
            "count": len(items),
            "experiments": items,
        }

    def generate_experiment_report(
        self,
        experiment_id: str,
        player_id: str | None = None,
    ) -> dict[str, Any]:
        """Generate a complete structured report from actual stored experiment & Qiskit data."""
        resolved_player = normalize_player_id(player_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM experiment_records WHERE experiment_id = ? AND player_id = ?",
                (experiment_id, resolved_player),
            ).fetchone()
            if row is None:
                raise ReportNotFoundError(
                    f"Experiment '{experiment_id}' was not found for player '{resolved_player}'."
                )
            exp = self._row_to_experiment_dict(row)

        if exp["latest_result"] is None:
            executed = execute_experiment_config(exp["config"])
            clean = {
                k: v for k, v in executed.items() if not k.startswith("_")
            }
            clean["executed_at"] = _utc_iso(clean["executed_at"])
            exp["latest_result"] = clean
            exp["run_history"].append(
                {
                    "run_number": len(exp["run_history"]) + 1,
                    "executed_at": clean["executed_at"],
                    "depth": clean["circuit"]["total_depth"],
                    "gate_count": clean["circuit"]["gate_count"],
                    "purity": clean["final_state"]["purity"],
                    "is_pure": clean["final_state"]["is_pure"],
                    "measurement_basis": exp["config"]["measurement_basis"],
                    "shots": exp["config"]["shots"],
                    "noise_enabled": exp["config"]["noise"]["enabled"],
                }
            )
            self.save_experiment_record(
                experiment_id=exp["experiment_id"],
                player_id=resolved_player,
                name=exp["name"],
                description=exp["description"],
                config=exp["config"],
                latest_result=clean,
                run_history=exp["run_history"],
                created_at=exp["created_at"],
            )

        res = exp["latest_result"]
        cfg = exp["config"]
        circuit = res["circuit"]
        final_state = res["final_state"]
        measurement = res["measurement"]
        noise_cfg = cfg["noise"]
        noise_summary = res.get("noise_summary")
        bloch_states = res.get("qubit_bloch_states", [])

        initial_quantum_state = [
            {
                "qubit": f"q{idx}",
                "state_id": st,
                "label": SUPPORTED_INITIAL_STATES.get(st, {}).get("label", f"|{st}⟩"),
                "description": SUPPORTED_INITIAL_STATES.get(st, {}).get("description", ""),
            }
            for idx, st in enumerate(cfg["initial_states"])
        ]

        noise_channel_key = noise_cfg["channel"]
        noise_meta = NOISE_CHANNELS.get(noise_channel_key, {})
        noise_configuration = {
            "enabled": bool(noise_cfg["enabled"]),
            "channel": noise_channel_key if noise_cfg["enabled"] else None,
            "channel_name": noise_meta.get("name") if noise_cfg["enabled"] else "Ideal (No Noise)",
            "probability": float(noise_cfg["probability"]) if noise_cfg["enabled"] else 0.0,
            "state_fidelity": noise_summary["state_fidelity"] if noise_summary else 1.0,
            "ideal_purity": noise_summary["ideal_purity"] if noise_summary else final_state["purity"],
            "noisy_purity": noise_summary["noisy_purity"] if noise_summary else final_state["purity"],
            "purity_drop": noise_summary["purity_drop"] if noise_summary else 0.0,
        }

        conclusions = self._build_conclusions(
            cfg=cfg,
            circuit=circuit,
            final_state=final_state,
            measurement=measurement,
            noise_configuration=noise_configuration,
            bloch_states=bloch_states,
        )

        return {
            "report_id": f"rep-{uuid4().hex[:10]}",
            "generated_at": _utc_iso(),
            "experiment_id": exp["experiment_id"],
            "player_id": resolved_player,
            "name": exp["name"],
            "description": exp["description"],
            "experiment_configuration": {
                "num_qubits": cfg["num_qubits"],
                "gate_count": circuit["gate_count"],
                "user_depth": circuit["user_depth"],
                "total_depth": circuit["total_depth"],
                "created_at": exp["created_at"],
                "executed_at": res["executed_at"],
            },
            "initial_quantum_state": initial_quantum_state,
            "circuit_operations": {
                "operations": circuit["operations"],
                "circuit_diagram": circuit["circuit_diagram"],
            },
            "measurement_settings": {
                "basis": measurement["basis"],
                "basis_description": measurement["basis_description"],
                "shots": measurement["shots"],
                "seed": cfg.get("seed"),
                "measured_qubits": measurement["measured_qubits"],
                "measured_qubit_labels": measurement["measured_qubit_labels"],
                "sampler_backend": measurement["sampler_backend"],
            },
            "noise_configuration": noise_configuration,
            "theoretical_probabilities": measurement["theoretical_probabilities"],
            "observed_measurement_results": {
                "outcomes": measurement["outcomes"],
                "observed_counts": measurement["observed_counts"],
                "observed_frequencies": measurement["observed_frequencies"],
                "total_variation_distance": measurement["total_variation_distance"],
                "max_abs_error": measurement["max_abs_error"],
            },
            "final_state": final_state,
            "qubit_bloch_states": bloch_states,
            "conclusions": conclusions,
        }

    def _build_conclusions(
        self,
        *,
        cfg: dict[str, Any],
        circuit: dict[str, Any],
        final_state: dict[str, Any],
        measurement: dict[str, Any],
        noise_configuration: dict[str, Any],
        bloch_states: list[dict[str, Any]],
    ) -> list[str]:
        """Derive factual conclusions directly from computed Qiskit execution data."""
        conclusions: list[str] = []
        purity = float(final_state["purity"])
        is_pure = bool(final_state["is_pure"])
        outcomes = measurement["outcomes"]
        tvd = float(measurement["total_variation_distance"])
        shots = int(measurement["shots"])
        basis = measurement["basis"]

        if is_pure:
            conclusions.append(
                f"The final {cfg['num_qubits']}-qubit state is a coherent pure state "
                f"(Purity Tr(ρ²) = {purity:.4f}, Norm = {final_state['norm']:.4f}) "
                f"after {circuit['gate_count']} gate(s) at circuit depth {circuit['total_depth']}."
            )
        else:
            conclusions.append(
                f"Noise transformed the final state into a mixed density matrix "
                f"(Purity Tr(ρ²) = {purity:.4f}, Fidelity = {noise_configuration['state_fidelity']:.4f}, "
                f"Purity Drop = {noise_configuration['purity_drop']:.4f}) under "
                f"{noise_configuration['channel_name']} (p={noise_configuration['probability']:.2f})."
            )

        if cfg["num_qubits"] >= 2 and is_pure:
            entangled_qubits = [
                qb["qubit_label"]
                for qb in bloch_states
                if float(qb["purity"]) < 1.0 - 1e-6
            ]
            if entangled_qubits:
                conclusions.append(
                    f"Multi-qubit entanglement confirmed: global purity is 1.0000 while reduced "
                    f"single-qubit purity dropped below 1.0 on {', '.join(entangled_qubits)}."
                )
            else:
                conclusions.append(
                    "All single-qubit reduced purities equal 1.0000, confirming a separable (non-entangled) product state."
                )

        if outcomes:
            dominant = max(outcomes, key=lambda o: float(o["theoretical_probability"]))
            conclusions.append(
                f"In the {basis}-basis across {shots:,} shots ({measurement['sampler_backend']}), "
                f"the highest-probability outcome was {dominant['ket']} "
                f"(Theoretical: {dominant['theoretical_probability']*100:.2f}%, "
                f"Observed: {dominant['observed_frequency']*100:.2f}% [{dominant['observed_count']}/{shots}])."
            )

        conclusions.append(
            f"Statistical agreement between theoretical Born-rule probabilities and sampled shots "
            f"yielded Total Variation Distance = {tvd:.4f} and Max Abs Error = {measurement['max_abs_error']:.4f}."
        )
        return conclusions

    def export_experiment_report_csv(
        self,
        experiment_id: str,
        player_id: str | None = None,
    ) -> str:
        """Render an experiment report as structured CSV text."""
        report = self.generate_experiment_report(experiment_id, player_id=player_id)
        buf = io.StringIO()
        writer = csv.writer(buf)

        writer.writerow(["Section", "Field", "Value"])
        writer.writerow(["Report", "Report ID", report["report_id"]])
        writer.writerow(["Report", "Generated At", report["generated_at"]])
        writer.writerow(["Report", "Experiment ID", report["experiment_id"]])
        writer.writerow(["Report", "Player ID", report["player_id"]])
        writer.writerow(["Report", "Name", report["name"]])
        writer.writerow(["Report", "Description", report["description"]])

        cfg = report["experiment_configuration"]
        writer.writerow(["Configuration", "Qubits", cfg["num_qubits"]])
        writer.writerow(["Configuration", "Gate Count", cfg["gate_count"]])
        writer.writerow(["Configuration", "User Depth", cfg["user_depth"]])
        writer.writerow(["Configuration", "Total Depth", cfg["total_depth"]])
        writer.writerow(["Configuration", "Executed At", cfg["executed_at"]])

        for st in report["initial_quantum_state"]:
            writer.writerow(["Initial State", st["qubit"], f"{st['state_id']} ({st['label']})"])

        for op in report["circuit_operations"]["operations"]:
            target_desc = (
                f"{op['control_label']} -> {op['target_label']}"
                if op["control_label"]
                else op["target_label"]
            )
            writer.writerow(["Circuit Operation", f"Step {op['step']}: {op['gate']}", target_desc])

        ms = report["measurement_settings"]
        writer.writerow(["Measurement", "Basis", ms["basis"]])
        writer.writerow(["Measurement", "Shots", ms["shots"]])
        writer.writerow(["Measurement", "Seed", ms["seed"]])
        writer.writerow(["Measurement", "Measured Qubits", ", ".join(ms["measured_qubit_labels"])])
        writer.writerow(["Measurement", "Sampler Backend", ms["sampler_backend"]])

        nc = report["noise_configuration"]
        writer.writerow(["Noise", "Enabled", nc["enabled"]])
        writer.writerow(["Noise", "Channel", nc["channel_name"]])
        writer.writerow(["Noise", "Probability", nc["probability"]])
        writer.writerow(["Noise", "State Fidelity", nc["state_fidelity"]])
        writer.writerow(["Noise", "Purity Drop", nc["purity_drop"]])

        fs = report["final_state"]
        writer.writerow(["Final State", "Type", fs["state_type"]])
        writer.writerow(["Final State", "Is Pure", fs["is_pure"]])
        writer.writerow(["Final State", "Purity", fs["purity"]])

        obs = report["observed_measurement_results"]
        writer.writerow(["Metrics", "Total Variation Distance", obs["total_variation_distance"]])
        writer.writerow(["Metrics", "Max Abs Error", obs["max_abs_error"]])

        for idx, concl in enumerate(report["conclusions"], start=1):
            writer.writerow(["Conclusion", f"#{idx}", concl])

        writer.writerow([])
        writer.writerow(
            ["Outcome Ket", "Binary", "Theoretical Probability", "Observed Count", "Observed Frequency", "Abs Difference"]
        )
        for o in obs["outcomes"]:
            writer.writerow(
                [
                    o["ket"],
                    o["binary"],
                    f"{o['theoretical_probability']:.6f}",
                    o["observed_count"],
                    f"{o['observed_frequency']:.6f}",
                    f"{o['abs_difference']:.6f}",
                ]
            )

        return buf.getvalue()

    def export_experiment_report_pdf(
        self,
        experiment_id: str,
        player_id: str | None = None,
    ) -> bytes:
        """Render an experiment report with embedded probability chart as valid PDF bytes."""
        report = self.generate_experiment_report(experiment_id, player_id=player_id)
        pdf = _SimplePdfBuilder()

        cfg = report["experiment_configuration"]
        ms = report["measurement_settings"]
        nc = report["noise_configuration"]
        fs = report["final_state"]
        obs = report["observed_measurement_results"]

        pdf.draw_header_banner(
            f"Quantum Experiment Report: {report['name']}",
            f"Report {report['report_id']} | Experiment {report['experiment_id']} | Player {report['player_id']}",
        )

        if report["description"]:
            pdf.draw_text_line(f"Notes: {report['description']}", leading=14)

        pdf.draw_section_heading("1. Experiment Configuration & Measurement Settings")
        pdf.draw_text_line(
            f"Qubits: {cfg['num_qubits']} | Gates: {cfg['gate_count']} | Circuit Depth: {cfg['total_depth']} | Executed: {cfg['executed_at']}"
        )
        pdf.draw_text_line(
            f"Measurement Basis: {ms['basis']} ({ms['basis_description']}) | Shots: {ms['shots']} | Backend: {ms['sampler_backend']}"
        )
        pdf.draw_text_line(
            f"Final State: {'Pure Statevector' if fs['is_pure'] else 'Mixed Density Matrix'} | Purity Tr(rho^2) = {fs['purity']:.4f} | TVD = {obs['total_variation_distance']:.4f}"
        )

        pdf.draw_section_heading("2. Initial Quantum State & Noise Configuration")
        init_str = ", ".join(
            f"{st['qubit']}={st['label']}" for st in report["initial_quantum_state"]
        )
        pdf.draw_text_line(f"Initial State: {init_str}")
        if nc["enabled"]:
            pdf.draw_text_line(
                f"Noise Channel: {nc['channel_name']} (p={nc['probability']:.2f}) | State Fidelity = {nc['state_fidelity']:.4f} | Purity Drop = {nc['purity_drop']:.4f}"
            )
        else:
            pdf.draw_text_line("Noise Channel: Ideal execution (no hardware noise enabled).")

        pdf.draw_section_heading("3. Circuit Operations & Qiskit Diagram")
        ops = report["circuit_operations"]["operations"]
        if not ops:
            pdf.draw_text_line("No user gates applied (direct state preparation and measurement).")
        else:
            op_summary = " -> ".join(
                f"{op['gate']}({op['control_label']},{op['target_label']})"
                if op["control_label"]
                else f"{op['gate']}({op['target_label']})"
                for op in ops
            )
            pdf.draw_text_line(f"Gate Sequence: {op_summary}")
        pdf.draw_mono_block(report["circuit_operations"]["circuit_diagram"])

        pdf.draw_section_heading("4. Theoretical vs Observed Measurement Chart")
        pdf.draw_probability_chart(obs["outcomes"])

        pdf.draw_section_heading("5. Experiment Conclusions")
        for idx, concl in enumerate(report["conclusions"], start=1):
            pdf.draw_text_line(f"{idx}. {concl}", indent=4.0)

        return pdf.build_bytes()
