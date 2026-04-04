<svelte:options runes={false} />

<script lang="ts">
  import { onDestroy, onMount } from 'svelte';

  type TranscriptTurn = {
    id: string;
    speaker: string;
    text: string;
    created_at: string;
    start_ms: number;
  };

  type CallDetail = {
    id: string;
    status: string;
    direction: string;
    to_number: string;
    from_number: string;
    room_name: string;
    created_at: string;
  };

  export let data: { callId: string };
  const callId: string = data.callId;

  let call: CallDetail | null = null;
  let transcript: TranscriptTurn[] = [];
  let overrideText = '';
  let draftOverride = '';
  let lastRefresh = 'Waiting for stream...';
  let logs: Array<{ message: string; level: 'ok' | 'error' | 'info' }> = [];

  let stream: EventSource | null = null;

  function safeJsonParse(text: string): unknown {
    try {
      return JSON.parse(text);
    } catch {
      return { detail: text };
    }
  }

  async function fetchJson(path: string, options: RequestInit = {}): Promise<any> {
    const response = await fetch(path, {
      ...options,
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {})
      }
    });
    const text = await response.text();
    const payload = text ? safeJsonParse(text) : {};

    if (!response.ok) {
      const detail = (payload as { detail?: unknown })?.detail ?? `HTTP ${response.status}`;
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }

    return payload;
  }

  function statusClass(status: string): string {
    const s = String(status || '').toLowerCase();
    if (s === 'in_progress' || s === 'ringing' || s === 'dialing') return 'live';
    if (s === 'completed') return 'good';
    if (s === 'failed' || s === 'busy' || s === 'no_answer' || s === 'canceled') return 'bad';
    return 'neutral';
  }

  function addLog(message: string, level: 'ok' | 'error' | 'info' = 'info'): void {
    logs = [{ message: `[${new Date().toLocaleTimeString()}] ${message}`, level }, ...logs].slice(0, 30);
  }

  function applySnapshot(snapshot: { call?: CallDetail; transcript?: TranscriptTurn[]; override?: string | null }): void {
    if (snapshot.call) call = snapshot.call;
    if (Array.isArray(snapshot.transcript)) {
      transcript = [...snapshot.transcript].sort((a, b) => {
        if (a.start_ms !== b.start_ms) return a.start_ms - b.start_ms;
        return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
      });
    }
    overrideText = snapshot.override || '';
    lastRefresh = `Live stream refreshed ${new Date().toLocaleTimeString()}`;
  }

  async function loadInitial(): Promise<void> {
    const [callData, transcriptData, overrideData] = await Promise.all([
      fetchJson(`/ui-api/calls/${callId}`),
      fetchJson(`/ui-api/calls/${callId}/transcript`),
      fetchJson(`/ui-api/calls/${callId}/next-turn`)
    ]);
    applySnapshot({
      call: callData,
      transcript: transcriptData,
      override: overrideData.text || ''
    });
  }

  function startStream(): void {
    stream = new EventSource(`/ui-api/calls/${callId}/stream`);

    stream.addEventListener('snapshot', (event: MessageEvent<string>) => {
      const payload = safeJsonParse(event.data || '{}') as {
        call?: CallDetail;
        transcript?: TranscriptTurn[];
        override?: string | null;
      };
      applySnapshot(payload);
    });

    stream.addEventListener('error', () => {
      addLog('Stream connection issue. Reconnecting...', 'error');
    });
  }

  async function armOverride(): Promise<void> {
    const text = draftOverride.trim();
    if (!text) {
      addLog('Override text is empty', 'error');
      return;
    }

    try {
      await fetchJson(`/ui-api/calls/${callId}/next-turn`, {
        method: 'POST',
        body: JSON.stringify({ text })
      });
      addLog('Override armed for next user turn', 'ok');
      overrideText = text;
      draftOverride = '';
    } catch (err) {
      addLog(`Failed to arm override: ${(err as Error).message}`, 'error');
    }
  }

  async function clearOverride(): Promise<void> {
    try {
      await fetchJson(`/ui-api/calls/${callId}/next-turn`, { method: 'DELETE' });
      overrideText = '';
      addLog('Override cleared', 'ok');
    } catch (err) {
      addLog(`Failed to clear override: ${(err as Error).message}`, 'error');
    }
  }

  function setSnippet(text: string): void {
    draftOverride = text;
  }

  onMount(() => {
    loadInitial().catch((err) => addLog(`Failed to load call data: ${err.message}`, 'error'));
    startStream();
  });

  onDestroy(() => {
    if (stream) stream.close();
  });
</script>

<main class="container detail-grid">
  <section class="card transcript-panel">
    <div class="panel-head">
      <a href="/calls" class="ghost-link">Back</a>
      <h1>Call <code>{callId}</code></h1>
      <p class="subtle">{lastRefresh}</p>
    </div>

    <ul class="transcript">
      {#each transcript as turn}
        <li class={`turn ${turn.speaker?.toLowerCase() === 'assistant' ? 'assistant' : 'user'}`}>
          <div class="turn-head">
            <strong>{turn.speaker}</strong>
            <span class="meta">{new Date(turn.created_at).toLocaleTimeString()}</span>
          </div>
          <div class="turn-text">{turn.text}</div>
        </li>
      {/each}
    </ul>
  </section>

  <aside class="side-stack">
    <section class="card">
      {#if call}
        <h2>Call Snapshot</h2>
        <div class="summary-grid">
          <div><span>Status</span><strong class={`status-pill ${statusClass(call.status)}`}>{call.status}</strong></div>
          <div><span>Direction</span><strong>{call.direction}</strong></div>
          <div><span>To</span><strong>{call.to_number}</strong></div>
          <div><span>From</span><strong>{call.from_number}</strong></div>
          <div><span>Room</span><strong><code>{call.room_name}</code></strong></div>
          <div><span>Created</span><strong>{new Date(call.created_at).toLocaleString()}</strong></div>
        </div>
      {/if}
    </section>

    <section class="card">
      <div class="panel-head">
        <h2>Override Ingestion</h2>
        <p class="subtle">Inject one next-turn response. If present, it overrides LLM for the next user turn.</p>
      </div>

      <div class={`override-status ${overrideText ? 'armed' : 'idle'}`}>
        {overrideText ? `Override armed: ${overrideText}` : 'No override armed'}
      </div>

      <form class="stack" on:submit|preventDefault={armOverride}>
        <textarea bind:value={draftOverride} rows="5" maxlength="2000" placeholder="Type what the agent should say next..."></textarea>
        <div class="row">
          <button type="submit">Arm Next Turn</button>
          <button type="button" class="danger" on:click={clearOverride}>Clear</button>
        </div>
      </form>

      <div class="chips">
        <button type="button" class="chip" on:click={() => setSnippet('Thank you. I will escalate this to a specialist right now.')}>Escalate</button>
        <button type="button" class="chip" on:click={() => setSnippet('I can offer a 10 percent loyalty discount. Would you like me to apply it now?')}>Discount Offer</button>
        <button type="button" class="chip" on:click={() => setSnippet('Before I proceed, could you confirm your callback number?')}>Verify Callback</button>
      </div>

      <ul class="ingestion-log">
        {#each logs as row}
          <li class={`log-${row.level}`}>{row.message}</li>
        {/each}
      </ul>
    </section>
  </aside>
</main>
