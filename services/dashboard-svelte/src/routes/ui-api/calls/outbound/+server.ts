import { apiRequest } from '$lib/server/api';
import { error, json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ locals, request }) => {
  if (!locals.isAuthed) {
    throw error(401, 'Authentication required');
  }

  const payload = (await request.json()) as {
    to?: string;
    from?: string;
    context?: Record<string, unknown>;
    metadata?: Record<string, unknown>;
  };

  const to = String(payload?.to ?? '').trim();
  if (!to) {
    throw error(422, 'Missing destination number');
  }

  const body: Record<string, unknown> = {
    to,
    context: payload.context ?? {},
    metadata: payload.metadata ?? { source: 'dashboard-ui' }
  };

  const from = String(payload?.from ?? '').trim();
  if (from) body.from = from;

  const result = await apiRequest('/v1/calls/outbound', {
    method: 'POST',
    body: JSON.stringify(body)
  });

  return json(result);
};
