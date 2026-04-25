import { apiRequest } from '$lib/server/api';
import { error, json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals, url }) => {
  if (!locals.isAuthed) {
    throw error(401, 'Authentication required');
  }

  const status = url.searchParams.get('status');
  const query = status ? `?status=${encodeURIComponent(status)}` : '';
  const payload = await apiRequest(`/v1/calls/economics/summary${query}`);
  return json(payload);
};
