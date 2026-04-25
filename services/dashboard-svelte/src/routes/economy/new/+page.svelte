<svelte:options runes={false} />

<script lang="ts">
  import { goto } from '$app/navigation';
  import { onMount } from 'svelte';

  type PaymentEvent = {
    id: string;
    call_id: string;
    amount_usdc: number;
    status: string;
    explorer_url: string | null;
    created_at: string;
  };

  type BuyerWallet = {
    address: string;
    wallet_id: string | null;
    blockchain: string;
  };

  let askQuestion = '';
  let userTwoPhone = '';
  let fromNumber = '';
  let operatorName = '';
  let briefing = '';
  let submitBusy = false;
  let recentPayments: PaymentEvent[] = [];
  let buyerWallet: BuyerWallet | null = null;
  let logRows: Array<{ message: string; level: 'ok' | 'error' | 'info' }> = [];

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
    logRows = [{ message: `[${new Date().toLocaleTimeString()}] ${message}`, level }, ...logRows].slice(0, 8);
  }

  function formatUsdc(value: number): string {
    return `${Number(value || 0).toFixed(4)} USDC`;
  }

  async function loadSupportData(): Promise<void> {
    const [paymentsData, buyerWalletData] = await Promise.allSettled([
      fetchJson('/ui-api/calls/payments/recent?limit=4'),
      fetchJson('/ui-api/calls/payments/buyer-wallet')
    ]);

    recentPayments = paymentsData.status === 'fulfilled' && Array.isArray(paymentsData.value) ? paymentsData.value : [];
    buyerWallet = buyerWalletData.status === 'fulfilled' ? buyerWalletData.value : null;
  }

  async function submitTask(): Promise<void> {
    if (!askQuestion.trim() || !userTwoPhone.trim()) {
      addLog('Question and user 2 phone number are required', 'error');
      return;
    }

    submitBusy = true;
    try {
      const payload: Record<string, unknown> = {
        to: userTwoPhone.trim(),
        context: {
          customer_name: operatorName.trim() || 'User 1',
          objective: askQuestion.trim(),
          talking_points: briefing.trim() || askQuestion.trim()
        },
        metadata: {
          source: 'agent-economy-ui',
          flow: 'question-to-phone-task'
        }
      };
      if (fromNumber.trim()) payload.from = fromNumber.trim();

      const result = await fetchJson('/ui-api/calls/outbound', {
        method: 'POST',
        body: JSON.stringify(payload)
      });

      addLog(`Agent task launched for ${userTwoPhone.trim()}`, 'ok');
      await goto(`/calls/${result.call_id}`);
    } catch (err) {
      addLog(`Task launch failed: ${(err as Error).message}`, 'error');
    } finally {
      submitBusy = false;
    }
  }

  onMount(() => {
    loadSupportData().catch((err) => addLog(`Failed to load support data: ${err.message}`, 'error'));
  });
</script>

<main class="botanical-shell botanical-shell--compose">
  <div class="botanical-grain" aria-hidden="true"></div>

  <section class="botanical-compose-page">
    <header class="botanical-topbar">
      <div class="botanical-brand">
        <p class="botanical-kicker">CallProxy AI</p>
        <nav class="botanical-nav">
          <a href="/economy">Overview</a>
          <a href="/economy/new" class="active">New Task</a>
          <a href="/calls">Call Cases</a>
        </nav>
      </div>
      <a href="/logout" class="botanical-pill botanical-pill--ghost">Logout</a>
    </header>

    <section class="botanical-compose-grid">
      <article class="botanical-compose-intro">
        <p class="botanical-kicker">New call task</p>
        <h1>
          Tell the AI agent <em>what to ask</em>, and it will call on your behalf.
        </h1>
        <p class="botanical-lead">
          Write the question, choose the phone number, and launch the call. When the call ends, the transcript comes back here with payment proof.
        </p>

        <div class="botanical-support-block">
          <span>Buyer wallet</span>
          <strong>{buyerWallet ? buyerWallet.address : 'Waiting for Circle wallet'}</strong>
          <a href="https://faucet.circle.com" target="_blank" rel="noreferrer" class="botanical-inline-link">
            Fund on Circle Faucet
          </a>
        </div>

        <div class="botanical-support-block botanical-support-block--soft">
          <span>Settlement rule</span>
          <strong>0.0500 USDC per completed call</strong>
          <p>Transfers settle on Arc Testnet and then appear in the public proof feed.</p>
        </div>
      </article>

      <article class="botanical-compose-form">
        <div class="botanical-surface__header">
          <div>
            <p class="botanical-kicker">Launch panel</p>
            <h3>Send a new paid phone task</h3>
          </div>
        </div>

        <div class="botanical-form">
          <label>
            User 1 question
            <textarea bind:value={askQuestion} rows="5" placeholder="What should the agent ask, confirm, or negotiate on the call?"></textarea>
          </label>

          <div class="botanical-form__row">
            <label>
              User 2 phone
              <input bind:value={userTwoPhone} type="tel" placeholder="+12145551234" />
            </label>
            <label>
              Outbound number
              <input bind:value={fromNumber} type="tel" placeholder="Optional from number" />
            </label>
          </div>

          <div class="botanical-form__row">
            <label>
              User 1 name
              <input bind:value={operatorName} type="text" placeholder="Who is commissioning the task?" />
            </label>
            <label>
              Briefing
              <input bind:value={briefing} type="text" placeholder="Optional supporting context for the agent" />
            </label>
          </div>

          <div class="botanical-form__actions">
            <button class="botanical-pill botanical-pill--primary" type="button" on:click={submitTask} disabled={submitBusy}>
              {submitBusy ? 'Launching...' : 'Launch Agent Call'}
            </button>
            <a href="/economy" class="botanical-pill botanical-pill--secondary">Back to Overview</a>
          </div>
        </div>
      </article>
    </section>

    <section class="botanical-compose-footer">
      <article class="botanical-surface botanical-surface--offset">
        <div class="botanical-surface__header">
          <div>
            <p class="botanical-kicker">Recent settlements</p>
            <h3>Public proof feed</h3>
          </div>
        </div>
        <ul class="botanical-proof-list compact">
          {#if recentPayments.length === 0}
            <li>No completed onchain payment transfers yet.</li>
          {:else}
            {#each recentPayments as payment}
              <li>
                <div>
                  <strong>{payment.call_id.slice(0, 8)}</strong>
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
            <h3>Launch notes</h3>
          </div>
        </div>
        <ul class="botanical-log-list">
          {#if logRows.length === 0}
            <li class="is-info">Waiting for the next operator action.</li>
          {:else}
            {#each logRows as row}
              <li class={`is-${row.level}`}>{row.message}</li>
            {/each}
          {/if}
        </ul>
      </article>
    </section>
  </section>
</main>
