const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const PLAYER_STORAGE_KEY = 'qttt_player_id';

export function getActivePlayerId() {
  try {
    const raw = localStorage.getItem(PLAYER_STORAGE_KEY);
    return raw && raw.trim() ? raw.trim() : 'default';
  } catch {
    return 'default';
  }
}

export function setActivePlayerId(playerId) {
  const cleaned = (playerId || '').trim() || 'default';
  try {
    localStorage.setItem(PLAYER_STORAGE_KEY, cleaned);
  } catch {
    // Ignore storage errors in restricted environments.
  }
  return cleaned;
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      'X-Player-Id': getActivePlayerId(),
      ...(options.headers || {}),
    },
    ...options,
  });

  const data = await response.json().catch(() => null);

  if (!response.ok) {
    const detail = data?.detail || `Request failed with status ${response.status}`;
    const error = new Error(detail);
    error.status = response.status;
    throw error;
  }

  return data;
}

export function createSession({
  mode = 'quantum',
  opponent = 'human',
  difficulty = 'intermediate',
  aiSeed = 42,
  gameId = null,
} = {}) {
  const payload = { mode, opponent, difficulty, ai_seed: aiSeed };
  if (gameId) payload.game_id = gameId;
  return request('/games', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchState(gameId) {
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}`);
  }
  return request('/state');
}

export function startNewGame(gameId) {
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/reset`, { method: 'POST' });
  }
  return request('/new-game', { method: 'POST' });
}

export function postMove(cellA, cellB, gameId) {
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/move`, {
      method: 'POST',
      body: JSON.stringify({ cell_a: cellA, cell_b: cellB }),
    });
  }
  return request('/move', {
    method: 'POST',
    body: JSON.stringify({ cell_a: cellA, cell_b: cellB }),
  });
}

export function postClassicalMove(cell, gameId) {
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/move`, {
      method: 'POST',
      body: JSON.stringify({ cell }),
    });
  }
  return request('/move', {
    method: 'POST',
    body: JSON.stringify({ cell }),
  });
}

export function fetchCircuit(gameId) {
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/circuit`);
  }
  return request('/circuit');
}

export function fetchQuantumState(gameId, qubits = null) {
  const query =
    Array.isArray(qubits) && qubits.length > 0
      ? `?qubits=${encodeURIComponent(qubits.join(','))}`
      : '';
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/quantum-state${query}`);
  }
  return request(`/quantum-state${query}`);
}

export function fetchBlochSphere(gameId, qubit = 0) {
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/bloch-sphere?qubit=${qubit}`);
  }
  return request(`/bloch-sphere?qubit=${qubit}`);
}

export function postBlochGateDemo(gameId, { qubit = 0, gates, baseState = 'session' }) {
  const body = JSON.stringify({
    qubit,
    gates,
    base_state: baseState,
  });
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/bloch-sphere/gate-demo`, {
      method: 'POST',
      body,
    });
  }
  return request('/bloch-sphere/gate-demo', {
    method: 'POST',
    body,
  });
}

export function fetchCircuitExecution(gameId) {
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/circuit-execution`);
  }
  return request('/circuit-execution');
}

export function fetchCircuitStep(gameId, step, qubits = null) {
  const query =
    Array.isArray(qubits) && qubits.length > 0
      ? `?qubits=${encodeURIComponent(qubits.join(','))}`
      : '';
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/circuit-execution/step/${step}${query}`);
  }
  return request(`/circuit-execution/step/${step}${query}`);
}

export function runMeasurementExperiment(gameId, { qubits = null, shots = 1000, basis = 'Z' }) {
  const body = JSON.stringify({
    qubits: Array.isArray(qubits) && qubits.length > 0 ? qubits : null,
    shots,
    basis,
  });
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/simulate-measurement`, {
      method: 'POST',
      body,
    });
  }
  return request('/simulate-measurement', {
    method: 'POST',
    body,
  });
}

export function runNoiseExperiment(
  gameId,
  {
    channel,
    probability,
    qubits = null,
    blochQubit = null,
    shots = 1000,
    seed = 42,
    source = 'session',
  }
) {
  const body = JSON.stringify({
    channel,
    probability,
    qubits: Array.isArray(qubits) && qubits.length > 0 ? qubits : null,
    bloch_qubit: blochQubit,
    shots,
    seed,
    source,
  });
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/simulate-noise`, {
      method: 'POST',
      body,
    });
  }
  return request('/simulate-noise', {
    method: 'POST',
    body,
  });
}

export function createRoom({ mode = 'quantum', playerName = '' } = {}) {
  return request('/rooms', {
    method: 'POST',
    body: JSON.stringify({
      mode,
      player_name: playerName.trim() || null,
    }),
  });
}

export function joinRoom(roomCode, playerName = '') {
  return request(`/rooms/${encodeURIComponent(roomCode.trim().toUpperCase())}/join`, {
    method: 'POST',
    body: JSON.stringify({
      player_name: playerName.trim() || null,
    }),
  });
}

export function fetchRoomSnapshot(roomCode, token) {
  return request(`/rooms/${encodeURIComponent(roomCode)}`, {
    headers: {
      'X-Player-Token': token,
    },
  });
}

export function getRoomWebSocketUrl(roomCode, token) {
  const wsBase = API_BASE_URL.replace(/^http/i, 'ws');
  return `${wsBase}/ws/rooms/${encodeURIComponent(roomCode)}?token=${encodeURIComponent(token)}`;
}

export function fetchReplays() {
  return request('/replays');
}

export function fetchReplay(gameId) {
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/replay`);
  }
  return request('/replay');
}

export function fetchReplayStart(gameId, includeQuantumState = true) {
  const query = `?include_quantum_state=${includeQuantumState ? 'true' : 'false'}`;
  if (gameId) {
    return request(`/games/${encodeURIComponent(gameId)}/replay/start${query}`);
  }
  return request(`/replay/start${query}`);
}

export function fetchReplayEvent(gameId, eventIndex, includeQuantumState = true) {
  const query = `?include_quantum_state=${includeQuantumState ? 'true' : 'false'}`;
  if (gameId) {
    return request(
      `/games/${encodeURIComponent(gameId)}/replay/events/${eventIndex}${query}`
    );
  }
  return request(`/replay/events/${eventIndex}${query}`);
}

export function fetchExperimentMetadata() {
  return request('/experiments/metadata');
}

export function previewExperimentCircuit(config) {
  return request('/experiments/preview', {
    method: 'POST',
    body: JSON.stringify(config),
  });
}

export function runAdhocExperiment(config) {
  return request('/experiments/run', {
    method: 'POST',
    body: JSON.stringify(config),
  });
}

export function listSavedExperiments() {
  return request('/experiments');
}

export function saveExperiment({ name, description = '', config, execute = true }) {
  return request('/experiments', {
    method: 'POST',
    body: JSON.stringify({ name, description, config, execute }),
  });
}

export function fetchSavedExperiment(experimentId) {
  return request(`/experiments/${encodeURIComponent(experimentId)}`);
}

export function updateSavedExperiment(experimentId, payload) {
  return request(`/experiments/${encodeURIComponent(experimentId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function executeSavedExperiment(experimentId, config = null) {
  return request(`/experiments/${encodeURIComponent(experimentId)}/execute`, {
    method: 'POST',
    body: config ? JSON.stringify(config) : undefined,
  });
}

export function compareSavedExperiments(experimentIds) {
  return request('/experiments/compare', {
    method: 'POST',
    body: JSON.stringify({ experiment_ids: experimentIds }),
  });
}

export function deleteSavedExperiment(experimentId) {
  return request(`/experiments/${encodeURIComponent(experimentId)}`, {
    method: 'DELETE',
  });
}

export function fetchLearningModules() {
  return request('/learning/modules');
}

export function fetchLearningModule(lessonId) {
  return request(`/learning/modules/${encodeURIComponent(lessonId)}`);
}

export function runLearningExperiment(
  lessonId,
  { optionId = null, shots = null, noiseProbability = null } = {}
) {
  return request(`/learning/modules/${encodeURIComponent(lessonId)}/run`, {
    method: 'POST',
    body: JSON.stringify({
      option_id: optionId,
      shots,
      noise_probability: noiseProbability,
    }),
  });
}

export function submitLearningQuiz(lessonId, selectedIndex) {
  return request(`/learning/modules/${encodeURIComponent(lessonId)}/quiz`, {
    method: 'POST',
    body: JSON.stringify({ selected_index: selectedIndex }),
  });
}

export function resetLearningProgress() {
  return request('/learning/progress/reset', {
    method: 'POST',
  });
}

function _buildAnalyticsQuery({ startDate = '', endDate = '', playerId = null } = {}) {
  const params = new URLSearchParams();
  if (startDate) params.set('start_date', startDate);
  if (endDate) params.set('end_date', endDate);
  if (playerId) params.set('player_id', playerId);
  const qs = params.toString();
  return qs ? `?${qs}` : '';
}

export function fetchAnalyticsDashboard({ startDate = '', endDate = '', playerId = null } = {}) {
  return request(`/analytics/dashboard${_buildAnalyticsQuery({ startDate, endDate, playerId })}`);
}

export function fetchReportExperiments({ startDate = '', endDate = '', playerId = null } = {}) {
  return request(`/analytics/reports${_buildAnalyticsQuery({ startDate, endDate, playerId })}`);
}

export function fetchExperimentReport(experimentId, playerId = null) {
  const qs = playerId ? `?player_id=${encodeURIComponent(playerId)}` : '';
  return request(`/analytics/reports/${encodeURIComponent(experimentId)}${qs}`);
}

export async function downloadExperimentReport(experimentId, format = 'pdf', playerId = null) {
  const resolvedPlayer = playerId || getActivePlayerId();
  const url = `${API_BASE_URL}/analytics/reports/${encodeURIComponent(experimentId)}/export?format=${encodeURIComponent(format)}`;
  const response = await fetch(url, {
    headers: {
      'X-Player-Id': resolvedPlayer,
    },
  });

  if (!response.ok) {
    const errPayload = await response.json().catch(() => null);
    throw new Error(errPayload?.detail || `Failed to export ${format.toUpperCase()} report.`);
  }

  const blob = await response.blob();
  const disposition = response.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : `experiment_report.${format}`;

  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);
  return filename;
}
