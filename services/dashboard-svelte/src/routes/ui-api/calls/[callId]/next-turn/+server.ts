import { apiRequest } from '$lib/server/api';
import { error, json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals, params }) => {
  if (!locals.isAuthed) {
    throw error(401, 'Authentication required');
  }

  const payload = await apiRequest(`/v1/calls/${params.callId}/next-turn`);
  return json(payload);
};

export const POST: RequestHandler = async ({ locals, params, request }) => {
  if (!locals.isAuthed) {
    throw error(401, 'Authentication required');
  }

  const payload = (await request.json()) as { text?: string };
  const text = String(payload?.text ?? '').trim();
  if (!text) {
    throw error(422, 'Missing override text');
  }

  const result = await apiRequest(`/v1/calls/${params.callId}/next-turn`, {
    method: 'POST',
    body: JSON.stringify({ text })
  });
  return json(result);
};

export const DELETE: RequestHandler = async ({ locals, params }) => {
  if (!locals.isAuthed) {
    throw error(401, 'Authentication required');
  }

  const payload = await apiRequest(`/v1/calls/${params.callId}/next-turn`, {
    method: 'DELETE'
  });
  return json(payload);
};
