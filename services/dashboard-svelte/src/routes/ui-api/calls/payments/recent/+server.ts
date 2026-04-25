import { apiRequest } from '$lib/server/api';
import { error, json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals, url }) => {
  if (!locals.isAuthed) {
    throw error(401, 'Authentication required');
  }

  const limit = url.searchParams.get('limit') || '20';
  const payload = await apiRequest(`/v1/calls/payments/recent?limit=${encodeURIComponent(limit)}`);
  return json(payload);
};
