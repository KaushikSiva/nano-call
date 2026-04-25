import { apiRequest } from '$lib/server/api';
import { error, json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals }) => {
  if (!locals.isAuthed) {
    throw error(401, 'Authentication required');
  }

  const payload = await apiRequest('/v1/calls/payments/buyer-wallet');
  return json(payload);
};
