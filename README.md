# VoiceCall

Self-hosted phone calling platform with LiveKit + Twilio + AI voice agent, adapted as a hackathon demo for agentic voice commerce on Arc.

## Services
- `services/api`: FastAPI call orchestration, webhooks, persistence.
- `services/agent-worker`: LiveKit voice agent worker (Deepgram + OpenAI + ElevenLabs).
- `services/dashboard`: Basic operations dashboard.
- `services/dashboard-svelte`: Realtime ops dashboard with projected Arc/USDC micropayment metrics per call.
- `infra/livekit`: LiveKit server config.

## Product Split
- `Voice Ops`: outbound calling, live transcript monitoring, and operator overrides
- `Agent Economy`: projected Arc/USDC settlement metrics derived from each call

On the backend, these are separated into product modules under `services/api/app/products/voice_ops` and `services/api/app/products/agent_economy`.

## Hackathon Demo Angle
The agent-economy sub product frames each voice conversation as a metered agent workflow:
- caller turns are priced as intent-ingestion events
- assistant turns are priced as agent response events
- live call minutes are priced as orchestration time
- transcript volume is priced as settlement throughput

The dashboard exposes these as projected USDC nanopayments on Arc so you can demo how an AI voice system becomes an agentic micro-economy.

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
