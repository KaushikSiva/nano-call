# CallProxy AI

Hackathon app for agentic phone commerce on Arc with Circle payments. An AI agent places a call on the user’s behalf, returns the transcript, and records the resulting payment proof.

## Services
- `services/api`: FastAPI backend for task creation, transcript retrieval, projected economics, and Circle-backed payment records.
- `services/agent-worker`: voice runtime worker used by the calling flow.
- `services/dashboard-svelte`: hackathon dashboard for the agent economy product surface.
- `services/nanopayments`: optional x402 seller service for premium paid endpoints.

## Hackathon Demo Angle
The app frames each phone task as a metered agent workflow:
- caller turns are priced as intent-ingestion events
- assistant turns are priced as agent response events
- live call minutes are priced as orchestration time
- transcript volume is priced as settlement throughput

The dashboard exposes these as projected USDC activity on Arc so you can demo how a phone-based AI system becomes an agentic micro-economy.

## Real Testnet Payment Flow
The repo also supports a direct Circle Wallets flow for a more visible end-to-end hackathon demo:
- a voice task completes
- the API sends Arc Testnet USDC from a Circle buyer wallet to the seller wallet
- the dashboard shows the resulting payment record, tx hash, and Arc explorer link

Required environment for this mode:
- `CIRCLE_API_KEY` or `CIRCLE_TEST_API_KEY`
- `CIRCLE_ENTITY_SECRET`
- `NANOPAYMENTS_SELLER_ADDRESS`
- optional `CIRCLE_PAYMENT_AMOUNT_USDC` override

## Quick Start
```bash
cp .env.example .env
# edit .env
docker compose up --build
```

API docs are in `docs/api.md`.
