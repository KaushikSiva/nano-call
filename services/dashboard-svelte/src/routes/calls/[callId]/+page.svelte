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

  type EconomicsLineItem = {
    key: string;
    label: string;
    units: number;
    unit_price_usdc: number;
    subtotal_usdc: number;
  };

  type CallEconomics = {
    settlement_currency: string;
    settlement_network: string;
    settlement_mode: string;
    total_turns: number;
    user_turns: number;
    assistant_turns: number;
    transcript_characters: number;
    billable_minutes: number;
    estimated_settlements: number;
    total_estimated_usdc: number;
    breakdown: EconomicsLineItem[];
  };

  type PaymentEvent = {
    id: string;
    product_key: string;
    provider: string;
    amount_usdc: number;
    status: string;
    payer_address: string | null;
    network: string | null;
    tx_hash: string | null;
    explorer_url: string | null;
    created_at: string;
  };

  type PremiumSummaryLink = {
    checkout_url: string;
    amount_usdc: number;
  };

  export let data: { callId: string };
  const callId: string = data.callId;

  let call: CallDetail | null = null;
  let transcript: TranscriptTurn[] = [];
  let economics: CallEconomics | null = null;
  let payments: PaymentEvent[] = [];
  let premiumSummaryLink: PremiumSummaryLink | null = null;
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

  function applySnapshot(snapshot: { call?: CallDetail; transcript?: TranscriptTurn[]; override?: string | null; economics?: CallEconomics | null }): void {
    if (snapshot.call) call = snapshot.call;
    if (Array.isArray(snapshot.transcript)) {
      transcript = [...snapshot.transcript].sort((a, b) => {
        if (a.start_ms !== b.start_ms) return a.start_ms - b.start_ms;
        return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
      });
    }
    overrideText = snapshot.override || '';
    if (snapshot.economics) economics = snapshot.economics;
    lastRefresh = `Live stream refreshed ${new Date().toLocaleTimeString()}`;
  }

  async function loadInitial(): Promise<void> {
    const [callData, transcriptData, overrideData, economicsData, paymentData, premiumLinkData] = await Promise.all([
      fetchJson(`/ui-api/calls/${callId}`),
      fetchJson(`/ui-api/calls/${callId}/transcript`),
      fetchJson(`/ui-api/calls/${callId}/next-turn`),
      fetchJson(`/ui-api/calls/${callId}/economics`),
      fetchJson(`/ui-api/calls/${callId}/payments`),
      fetchJson(`/ui-api/calls/${callId}/premium-summary-link`)
    ]);
    applySnapshot({
      call: callData,
      transcript: transcriptData,
      override: overrideData.text || '',
      economics: economicsData
    });
    payments = Array.isArray(paymentData) ? paymentData : [];
    premiumSummaryLink = premiumLinkData;
  }

  function startStream(): void {
    stream = new EventSource(`/ui-api/calls/${callId}/stream`);

    stream.addEventListener('snapshot', (event: MessageEvent<string>) => {
      const payload = safeJsonParse(event.data || '{}') as {
        call?: CallDetail;
        transcript?: TranscriptTurn[];
        override?: string | null;
        economics?: CallEconomics | null;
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

  function formatUsdc(value: number): string {
    return `${Number(value || 0).toFixed(4)} USDC`;
  }

  function shortHash(value: string | null): string {
    if (!value) return 'pending';
    if (value.length <= 18) return value;
    return `${value.slice(0, 10)}...${value.slice(-8)}`;
  }

  async function triggerTaskPayment(): Promise<void> {
    try {
      await fetchJson(`/ui-api/calls/${callId}/payments/task`, { method: 'POST' });
      addLog('Task payment triggered', 'ok');
      const paymentData = await fetchJson(`/ui-api/calls/${callId}/payments`);
      payments = Array.isArray(paymentData) ? paymentData : [];
    } catch (err) {
      addLog(`Task payment failed: ${(err as Error).message}`, 'error');
    }
  }

  onMount(() => {
    loadInitial().catch((err) => addLog(`Failed to load call data: ${err.message}`, 'error'));
    startStream();
  });

  onDestroy(() => {
    if (stream) stream.close();
  });
</script>

<main class="botanical-shell">
  <div class="botanical-grain" aria-hidden="true"></div>

  <section class="botanical-case-shell">
    <header class="botanical-topbar">
      <div class="botanical-brand">
        <p class="botanical-kicker">Call case</p>
        <nav class="botanical-nav">
          <a href="/calls" class="active">Call Queue</a>
          <a href="/economy">Economy</a>
          <a href="/economy/new">New Task</a>
        </nav>
      </div>
      <a href="/logout" class="botanical-pill botanical-pill--ghost">Logout</a>
    </header>

    <section class="botanical-case-header">
      <div>
        <a href="/calls" class="botanical-inline-link">Back to queue</a>
        <h1>Call {callId}</h1>
        <p class="botanical-lead">{lastRefresh}</p>
      </div>
      {#if call}
        <div class="botanical-case-summary">
          <div><span>Status</span><strong class={`status-pill ${statusClass(call.status)}`}>{call.status}</strong></div>
          <div><span>To</span><strong>{call.to_number}</strong></div>
          <div><span>From</span><strong>{call.from_number}</strong></div>
          <div><span>Created</span><strong>{new Date(call.created_at).toLocaleString()}</strong></div>
        </div>
      {/if}
    </section>

    <section class="botanical-case-grid">
      <section class="botanical-surface botanical-case-transcript">
        <div class="botanical-surface__header">
          <div>
            <p class="botanical-kicker">Transcript</p>
            <h3>Live conversation stream</h3>
          </div>
        </div>

        <ul class="botanical-case-turns">
          {#each transcript as turn}
            <li class={`botanical-turn ${turn.speaker?.toLowerCase() === 'assistant' ? 'assistant' : 'user'}`}>
              <div class="botanical-turn__head">
                <strong>{turn.speaker}</strong>
                <span>{new Date(turn.created_at).toLocaleTimeString()}</span>
              </div>
              <p>{turn.text}</p>
            </li>
          {/each}
        </ul>
      </section>

      <aside class="botanical-side-column">
        <section class="botanical-surface">
          <div class="botanical-surface__header">
            <div>
              <p class="botanical-kicker">Call snapshot</p>
              <h3>Session details</h3>
            </div>
          </div>

          {#if call}
            <div class="botanical-meta-grid botanical-meta-grid--two">
              <div><span>Direction</span><strong>{call.direction}</strong></div>
              <div><span>Room</span><strong><code>{call.room_name}</code></strong></div>
              <div><span>To</span><strong>{call.to_number}</strong></div>
              <div><span>From</span><strong>{call.from_number}</strong></div>
            </div>
          {/if}
        </section>

        <section class="botanical-surface">
          <div class="botanical-surface__header">
            <div>
              <p class="botanical-kicker">Settlement</p>
              <h3>Call economics</h3>
            </div>
          </div>

          {#if economics}
            <div class="botanical-meta-grid botanical-meta-grid--two">
              <div><span>Network</span><strong>{economics.settlement_network}</strong></div>
              <div><span>Currency</span><strong>{economics.settlement_currency}</strong></div>
              <div><span>Mode</span><strong>{economics.settlement_mode}</strong></div>
              <div><span>Total volume</span><strong>{formatUsdc(economics.total_estimated_usdc)}</strong></div>
              <div><span>Settlements</span><strong>{economics.estimated_settlements}</strong></div>
              <div><span>Billable minutes</span><strong>{economics.billable_minutes.toFixed(2)}</strong></div>
            </div>

            <div class="botanical-breakdown">
              {#each economics.breakdown as item}
                <div class="botanical-breakdown__row">
                  <div>
                    <strong>{item.label}</strong>
                    <span>{item.units} units · {formatUsdc(item.unit_price_usdc)}</span>
                  </div>
                  <strong>{formatUsdc(item.subtotal_usdc)}</strong>
                </div>
              {/each}
            </div>
          {/if}
        </section>

        <section class="botanical-surface">
          <div class="botanical-surface__header">
            <div>
              <p class="botanical-kicker">Payment actions</p>
              <h3>Recorded transfer events</h3>
            </div>
          </div>

          {#if premiumSummaryLink}
            <div class="botanical-support-block botanical-support-block--soft">
              <span>Premium summary</span>
              <strong>{formatUsdc(premiumSummaryLink.amount_usdc)}</strong>
              <a href={premiumSummaryLink.checkout_url} target="_blank" rel="noreferrer" class="botanical-inline-link">Open paid endpoint</a>
            </div>
          {/if}

          <div class="botanical-form__actions">
            <button type="button" class="botanical-pill botanical-pill--primary" on:click={triggerTaskPayment}>
              Pay Completed Task
            </button>
          </div>

          <ul class="botanical-proof-list">
            {#if payments.length === 0}
              <li>No recorded Circle payment events yet.</li>
            {:else}
              {#each payments as payment}
                <li>
                  <div>
                    <strong>{payment.product_key}</strong>
                    <span>{formatUsdc(payment.amount_usdc)} · {payment.status} · {new Date(payment.created_at).toLocaleTimeString()}</span>
                  </div>
                  {#if payment.tx_hash}
                    <code>{shortHash(payment.tx_hash)}</code>
                  {/if}
                  {#if payment.explorer_url}
                    <a href={payment.explorer_url} target="_blank" rel="noreferrer">View on Arcscan</a>
                  {/if}
                </li>
              {/each}
            {/if}
          </ul>
        </section>

        <section class="botanical-surface">
          <div class="botanical-surface__header">
            <div>
              <p class="botanical-kicker">Override</p>
              <h3>Next-turn intervention</h3>
            </div>
          </div>

          <div class={`override-status ${overrideText ? 'armed' : 'idle'}`}>
            {overrideText ? `Override armed: ${overrideText}` : 'No override armed'}
          </div>

          <form class="botanical-form" on:submit|preventDefault={armOverride}>
            <textarea bind:value={draftOverride} rows="5" maxlength="2000" placeholder="Type what the agent should say next..."></textarea>
            <div class="chips">
              <button type="button" class="chip" on:click={() => setSnippet('Thanks for taking the call. I have a quick follow-up question.')}>Open politely</button>
              <button type="button" class="chip" on:click={() => setSnippet('Can you confirm the best email address to send the follow-up to?')}>Collect email</button>
              <button type="button" class="chip" on:click={() => setSnippet('Would tomorrow afternoon work better for a callback?')}>Offer callback</button>
            </div>
            <div class="botanical-form__actions">
              <button type="submit" class="botanical-pill botanical-pill--primary">Arm Override</button>
              <button type="button" class="botanical-pill botanical-pill--secondary" on:click={clearOverride}>Clear Override</button>
            </div>
          </form>

          <ul class="botanical-log-list">
            {#each logs as row}
              <li class={`is-${row.level}`}>{row.message}</li>
            {/each}
          </ul>
        </section>
      </aside>
    </section>
  </section>
</main>
