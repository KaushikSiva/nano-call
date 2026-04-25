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
  };

  type EconomicsSummary = {
    call_count: number;
    total_estimated_usdc: number;
    estimated_settlements: number;
    assistant_turns: number;
    user_turns: number;
    billable_minutes: number;
  };

  let allCalls: CallItem[] = [];
  let filteredCalls: CallItem[] = [];
  let economics: EconomicsSummary = {
    call_count: 0,
    total_estimated_usdc: 0,
    estimated_settlements: 0,
    assistant_turns: 0,
    user_turns: 0,
    billable_minutes: 0
  };
  let statusFilter = '';
  let searchFilter = '';

  let dialTo = '';
  let dialFrom = '';
  let dialCustomer = '';
  let dialObjective = '';
  let dialTopic = '';

  let dialLog: Array<{ message: string; level: 'ok' | 'error' | 'info' }> = [];
  let pollHandle: ReturnType<typeof setInterval> | null = null;

  const statusOptions = ['', 'queued', 'dialing', 'ringing', 'in_progress', 'completed', 'failed', 'no_answer', 'busy', 'canceled'];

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

  function applyFilters(): void {
    const q = searchFilter.trim().toLowerCase();
    filteredCalls = allCalls.filter((call) => {
      if (statusFilter && call.status !== statusFilter) return false;
      if (!q) return true;
      return [call.id, call.to_number, call.from_number, call.status].join(' ').toLowerCase().includes(q);
    });
  }

  async function loadCalls(): Promise<void> {
    const query = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : '';
    const [callData, economicsData] = await Promise.all([
      fetchJson(`/ui-api/calls${query}`),
      fetchJson(`/ui-api/calls/economics/summary${query}`)
    ]);
    allCalls = Array.isArray(callData.items) ? callData.items : [];
    economics = {
      call_count: Number(economicsData.call_count || 0),
      total_estimated_usdc: Number(economicsData.total_estimated_usdc || 0),
      estimated_settlements: Number(economicsData.estimated_settlements || 0),
      assistant_turns: Number(economicsData.assistant_turns || 0),
      user_turns: Number(economicsData.user_turns || 0),
      billable_minutes: Number(economicsData.billable_minutes || 0)
    };
    applyFilters();
  }

  function formatUsdc(value: number): string {
    return `${Number(value || 0).toFixed(4)} USDC`;
  }

  function appendDialLog(message: string, level: 'ok' | 'error' | 'info' = 'info'): void {
    dialLog = [{ message: `[${new Date().toLocaleTimeString()}] ${message}`, level }, ...dialLog].slice(0, 10);
  }

  async function submitOutbound(): Promise<void> {
    if (!dialTo.trim()) {
      appendDialLog('Destination number is required', 'error');
      return;
    }

    const context: Record<string, string> = {};
    if (dialCustomer.trim()) context.customer_name = dialCustomer.trim();
    if (dialObjective.trim()) context.objective = dialObjective.trim();
    if (dialTopic.trim()) context.talking_points = dialTopic.trim();

    const body: Record<string, unknown> = {
      to: dialTo.trim(),
      context,
      metadata: { source: 'dashboard-ui' }
    };

    if (dialFrom.trim()) body.from = dialFrom.trim();

    try {
      const result = await fetchJson('/ui-api/calls/outbound', {
        method: 'POST',
        body: JSON.stringify(body)
      });
      appendDialLog(`Call queued: ${result.call_id}`, 'ok');
      await loadCalls();
      setTimeout(() => {
        window.location.href = `/calls/${result.call_id}`;
      }, 300);
    } catch (err) {
      appendDialLog(`Dial failed: ${(err as Error).message}`, 'error');
    }
  }

  $: applyFilters();

  onMount(() => {
    loadCalls().catch((err) => appendDialLog(`Failed to load calls: ${err.message}`, 'error'));
    pollHandle = setInterval(() => {
      loadCalls().catch((err) => appendDialLog(`Refresh failed: ${err.message}`, 'error'));
    }, 5000);
  });

  onDestroy(() => {
    if (pollHandle) clearInterval(pollHandle);
  });
</script>

<main class="botanical-shell">
  <div class="botanical-grain" aria-hidden="true"></div>

  <section class="botanical-ops-shell">
    <header class="botanical-topbar">
      <div class="botanical-brand">
        <p class="botanical-kicker">Voice Ops</p>
        <nav class="botanical-nav">
          <a href="/calls" class="active">Call Queue</a>
          <a href="/economy">Economy</a>
          <a href="/economy/new">New Task</a>
        </nav>
      </div>
      <a href="/logout" class="botanical-pill botanical-pill--ghost">Logout</a>
    </header>

    <section class="botanical-ops-header">
      <div>
        <p class="botanical-kicker">Realtime operator surface</p>
        <h1>Monitor active calls, place new outbound tasks, and open each case with live transcript control.</h1>
        <p class="botanical-lead">
          This view is the operating queue. Use it to dial quickly, filter the feed, and move into the detailed call case when intervention is needed.
        </p>
      </div>
      <div class="botanical-ops-summary">
        <div><span>Visible calls</span><strong>{filteredCalls.length}</strong></div>
        <div><span>In progress</span><strong>{filteredCalls.filter((call) => ['dialing', 'ringing', 'in_progress'].includes(call.status)).length}</strong></div>
        <div><span>Failures</span><strong>{filteredCalls.filter((call) => ['failed', 'no_answer', 'busy', 'canceled'].includes(call.status)).length}</strong></div>
        <div><span>Tracked volume</span><strong>{formatUsdc(economics.total_estimated_usdc)}</strong></div>
      </div>
    </section>

    <section class="botanical-ops-kpis">
      <article>
        <span>Estimated settlements</span>
        <strong>{economics.estimated_settlements}</strong>
      </article>
      <article>
        <span>Assistant turns</span>
        <strong>{economics.assistant_turns}</strong>
      </article>
      <article>
        <span>Caller turns</span>
        <strong>{economics.user_turns}</strong>
      </article>
      <article>
        <span>Billable minutes</span>
        <strong>{economics.billable_minutes.toFixed(2)}</strong>
      </article>
    </section>

    <section class="botanical-ops-workspace">
      <article class="botanical-surface">
        <div class="botanical-surface__header">
          <div>
            <p class="botanical-kicker">Place outbound call</p>
            <h3>Queue a new voice task</h3>
          </div>
        </div>

        <form
          class="botanical-form"
          on:submit|preventDefault={() => {
            submitOutbound();
          }}
        >
          <div class="botanical-form__row">
            <label>
              Destination
              <input bind:value={dialTo} type="tel" placeholder="+12145551234" required />
            </label>
            <label>
              From number
              <input bind:value={dialFrom} type="tel" placeholder="Optional from number" />
            </label>
          </div>

          <div class="botanical-form__row">
            <label>
              Customer name
              <input bind:value={dialCustomer} type="text" placeholder="Optional customer name" />
            </label>
            <label>
              Objective
              <input bind:value={dialObjective} type="text" placeholder="Qualify lead, schedule demo, confirm status..." />
            </label>
          </div>

          <label>
            Talking points
            <textarea bind:value={dialTopic} rows="4" placeholder="Key talking points for the call"></textarea>
          </label>

          <div class="botanical-form__actions">
            <button type="submit" class="botanical-pill botanical-pill--primary">Call Now</button>
          </div>
        </form>

        <ul class="botanical-log-list">
          {#if dialLog.length === 0}
            <li class="is-info">Waiting for the next dial action.</li>
          {:else}
            {#each dialLog as row}
              <li class={`is-${row.level}`}>{row.message}</li>
            {/each}
          {/if}
        </ul>
      </article>

      <article class="botanical-surface">
        <div class="botanical-surface__header">
          <div>
            <p class="botanical-kicker">Filters</p>
            <h3>Narrow the queue</h3>
          </div>
        </div>

        <div class="botanical-form">
          <div class="botanical-form__row">
            <label>
              Status
              <select bind:value={statusFilter}>
                {#each statusOptions as option}
                  <option value={option}>{option || 'All statuses'}</option>
                {/each}
              </select>
            </label>
            <label>
              Search
              <input bind:value={searchFilter} type="search" placeholder="Filter by number or call ID" />
            </label>
          </div>

          <div class="botanical-form__actions">
            <button
              type="button"
              class="botanical-pill botanical-pill--secondary"
              on:click={() => {
                loadCalls().catch((err) => appendDialLog(`Refresh failed: ${err.message}`, 'error'));
              }}
            >
              Refresh
            </button>
          </div>
        </div>
      </article>
    </section>

    <section class="botanical-surface">
      <div class="botanical-surface__header">
        <div>
          <p class="botanical-kicker">Call queue</p>
          <h3>Open any case for transcript and controls</h3>
        </div>
      </div>

      <div class="botanical-call-table">
        <div class="botanical-call-table__head">
          <span>Call</span>
          <span>Status</span>
          <span>Direction</span>
          <span>To</span>
          <span>From</span>
          <span>Created</span>
        </div>

        {#each filteredCalls as call}
          <a href={`/calls/${call.id}`} class="botanical-call-row">
            <span><code>{call.id.slice(0, 8)}</code></span>
            <span><strong class={`status-pill ${statusClass(call.status)}`}>{call.status}</strong></span>
            <span>{call.direction}</span>
            <span>{call.to_number}</span>
            <span>{call.from_number}</span>
            <span>{new Date(call.created_at).toLocaleString()}</span>
          </a>
        {/each}
      </div>
    </section>
  </section>
</main>
