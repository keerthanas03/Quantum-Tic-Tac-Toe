import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  createRoom,
  fetchRoomSnapshot,
  getRoomWebSocketUrl,
  joinRoom,
} from '../api';
import BoardCell, { toSubscript } from './BoardCell';
import CollapseBanner from './CollapseBanner';
import EntanglementGraph from './EntanglementGraph';
import EventLog from './EventLog';

const ROOM_STORAGE_KEY = 'qttt_multiplayer_room';

function readStoredRoom() {
  try {
    const raw = sessionStorage.getItem(ROOM_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export default function MultiplayerLobby({ onBackToBoard }) {
  const [credentials, setCredentials] = useState(readStoredRoom);
  const [roomData, setRoomData] = useState(null);
  const [gameState, setGameState] = useState(null);

  const [createMode, setCreateMode] = useState('quantum');
  const [createName, setCreateName] = useState('');
  const [joinCode, setJoinCode] = useState('');
  const [joinName, setJoinName] = useState('');

  const [connStatus, setConnStatus] = useState('disconnected'); // disconnected | connecting | connected | reconnecting
  const [selectedCell, setSelectedCell] = useState(null);
  const [hoveredCell, setHoveredCell] = useState(null);
  const [bannerCollapse, setBannerCollapse] = useState(null);
  const [copiedCode, setCopiedCode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const wsRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const intentionalCloseRef = useRef(false);
  const lastMoveCountRef = useRef(0);

  const clearRoomSession = useCallback(() => {
    intentionalCloseRef.current = true;
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.close(1000, 'Left room');
      wsRef.current = null;
    }
    sessionStorage.removeItem(ROOM_STORAGE_KEY);
    setCredentials(null);
    setRoomData(null);
    setGameState(null);
    setSelectedCell(null);
    setBannerCollapse(null);
    setConnStatus('disconnected');
  }, []);

  const connectWebSocket = useCallback((creds) => {
    if (!creds?.roomCode || !creds?.playerToken) return;

    intentionalCloseRef.current = false;
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }

    setConnStatus((prev) => (prev === 'connected' ? 'connected' : 'connecting'));
    const ws = new WebSocket(getRoomWebSocketUrl(creds.roomCode, creds.playerToken));
    wsRef.current = ws;

    ws.onopen = () => {
      setConnStatus('connected');
      setErrorMsg('');
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === 'room_state') {
          setRoomData(msg.room);
          setGameState(msg.game_state);
          setSelectedCell(null);

          if (
            msg.game_state?.last_collapse &&
            msg.game_state?.move_count !== lastMoveCountRef.current
          ) {
            setBannerCollapse(msg.game_state.last_collapse);
          } else if (msg.game_state?.move_count === 0) {
            setBannerCollapse(null);
          }
          lastMoveCountRef.current = msg.game_state?.move_count ?? 0;
        } else if (msg.type === 'error') {
          setErrorMsg(msg.detail || 'Server rejected action.');
        }
      } catch {
        // Ignore malformed frames
      }
    };

    ws.onclose = (ev) => {
      if (wsRef.current === ws) {
        wsRef.current = null;
      }
      if (intentionalCloseRef.current || ev.code === 1008) {
        setConnStatus('disconnected');
        if (ev.code === 1008) {
          setErrorMsg('Room expired or unauthorized. Please create or join a room.');
          sessionStorage.removeItem(ROOM_STORAGE_KEY);
          setCredentials(null);
        }
        return;
      }
      setConnStatus('reconnecting');
      reconnectTimerRef.current = setTimeout(() => {
        connectWebSocket(creds);
      }, 1500);
    };

    ws.onerror = () => {
      // onclose handles reconnection
    };
  }, []);

  // On mount or credential change, verify room via REST and open WebSocket
  useEffect(() => {
    if (!credentials) return undefined;
    let cancelled = false;

    fetchRoomSnapshot(credentials.roomCode, credentials.playerToken)
      .then((snap) => {
        if (cancelled) return;
        setRoomData(snap.room);
        setGameState(snap.game_state);
        lastMoveCountRef.current = snap.game_state?.move_count ?? 0;
        connectWebSocket(credentials);
      })
      .catch(() => {
        if (cancelled) return;
        sessionStorage.removeItem(ROOM_STORAGE_KEY);
        setCredentials(null);
        setConnStatus('disconnected');
      });

    return () => {
      cancelled = true;
      intentionalCloseRef.current = true;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close(1000, 'Unmount');
        wsRef.current = null;
      }
    };
  }, [credentials, connectWebSocket]);

  const handleCreateRoom = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await createRoom({ mode: createMode, playerName: createName });
      const creds = {
        roomCode: res.room_code,
        playerSymbol: res.player_symbol,
        playerToken: res.player_token,
      };
      sessionStorage.setItem(ROOM_STORAGE_KEY, JSON.stringify(creds));
      setRoomData(res.room);
      setGameState(res.game_state);
      setCredentials(creds);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create room.');
    } finally {
      setBusy(false);
    }
  };

  const handleJoinRoom = async (e) => {
    e.preventDefault();
    const code = joinCode.trim().toUpperCase();
    if (!code) {
      setErrorMsg('Please enter a room code.');
      return;
    }
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await joinRoom(code, joinName);
      const creds = {
        roomCode: res.room_code,
        playerSymbol: res.player_symbol,
        playerToken: res.player_token,
      };
      sessionStorage.setItem(ROOM_STORAGE_KEY, JSON.stringify(creds));
      setRoomData(res.room);
      setGameState(res.game_state);
      setCredentials(creds);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to join room.');
    } finally {
      setBusy(false);
    }
  };

  const sendWsPayload = (payload) => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      setErrorMsg('WebSocket is not connected yet. Reconnecting…');
      return false;
    }
    wsRef.current.send(JSON.stringify(payload));
    return true;
  };

  const handleSelectCell = (cellIndex) => {
    if (!gameState || !roomData || !credentials) return;
    if (!roomData.has_opponent || gameState.game_over) return;
    if (gameState.current_player !== credentials.playerSymbol) {
      setErrorMsg(`Wait for Player ${gameState.current_player} to move.`);
      return;
    }
    if (gameState.classical_marks[cellIndex] !== null) return;

    setErrorMsg('');

    if (roomData.mode === 'classical') {
      sendWsPayload({
        type: 'move',
        cell: cellIndex,
        expected_move_count: gameState.move_count,
      });
      return;
    }

    if (selectedCell === cellIndex) {
      setSelectedCell(null);
      return;
    }

    if (selectedCell === null) {
      setSelectedCell(cellIndex);
      return;
    }

    const firstCell = selectedCell;
    setSelectedCell(null);
    sendWsPayload({
      type: 'move',
      cell_a: firstCell,
      cell_b: cellIndex,
      expected_move_count: gameState.move_count,
    });
  };

  const handleRematch = () => {
    setErrorMsg('');
    sendWsPayload({ type: 'rematch' });
  };

  const handleCopyCode = async () => {
    if (!credentials?.roomCode) return;
    try {
      await navigator.clipboard.writeText(credentials.roomCode);
      setCopiedCode(true);
      setTimeout(() => setCopiedCode(false), 1800);
    } catch {
      // Clipboard API unavailable
    }
  };

  const entangledPartnerSet = useMemo(() => {
    if (hoveredCell === null || !gameState?.quantum_marks) return new Set();
    return new Set((gameState.quantum_marks[hoveredCell] || []).map((m) => m.paired_cell));
  }, [hoveredCell, gameState]);

  const winningSet = useMemo(
    () => new Set(gameState?.winning_line || []),
    [gameState?.winning_line]
  );

  // Lobby View when not inside a room
  if (!credentials) {
    return (
      <div className="flex flex-col gap-5">
        <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-4">
          <div>
            <h2 className="text-lg sm:text-xl font-bold text-slate-900">
              Real-Time Multiplayer Lobby
            </h2>
            <p className="text-xs text-slate-600">
              Create a private room or join with a 6-character code to play live over WebSockets.
            </p>
          </div>
          <button
            type="button"
            onClick={onBackToBoard}
            className="rounded-xl border border-sky-200 bg-white/80 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
          >
            ← Local Play Board
          </button>
        </div>

        {errorMsg && (
          <div
            role="alert"
            className="glass-card rounded-2xl border-rose-300 bg-rose-100/80 px-4 py-3 text-sm text-rose-900"
          >
            {errorMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {/* Create Room */}
          <form
            onSubmit={handleCreateRoom}
            className="glass-panel rounded-3xl p-6 space-y-4"
          >
            <div>
              <span className="rounded-full border border-sky-400/60 bg-sky-100/85 px-2.5 py-0.5 text-[11px] font-semibold text-sky-800">
                Host as Player X
              </span>
              <h3 className="mt-2 text-xl font-bold text-slate-900">Create Private Room</h3>
              <p className="mt-1 text-xs text-slate-600">
                Generates a unique 6-character room code and authenticates you as Player X.
              </p>
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-700">
                Display Name (optional)
              </label>
              <input
                type="text"
                maxLength={32}
                placeholder="Player X"
                value={createName}
                onChange={(e) => setCreateName(e.target.value)}
                className="w-full rounded-xl border border-sky-200 bg-white/85 px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-sky-400 focus:outline-none"
              />
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-700">Game Mode</label>
              <div className="grid grid-cols-2 gap-2">
                {['quantum', 'classical'].map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setCreateMode(m)}
                    className={`rounded-xl border px-3 py-2 text-xs font-semibold capitalize transition cursor-pointer ${
                      createMode === m
                        ? 'border-sky-500 bg-sky-100/90 text-sky-900'
                        : 'border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
                    }`}
                  >
                    {m} Tic-Tac-Toe
                  </button>
                ))}
              </div>
            </div>

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-3 text-sm font-bold text-white shadow-md shadow-sky-500/20 transition hover:brightness-105 disabled:opacity-50 cursor-pointer"
            >
              {busy ? 'Creating Room…' : 'Create Room'}
            </button>
          </form>

          {/* Join Room */}
          <form
            onSubmit={handleJoinRoom}
            className="glass-panel rounded-3xl p-6 space-y-4"
          >
            <div>
              <span className="rounded-full border border-indigo-400/60 bg-indigo-100/85 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-800">
                Join as Player O
              </span>
              <h3 className="mt-2 text-xl font-bold text-slate-900">Join Existing Room</h3>
              <p className="mt-1 text-xs text-slate-600">
                Enter the 6-character code shared by the host to join as Player O.
              </p>
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-700">Room Code</label>
              <input
                type="text"
                maxLength={8}
                placeholder="e.g. A7K9QP"
                value={joinCode}
                onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                className="w-full rounded-xl border border-sky-200 bg-white/85 px-3.5 py-2 font-mono text-base font-bold uppercase tracking-widest text-slate-900 placeholder:text-slate-400 focus:border-indigo-400 focus:outline-none"
              />
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-700">
                Display Name (optional)
              </label>
              <input
                type="text"
                maxLength={32}
                placeholder="Player O"
                value={joinName}
                onChange={(e) => setJoinName(e.target.value)}
                className="w-full rounded-xl border border-sky-200 bg-white/85 px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-400 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-gradient-to-r from-indigo-500 to-sky-500 px-5 py-3 text-sm font-bold text-white shadow-md shadow-indigo-500/20 transition hover:brightness-105 disabled:opacity-50 cursor-pointer"
            >
              {busy ? 'Joining…' : 'Join Room'}
            </button>
          </form>
        </div>
      </div>
    );
  }

  // Active Room View
  const mySymbol = credentials.playerSymbol;
  const oppSymbol = mySymbol === 'X' ? 'O' : 'X';
  const playerX = roomData?.players?.X;
  const playerO = roomData?.players?.O;
  const isMyTurn =
    Boolean(roomData?.has_opponent) &&
    !gameState?.game_over &&
    gameState?.current_player === mySymbol;
  const rematchVotes = roomData?.rematch_votes || [];
  const iVotedRematch = rematchVotes.includes(mySymbol);
  const oppVotedRematch = rematchVotes.includes(oppSymbol);

  return (
    <div className="flex flex-col gap-5">
      {/* Room Status Bar */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-4">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <div className="text-[11px] uppercase tracking-wider text-slate-500">Room Code</div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-2xl font-bold tracking-widest text-sky-800">
                {credentials.roomCode}
              </span>
              <button
                type="button"
                onClick={handleCopyCode}
                className="rounded-xl border border-sky-200 bg-white/80 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
              >
                {copiedCode ? 'Copied!' : 'Copy'}
              </button>
            </div>
          </div>

          <span className="rounded-full border border-sky-200 bg-white/80 px-2.5 py-1 text-xs font-semibold uppercase text-slate-700">
            {roomData?.mode || 'quantum'} mode
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Connection Status */}
          <span
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold ${
              connStatus === 'connected'
                ? 'border-teal-400/65 bg-teal-100/85 text-teal-800'
                : connStatus === 'reconnecting' || connStatus === 'connecting'
                ? 'border-amber-400/65 bg-amber-100/85 text-amber-800'
                : 'border-rose-400/65 bg-rose-100/85 text-rose-800'
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                connStatus === 'connected'
                  ? 'bg-teal-500'
                  : connStatus === 'reconnecting' || connStatus === 'connecting'
                  ? 'bg-amber-500 animate-pulse'
                  : 'bg-rose-500'
              }`}
            />
            {connStatus === 'connected'
              ? 'Live Connected'
              : connStatus === 'reconnecting'
              ? 'Reconnecting…'
              : connStatus === 'connecting'
              ? 'Connecting…'
              : 'Disconnected'}
          </span>

          <button
            type="button"
            onClick={clearRoomSession}
            className="rounded-xl border border-rose-300 bg-rose-100/80 px-3.5 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100 cursor-pointer"
          >
            Leave Room
          </button>
        </div>
      </div>

      {/* Player Indicators */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {[
          { sym: 'X', slot: playerX, accent: 'cyan' },
          { sym: 'O', slot: playerO, accent: 'fuchsia' },
        ].map(({ sym, slot, accent }) => {
          const isTurn =
            roomData?.has_opponent && !gameState?.game_over && gameState?.current_player === sym;
          const isMe = mySymbol === sym;
          return (
            <div
              key={sym}
              className={`glass-panel flex items-center justify-between rounded-2xl px-4 py-3 transition ${
                isTurn
                  ? accent === 'cyan'
                    ? 'border-sky-400 bg-sky-100/80 shadow-sm'
                    : 'border-indigo-400 bg-indigo-100/80 shadow-sm'
                  : ''
              }`}
            >
              <div className="flex items-center gap-3">
                <span
                  className={`flex h-9 w-9 items-center justify-center rounded-xl font-bold ${
                    accent === 'cyan'
                      ? 'bg-sky-100 text-sky-800 border border-sky-400/60'
                      : 'bg-indigo-100 text-indigo-800 border border-indigo-400/60'
                  }`}
                >
                  {sym}
                </span>
                <div>
                  <div className="text-sm font-bold text-slate-900">
                    {slot ? slot.player_name : 'Waiting for opponent…'}{' '}
                    {isMe && <span className="text-xs font-normal text-sky-700">(You)</span>}
                  </div>
                  <div className="flex items-center gap-1.5 text-xs text-slate-600">
                    <span
                      className={`h-2 w-2 rounded-full ${
                        !slot
                          ? 'bg-slate-400'
                          : slot.connected
                          ? 'bg-teal-500'
                          : 'bg-amber-500 animate-pulse'
                      }`}
                    />
                    {!slot ? 'Empty slot' : slot.connected ? 'Online' : 'Disconnected'}
                  </div>
                </div>
              </div>

              {isTurn && (
                <span className="rounded-full bg-white/90 border border-sky-200 px-2.5 py-1 text-[11px] font-semibold text-slate-800">
                  {isMe ? 'Your Turn' : 'Their Turn'}
                </span>
              )}
            </div>
          );
        })}
      </div>

      {/* Waiting for Opponent Banner */}
      {roomData?.status === 'waiting_for_opponent' && (
        <div className="glass-card rounded-2xl border-amber-300 bg-amber-50/85 px-4 py-3 text-sm text-amber-950">
          <strong>Waiting for Opponent:</strong> Share room code{' '}
          <code className="rounded bg-white px-2 py-0.5 font-mono font-bold text-sky-800">
            {credentials.roomCode}
          </code>{' '}
          with a second player to begin.
        </div>
      )}

      {roomData?.status === 'player_disconnected' && (
        <div className="glass-card rounded-2xl border-amber-300 bg-amber-50/85 px-4 py-3 text-sm text-amber-950">
          Opponent disconnected — waiting for them to reconnect to room{' '}
          <code className="font-mono font-bold">{credentials.roomCode}</code>.
        </div>
      )}

      {errorMsg && (
        <div
          role="alert"
          className="glass-card rounded-2xl border-rose-300 bg-rose-100/80 px-4 py-3 text-sm text-rose-900"
        >
          {errorMsg}
        </div>
      )}

      <CollapseBanner collapse={bannerCollapse} onDismiss={() => setBannerCollapse(null)} />

      {/* Game Over / Rematch Banner */}
      {gameState?.game_over && (
        <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-2xl border-teal-300 bg-teal-50/85 px-5 py-3.5">
          <div>
            <div className="text-base font-bold text-slate-900">
              {gameState.winner === 'DRAW'
                ? "It's a Draw!"
                : `Player ${gameState.winner} Wins!${
                    gameState.winner === mySymbol ? ' (You win!)' : ''
                  }`}
            </div>
            <div className="text-xs text-teal-900">
              {oppVotedRematch && !iVotedRematch
                ? 'Your opponent requested a rematch — click Accept Rematch to reset.'
                : iVotedRematch && !oppVotedRematch
                ? 'Rematch requested — waiting for opponent confirmation (1/2).'
                : 'Ready for another round?'}
            </div>
          </div>

          <button
            type="button"
            onClick={handleRematch}
            disabled={iVotedRematch}
            className="rounded-xl bg-gradient-to-r from-sky-500 to-teal-500 px-4 py-2 text-xs font-bold text-white shadow-sm transition hover:brightness-105 disabled:opacity-50 cursor-pointer"
          >
            {iVotedRematch
              ? 'Waiting for Opponent…'
              : oppVotedRematch
              ? 'Accept Rematch'
              : 'Request Rematch'}
          </button>
        </div>
      )}

      {/* Synchronized Board + Graph/Log */}
      {gameState && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-start">
          <div className="flex flex-col gap-4 lg:col-span-7">
            <div className="glass-panel rounded-2xl px-4 py-2.5 text-xs text-slate-700">
              {!roomData?.has_opponent ? (
                <span>Waiting for Player O to join…</span>
              ) : gameState.game_over ? (
                <span>{gameState.last_event}</span>
              ) : !isMyTurn ? (
                <span>
                  Waiting for <strong>Player {gameState.current_player}</strong> to make a move…
                </span>
              ) : roomData.mode === 'classical' ? (
                <span>
                  Your turn (<strong>{mySymbol}</strong>): Click <strong>1</strong> empty cell.
                </span>
              ) : selectedCell !== null ? (
                <span>
                  Cell <strong>#{selectedCell}</strong> selected — click a second empty cell for{' '}
                  <span className="font-mono font-bold text-sky-800">
                    {mySymbol}
                    {toSubscript(gameState.move_count + 1)}
                  </span>
                  .
                </span>
              ) : (
                <span>
                  Your turn (<strong>{mySymbol}</strong>): Click <strong>2</strong> non-collapsed
                  cells to place{' '}
                  <span className="font-mono font-bold text-sky-800">
                    {mySymbol}
                    {toSubscript(gameState.move_count + 1)}
                  </span>
                  .
                </span>
              )}
            </div>

            <div className="glass-panel w-full rounded-3xl p-4 sm:p-5">
              <div className="mx-auto grid w-full max-w-[500px] grid-cols-3 gap-3 sm:gap-4">
                {Array.from({ length: 9 }, (_, index) => (
                  <BoardCell
                    key={index}
                    index={index}
                    classicalMark={gameState.classical_marks[index]}
                    quantumMarks={gameState.quantum_marks[index] || []}
                    isSelected={selectedCell === index}
                    isEntangledHighlight={entangledPartnerSet.has(index)}
                    isCollapsedFlash={Boolean(
                      gameState.last_collapse?.collapsed_cells?.[index]
                    )}
                    isWinningCell={winningSet.has(index)}
                    disabled={!isMyTurn}
                    currentPlayer={gameState.current_player}
                    onSelect={handleSelectCell}
                    onHoverCell={setHoveredCell}
                  />
                ))}
              </div>
            </div>

            {gameState.event_log && <EventLog events={gameState.event_log} />}
          </div>

          <div className="lg:col-span-5">
            {roomData?.mode === 'quantum' ? (
              <div className="glass-panel rounded-3xl p-4 sm:p-5">
                <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Live Room Entanglement Graph
                </h3>
                <EntanglementGraph
                  nodes={gameState.graph?.nodes || []}
                  edges={gameState.graph?.edges || []}
                  collapsingEdges={[]}
                  collapseNodes={[]}
                />
              </div>
            ) : (
              <div className="glass-panel rounded-3xl p-5 text-xs text-slate-700 space-y-2">
                <h3 className="text-sm font-bold uppercase tracking-wider text-teal-800">
                  Classical Multiplayer Room
                </h3>
                <p>
                  Synchronized deterministic 3×3 room over WebSockets. Moves are validated
                  server-side with strict turn order and secret player tokens.
                </p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
