const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });

  const data = await response.json().catch(() => null);

  if (!response.ok) {
    const detail = data?.detail || `Request failed with status ${response.status}`;
    throw new Error(detail);
  }

  return data;
}

export function fetchState() {
  return request('/state');
}

export function startNewGame() {
  return request('/new-game', { method: 'POST' });
}

export function postMove(cellA, cellB) {
  return request('/move', {
    method: 'POST',
    body: JSON.stringify({ cell_a: cellA, cell_b: cellB }),
  });
}

export function fetchCircuit() {
  return request('/circuit');
}
