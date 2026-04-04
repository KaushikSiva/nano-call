const API_BASE = '/ui-api';

async function fetchJson(path, options = {}) {
  const config = {
    method: options.method || 'GET',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    credentials: 'same-origin',
  };
  if (options.body !== undefined) {
    config.body = typeof options.body === 'string' ? options.body : JSON.stringify(options.body);
  }

  const res = await fetch(`${API_BASE}${path}`, config);
  const text = await res.text();
  const payload = text ? safeJsonParse(text) : {};

  if (!res.ok) {
    const detail = payload?.detail || `HTTP ${res.status}`;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return payload;
}

function safeJsonParse(text) {
  try {
    return JSON.parse(text);
  } catch {
    return { detail: text };
  }
}

function statusClass(status) {
  const s = String(status || '').toLowerCase();
  if (s === 'in_progress' || s === 'ringing' || s === 'dialing') return 'live';
  if (s === 'completed') return 'good';
  if (s === 'failed' || s === 'busy' || s === 'no_answer' || s === 'canceled') return 'bad';
  return 'neutral';
}

let allCalls = [];

function renderCalls(items) {
  const tbody = document.querySelector('#calls-table tbody');
  if (!tbody) return;

  const q = (document.getElementById('search-filter')?.value || '').trim().toLowerCase();
  const filtered = items.filter((c) => {
    if (!q) return true;
    return [c.id, c.to_number, c.from_number, c.status].join(' ').toLowerCase().includes(q);
  });

  tbody.innerHTML = '';
  for (const c of filtered) {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><a href="/calls/${c.id}"><code>${c.id.slice(0, 8)}</code></a></td>
      <td><span class="status-pill ${statusClass(c.status)}">${c.status}</span></td>
      <td>${c.direction}</td>
      <td>${c.to_number}</td>
      <td>${c.from_number}</td>
      <td>${new Date(c.created_at).toLocaleString()}</td>
    `;
    tbody.appendChild(tr);
  }

  const total = filtered.length;
  const live = filtered.filter((c) => ['in_progress', 'ringing', 'dialing'].includes(c.status)).length;
  const totalEl = document.getElementById('metric-total');
  const liveEl = document.getElementById('metric-live');
  if (totalEl) totalEl.textContent = String(total);
  if (liveEl) liveEl.textContent = String(live);
}

async function loadCalls() {
  const status = document.getElementById('status-filter')?.value || '';
  const query = status ? `?status=${encodeURIComponent(status)}` : '';
  const data = await fetchJson(`/calls${query}`);
  allCalls = data.items || [];
  renderCalls(allCalls);
}

function renderCallSummary(call) {
  const node = document.getElementById('call-summary');
  if (!node) return;
  node.innerHTML = `
    <h2>Call Snapshot</h2>
    <div class="summary-grid">
      <div><span>Status</span><strong class="status-pill ${statusClass(call.status)}">${call.status}</strong></div>
      <div><span>Direction</span><strong>${call.direction}</strong></div>
      <div><span>To</span><strong>${call.to_number}</strong></div>
      <div><span>From</span><strong>${call.from_number}</strong></div>
      <div><span>Room</span><strong><code>${call.room_name}</code></strong></div>
      <div><span>Created</span><strong>${new Date(call.created_at).toLocaleString()}</strong></div>
    </div>
  `;
}

const transcriptState = {
  seen: new Map(),
};

function renderTranscript(turns) {
  const list = document.getElementById('transcript-list');
  if (!list) return;

  const sorted = [...turns].sort((a, b) => {
    if (a.start_ms !== b.start_ms) return a.start_ms - b.start_ms;
    return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
  });

  const newItems = [];
  for (const t of sorted) {
    if (transcriptState.seen.has(t.id)) continue;
    transcriptState.seen.set(t.id, t);
    newItems.push(t);
  }

  if (!newItems.length && list.children.length > 0) return;

  list.innerHTML = '';
  for (const t of sorted) {
    const li = document.createElement('li');
    const speakerClass = String(t.speaker || '').toLowerCase() === 'assistant' ? 'assistant' : 'user';
    li.className = `turn ${speakerClass}`;
    li.innerHTML = `
      <div class="turn-head">
        <strong>${t.speaker}</strong>
        <span class="meta">${new Date(t.created_at).toLocaleTimeString()}</span>
      </div>
      <div class="turn-text">${escapeHtml(t.text || '')}</div>
    `;
    list.appendChild(li);
  }

  if (newItems.length) {
    list.scrollTop = list.scrollHeight;
  }
}

function escapeHtml(text) {
  return text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function appendIngestionLog(message, level = 'info') {
  const node = document.getElementById('ingestion-log') || document.getElementById('dial-log');
  if (!node) return;
  const li = document.createElement('li');
  li.className = `log-${level}`;
  li.textContent = `[${new Date().toLocaleTimeString()}] ${message}`;
  node.prepend(li);
}

function appendDialLog(message, level = 'info') {
  const node = document.getElementById('dial-log');
  if (!node) return;
  const li = document.createElement('li');
  li.className = `log-${level}`;
  li.textContent = `[${new Date().toLocaleTimeString()}] ${message}`;
  node.prepend(li);
}

function setOverrideStatus(text) {
  const node = document.getElementById('override-status');
  if (!node) return;
  if (text && text.trim()) {
    node.className = 'override-status armed';
    node.textContent = `Override armed: ${text}`;
    return;
  }
  node.className = 'override-status idle';
  node.textContent = 'No override armed';
}

async function refreshOverrideState(callId) {
  const data = await fetchJson(`/calls/${callId}/next-turn`);
  setOverrideStatus(data.text || '');
}

async function loadCallDetail(callId) {
  const [call, transcript] = await Promise.all([
    fetchJson(`/calls/${callId}`),
    fetchJson(`/calls/${callId}/transcript`),
  ]);
  renderCallSummary(call);
  renderTranscript(transcript || []);
  await refreshOverrideState(callId);

  const refresh = document.getElementById('last-refresh');
  if (refresh) refresh.textContent = `Live stream refreshed ${new Date().toLocaleTimeString()}`;
}

function applySnapshot(snapshot) {
  if (snapshot?.call) renderCallSummary(snapshot.call);
  if (Array.isArray(snapshot?.transcript)) renderTranscript(snapshot.transcript);
  setOverrideStatus(snapshot?.override || '');
  const refresh = document.getElementById('last-refresh');
  if (refresh) refresh.textContent = `Live stream refreshed ${new Date().toLocaleTimeString()}`;
}

function startDetailStream(callId) {
  const source = new EventSource(`/ui-api/calls/${callId}/stream`);

  source.addEventListener('snapshot', (event) => {
    const payload = safeJsonParse(event.data || '{}');
    applySnapshot(payload);
  });

  source.addEventListener('error', (event) => {
    const detail = event?.data || 'stream disconnected';
    appendIngestionLog(`Stream issue: ${detail}. Reconnecting...`, 'error');
  });

  return source;
}

function bindOverrideControls(callId) {
  const form = document.getElementById('override-form');
  const text = document.getElementById('override-text');
  const clearBtn = document.getElementById('clear-override-btn');

  if (form && text) {
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const value = text.value.trim();
      if (!value) {
        appendIngestionLog('Override text is empty', 'error');
        return;
      }
      try {
        await fetchJson(`/calls/${callId}/next-turn`, { method: 'POST', body: { text: value } });
        appendIngestionLog('Override armed for next user turn', 'ok');
        await refreshOverrideState(callId);
      } catch (err) {
        appendIngestionLog(`Failed to arm override: ${err.message}`, 'error');
      }
    });
  }

  if (clearBtn) {
    clearBtn.addEventListener('click', async () => {
      try {
        await fetchJson(`/calls/${callId}/next-turn`, { method: 'DELETE' });
        appendIngestionLog('Override cleared', 'ok');
        await refreshOverrideState(callId);
      } catch (err) {
        appendIngestionLog(`Failed to clear: ${err.message}`, 'error');
      }
    });
  }

  document.querySelectorAll('.chip').forEach((button) => {
    button.addEventListener('click', () => {
      if (!text) return;
      text.value = button.getAttribute('data-snippet') || '';
      text.focus();
    });
  });
}

window.addEventListener('DOMContentLoaded', () => {
  const refreshBtn = document.getElementById('refresh-btn');
  if (refreshBtn) {
    refreshBtn.addEventListener('click', () => loadCalls().catch(console.error));
    document.getElementById('status-filter')?.addEventListener('change', () => loadCalls().catch(console.error));
    document.getElementById('search-filter')?.addEventListener('input', () => renderCalls(allCalls));
    loadCalls().catch(console.error);
    setInterval(() => loadCalls().catch(console.error), 5000);
  }

  const outboundForm = document.getElementById('outbound-form');
  if (outboundForm) {
    outboundForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      const to = document.getElementById('dial-to')?.value?.trim() || '';
      const from = document.getElementById('dial-from')?.value?.trim() || '';
      const customerName = document.getElementById('dial-customer')?.value?.trim() || '';
      const objective = document.getElementById('dial-objective')?.value?.trim() || '';
      const topic = document.getElementById('dial-topic')?.value?.trim() || '';

      if (!to) {
        appendDialLog('Destination number is required', 'error');
        return;
      }

      const context = {};
      if (customerName) context.customer_name = customerName;
      if (objective) context.objective = objective;
      if (topic) context.talking_points = topic;

      const body = {
        to,
        ...(from ? { from } : {}),
        context,
        metadata: { source: 'dashboard-ui' },
      };

      try {
        const result = await fetchJson('/calls/outbound', { method: 'POST', body });
        appendDialLog(`Call queued: ${result.call_id}`, 'ok');
        loadCalls().catch(console.error);
        setTimeout(() => {
          window.location.href = `/calls/${result.call_id}`;
        }, 350);
      } catch (err) {
        appendDialLog(`Dial failed: ${err.message}`, 'error');
      }
    });
  }

  if (window.CALL_ID) {
    bindOverrideControls(window.CALL_ID);
    loadCallDetail(window.CALL_ID).catch(console.error);
    startDetailStream(window.CALL_ID);
  }
});
