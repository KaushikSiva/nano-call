<svelte:options runes={false} />

<script lang="ts">
  import { onDestroy, onMount } from 'svelte';

  type CallItem = {
    id: string;
    status: string;
    direction: string;
    to_number: string;
    from_number: string;
    created_at: string;
    room_name?: string;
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

  type TranscriptTurn = {
    id: string;
    speaker: string;
    text: string;
    created_at: string;
  };

  type EconomicsSummary = {
    call_count: number;
    total_estimated_usdc: number;
    estimated_settlements: number;
    assistant_turns: number;
    user_turns: number;
    billable_minutes: number;
  };

  type PaymentEvent = {
    id: string;
    call_id: string;
    product_key: string;
    amount_usdc: number;
    tx_hash: string | null;
    explorer_url: string | null;
    status: string;
    created_at: string;
  };

  type BuyerWallet = {
    address: string;
    wallet_id: string | null;
    blockchain: string;
  };

  let calls: CallItem[] = [];
  let payments: PaymentEvent[] = [];
  let buyerWallet: BuyerWallet | null = null;
  let economics: EconomicsSummary = {
    call_count: 0,
    total_estimated_usdc: 0,
    estimated_settlements: 0,
    assistant_turns: 0,
    user_turns: 0,
    billable_minutes: 0
  };

  let selectedCallId = '';
  let selectedCall: CallDetail | null = null;
  let selectedTranscript: TranscriptTurn[] = [];
  let selectedPayments: PaymentEvent[] = [];
  let pollHandle: ReturnType<typeof setInterval> | null = null;
  let logRows: Array<{ message: string; level: 'ok' | 'error' | 'info' }> = [];

  const flowSteps = ['Question', 'Call', 'Settlement', 'Transcript'];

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

  function addLog(message: string, level: 'ok' | 'error' | 'info' = 'info'): void {
    logRows = [{ message: `[${new Date().toLocaleTimeString()}] ${message}`, level }, ...logRows].slice(0, 10);
  }

  function formatUsdc(value: number): string {
    return `${Number(value || 0).toFixed(4)} USDC`;
  }

  function shortHash(value: string | null): string {
    if (!value) return 'pending';
    if (value.length <= 18) return value;
    return `${value.slice(0, 10)}...${value.slice(-8)}`;
  }

  function shortId(value: string): string {
    return value.slice(0, 8);
  }

  function selectedCallHeadline(): string {
    if (!selectedCall) return 'No live task selected';
    return `Task ${shortId(selectedCall.id)} is ${selectedCall.status.replaceAll('_', ' ')}`;
  }

  async function loadSelectedCall(callId: string): Promise<void> {
    if (!callId) return;
    const [callData, transcriptData, paymentData] = await Promise.all([
      fetchJson(`/ui-api/calls/${callId}`),
      fetchJson(`/ui-api/calls/${callId}/transcript`),
      fetchJson(`/ui-api/calls/${callId}/payments`)
    ]);

    selectedCallId = callId;
    selectedCall = callData;
    selectedTranscript = Array.isArray(transcriptData) ? transcriptData : [];
    selectedPayments = Array.isArray(paymentData) ? paymentData : [];
  }

  async function loadEconomy(): Promise<void> {
    const [callData, economicsData, paymentData, buyerWalletData] = await Promise.allSettled([
      fetchJson('/ui-api/calls'),
      fetchJson('/ui-api/calls/economics/summary'),
      fetchJson('/ui-api/calls/payments/recent?limit=8'),
      fetchJson('/ui-api/calls/payments/buyer-wallet')
    ]);

    if (callData.status !== 'fulfilled' || economicsData.status !== 'fulfilled' || paymentData.status !== 'fulfilled') {
      throw new Error('Failed to load core task data');
    }

    calls = Array.isArray(callData.value.items) ? callData.value.items : [];
    economics = {
      call_count: Number(economicsData.value.call_count || 0),
      total_estimated_usdc: Number(economicsData.value.total_estimated_usdc || 0),
      estimated_settlements: Number(economicsData.value.estimated_settlements || 0),
      assistant_turns: Number(economicsData.value.assistant_turns || 0),
      user_turns: Number(economicsData.value.user_turns || 0),
      billable_minutes: Number(economicsData.value.billable_minutes || 0)
    };
    payments = Array.isArray(paymentData.value) ? paymentData.value : [];
    buyerWallet = buyerWalletData.status === 'fulfilled' ? buyerWalletData.value : null;

    if (!selectedCallId && calls.length > 0) {
      await loadSelectedCall(calls[0].id);
    } else if (selectedCallId) {
      await loadSelectedCall(selectedCallId);
    }
  }

  async function triggerTaskPayment(): Promise<void> {
    if (!selectedCallId) return;
    try {
      await fetchJson(`/ui-api/calls/${selectedCallId}/payments/task`, { method: 'POST' });
      addLog('Payment triggered for the completed task', 'ok');
      await loadSelectedCall(selectedCallId);
      const recent = await fetchJson('/ui-api/calls/payments/recent?limit=8');
      payments = Array.isArray(recent) ? recent : [];
    } catch (err) {
      addLog(`Task payment failed: ${(err as Error).message}`, 'error');
    }
  }

  onMount(() => {
    loadEconomy().catch((err) => addLog(`Failed to load task workspace: ${err.message}`, 'error'));
    pollHandle = setInterval(() => {
      loadEconomy().catch((err) => addLog(`Refresh failed: ${err.message}`, 'error'));
    }, 5000);
  });

  onDestroy(() => {
    if (pollHandle) clearInterval(pollHandle);
  });
</script>

<main class="botanical-shell">
  <div class="botanical-grain" aria-hidden="true"></div>

  <section class="botanical-hero">
    <header class="botanical-topbar">
      <div class="botanical-brand">
        <p class="botanical-kicker">CallProxy AI</p>
        <nav class="botanical-nav">
          <a href="/economy" class="active">Overview</a>
          <a href="/economy/new">New Task</a>
          <a href="/calls">Call Cases</a>
        </nav>
      </div>
      <a href="/logout" class="botanical-pill botanical-pill--ghost">Logout</a>
    </header>

    <div class="botanical-hero__grid">
      <section class="botanical-intro">
        <p class="botanical-kicker">AI phone assistant</p>
        <h1>
          An AI agent makes the call <em>for you</em> and returns the transcript.
        </h1>
        <p class="botanical-lead">
          Ask a question, send the agent to call user 2, and review the transcript and payment proof when the call is done.
        </p>

        <div class="botanical-actions">
          <a href="/economy/new" class="botanical-pill botanical-pill--primary">Compose New Task</a>
          <a href={selectedCall ? `/calls/${selectedCall.id}` : '/calls'} class="botanical-pill botanical-pill--secondary">
            Inspect Live Call
          </a>
        </div>

        <div class="botanical-flow">
          {#each flowSteps as step, index}
            <div class="botanical-flow__step" style={`animation-delay:${index * 110}ms`}>
              <span>{index + 1}</span>
              <p>{step}</p>
            </div>
          {/each}
        </div>
      </section>

      <aside class="botanical-proof-card">
        <p class="botanical-kicker">Current task</p>
        <h2>{selectedCallHeadline()}</h2>
        <dl class="botanical-stat-list">
          <div>
            <dt>Buyer wallet</dt>
            <dd>{buyerWallet ? buyerWallet.address : 'Waiting for Circle wallet'}</dd>
          </div>
          <div>
            <dt>Completed settlements</dt>
            <dd>{economics.estimated_settlements}</dd>
          </div>
          <div>
            <dt>Settlement volume</dt>
            <dd>{formatUsdc(economics.total_estimated_usdc)}</dd>
          </div>
          <div>
            <dt>Per completed task</dt>
            <dd>0.0500 USDC</dd>
          </div>
        </dl>
        <div class="botanical-proof-card__actions">
          <a href="https://faucet.circle.com" target="_blank" rel="noreferrer" class="botanical-inline-link">
            Open Circle Faucet
          </a>
          {#if selectedCall}
            <a href={`/calls/${selectedCall.id}`} class="botanical-inline-link">Open full case</a>
          {/if}
        </div>
      </aside>
    </div>
  </section>

  <section class="botanical-overview-grid">
    <article class="botanical-surface">
      <div class="botanical-surface__header">
        <div>
          <p class="botanical-kicker">Selected conversation</p>
          <h3>Transcript returned to the operator</h3>
        </div>
        {#if selectedCall}
          <button type="button" class="botanical-pill botanical-pill--secondary" on:click={triggerTaskPayment}>
            Pay Completed Task
          </button>
        {/if}
      </div>

      {#if selectedCall}
        <div class="botanical-meta-grid">
          <div><span>Status</span><strong>{selectedCall.status}</strong></div>
          <div><span>User 2</span><strong>{selectedCall.to_number}</strong></div>
          <div><span>Outbound line</span><strong>{selectedCall.from_number}</strong></div>
          <div><span>Created</span><strong>{new Date(selectedCall.created_at).toLocaleString()}</strong></div>
        </div>
      {/if}

      <div class="botanical-transcript">
        {#if selectedTranscript.length === 0}
          <p class="botanical-empty">
            No transcript has returned yet. Once the task is completed, the conversation will appear here.
          </p>
        {:else}
          {#each selectedTranscript as turn, index}
            <article class={`botanical-turn ${turn.speaker?.toLowerCase() === 'assistant' ? 'assistant' : 'user'} ${index % 2 === 1 ? 'offset' : ''}`}>
              <div class="botanical-turn__head">
                <strong>{turn.speaker}</strong>
                <span>{new Date(turn.created_at).toLocaleTimeString()}</span>
              </div>
              <p>{turn.text}</p>
            </article>
          {/each}
        {/if}
      </div>
    </article>

    <aside class="botanical-side-column">
      <article class="botanical-surface">
        <div class="botanical-surface__header">
          <div>
            <p class="botanical-kicker">Settlement proof</p>
            <h3>Real Arc testnet transfers</h3>
          </div>
        </div>
        <ul class="botanical-proof-list">
          {#if selectedPayments.length === 0}
            <li>No settlement has been recorded for the selected call yet.</li>
          {:else}
            {#each selectedPayments as payment}
              <li>
                <div>
                  <strong>{payment.product_key}</strong>
                  <span>{formatUsdc(payment.amount_usdc)} · {payment.status}</span>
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
      </article>

      <article class="botanical-surface botanical-surface--offset">
        <div class="botanical-surface__header">
          <div>
            <p class="botanical-kicker">Recent tasks</p>
            <h3>Choose a call case</h3>
          </div>
          <a href="/economy/new" class="botanical-inline-link">New task</a>
        </div>
        <ul class="botanical-call-list">
          {#each calls.slice(0, 6) as call}
            <li class:selected={call.id === selectedCallId}>
              <button type="button" on:click={() => loadSelectedCall(call.id)}>
                <strong>{shortId(call.id)}</strong>
                <span>{call.status}</span>
                <small>{call.to_number}</small>
              </button>
            </li>
          {/each}
        </ul>
      </article>

      <article class="botanical-surface">
        <div class="botanical-surface__header">
          <div>
            <p class="botanical-kicker">Public proof feed</p>
            <h3>Recent onchain settlements</h3>
          </div>
        </div>
        <ul class="botanical-proof-list compact">
          {#if payments.length === 0}
            <li>No completed onchain payment transfers yet.</li>
          {:else}
            {#each payments as payment}
              <li>
                <div>
                  <strong>{shortId(payment.call_id)}</strong>
                  <span>{formatUsdc(payment.amount_usdc)} · {payment.status}</span>
                </div>
                {#if payment.explorer_url}
                  <a href={payment.explorer_url} target="_blank" rel="noreferrer">View on Arcscan</a>
                {/if}
              </li>
            {/each}
          {/if}
        </ul>
      </article>

      <article class="botanical-surface botanical-surface--clay">
        <div class="botanical-surface__header">
          <div>
            <p class="botanical-kicker">Operator feed</p>
            <h3>Live workflow notes</h3>
          </div>
        </div>
        <ul class="botanical-log-list">
          {#if logRows.length === 0}
            <li class="is-info">Waiting for the next workflow event.</li>
          {:else}
            {#each logRows as row}
              <li class={`is-${row.level}`}>{row.message}</li>
            {/each}
          {/if}
        </ul>
      </article>
    </aside>
  </section>
</main>
