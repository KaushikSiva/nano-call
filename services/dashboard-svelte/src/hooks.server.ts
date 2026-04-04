import { isSessionValid, SESSION_COOKIE } from '$lib/server/auth';
import type { Handle } from '@sveltejs/kit';
import { json, redirect } from '@sveltejs/kit';

const PUBLIC_PATHS = new Set(['/login']);

export const handle: Handle = async ({ event, resolve }) => {
  const authed = isSessionValid(event.cookies.get(SESSION_COOKIE));
  event.locals.isAuthed = authed;

  const pathname = event.url.pathname;
  const isUiApi = pathname.startsWith('/ui-api');
  const isCalls = pathname.startsWith('/calls');

  if ((isUiApi || isCalls) && !authed) {
    if (isUiApi) {
      return json({ detail: 'Authentication required' }, { status: 401 });
    }
    throw redirect(303, '/login');
  }

  if (pathname === '/' && authed) {
    throw redirect(303, '/calls');
  }

  if (pathname === '/' && !authed) {
    throw redirect(303, '/login');
  }

  if (PUBLIC_PATHS.has(pathname) && authed) {
    throw redirect(303, '/calls');
  }

  return resolve(event);
};
