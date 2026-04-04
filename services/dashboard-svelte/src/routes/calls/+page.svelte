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

  let allCalls: CallItem[] = [];
  let filteredCalls: CallItem[] = [];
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
    const data = await fetchJson(`/ui-api/calls${query}`);
    allCalls = Array.isArray(data.items) ? data.items : [];
    applyFilters();
  }

  function appendDialLog(message: string, level: 'ok' | 'error' | 'info' = 'info'): void {
    dialLog = [{ message: `[${new Date().toLocaleTimeString()}] ${message}`, level }, ...dialLog].slice(0, 30);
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

    if (dialFrom.trim()) {
      body.from = dialFrom.trim();
    }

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

<main class="container ops-shell">
  <section class="card shell-top">
    <div>
      <p class="eyebrow">Voicecall</p>
      <h1>Realtime Voice Command Center</h1>
      <p class="subtle">Launch outbound calls, monitor live activity, and override the next assistant turn in-flight.</p>
    </div>
    <a href="/logout" class="logout-link">Logout</a>
  </section>

  <section class="kpi-grid">
    <article class="kpi">
      <h3>Visible Calls</h3>
      <p>{filteredCalls.length}</p>
    </article>
    <article class="kpi">
      <h3>In Progress</h3>
      <p>{filteredCalls.filter((call) => ['dialing', 'ringing', 'in_progress'].includes(call.status)).length}</p>
    </article>
    <article class="kpi">
      <h3>Failures</h3>
      <p>{filteredCalls.filter((call) => ['failed', 'no_answer', 'busy', 'canceled'].includes(call.status)).length}</p>
    </article>
  </section>

  <section class="homepage-grid">
    <section class="card">
      <h2 class="surface-title">Place Outbound Call</h2>
      <p class="subtle">Give objective and talking points before you dial.</p>

      <form
        class="toolbar"
        on:submit|preventDefault={() => {
          submitOutbound();
        }}
      >
        <input bind:value={dialTo} type="tel" placeholder="+12145551234" required />
        <input bind:value={dialFrom} type="tel" placeholder="Optional from number" />
        <input bind:value={dialCustomer} type="text" placeholder="Customer name (optional)" />
        <input bind:value={dialObjective} type="text" placeholder="Objective (e.g. qualify lead, schedule demo)" />
        <textarea bind:value={dialTopic} rows="2" placeholder="What to speak about (key talking points)"></textarea>
        <button type="submit">Call Now</button>
      </form>

      <ul class="ingestion-log">
        {#each dialLog as row}
          <li class={`log-${row.level}`}>{row.message}</li>
        {/each}
      </ul>
    </section>

    <section class="card">
      <h2 class="surface-title">Live Feed Filters</h2>
      <p class="subtle">Narrow the queue by status or identifiers.</p>
      <div class="toolbar">
        <select bind:value={statusFilter}>
          {#each statusOptions as option}
            <option value={option}>{option || 'All statuses'}</option>
          {/each}
        </select>
        <input bind:value={searchFilter} type="search" placeholder="Filter by number or call ID" />
        <button
          type="button"
          on:click={() => {
            loadCalls().catch((err) => appendDialLog(`Refresh failed: ${err.message}`, 'error'));
          }}
        >
          Refresh
        </button>
      </div>
    </section>
  </section>

  <section class="card">
    <h2 class="surface-title">Calls</h2>
    <p class="subtle">Open any call to view transcript stream and override controls.</p>

    <table>
      <thead>
        <tr>
          <th>Call</th>
          <th>Status</th>
          <th>Direction</th>
          <th>To</th>
          <th>From</th>
          <th>Created</th>
        </tr>
      </thead>
      <tbody>
        {#each filteredCalls as call}
          <tr>
            <td><a href={`/calls/${call.id}`}><code>{call.id.slice(0, 8)}</code></a></td>
            <td><span class={`status-pill ${statusClass(call.status)}`}>{call.status}</span></td>
            <td>{call.direction}</td>
            <td>{call.to_number}</td>
            <td>{call.from_number}</td>
            <td>{new Date(call.created_at).toLocaleString()}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </section>
</main>
