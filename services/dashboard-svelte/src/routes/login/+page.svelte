<svelte:options runes={false} />

<script lang="ts">
  import { enhance } from '$app/forms';
  export let form: { error?: string } | undefined;
</script>

<div class="login-page">
  <form class="card" method="post" use:enhance>
    <p class="eyebrow">Voicecall</p>
    <h1>Operations Login</h1>
    {#if form?.error}<p class="error">{form.error}</p>{/if}
    <label>
      Username
      <input name="username" required />
    </label>
    <label>
      Password
      <input type="password" name="password" required />
    </label>
    <button type="submit">Sign in</button>
  </form>
</div>
