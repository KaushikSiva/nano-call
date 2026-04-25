import { apiRequest } from '$lib/server/api';
import { error, json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals, params }) => {
  if (!locals.isAuthed) {
    throw error(401, 'Authentication required');
  }

  const payload = await apiRequest(`/v1/calls/${params.callId}/premium-summary-link`);
  return json(payload);
};
