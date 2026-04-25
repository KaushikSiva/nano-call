import { SESSION_COOKIE, buildSessionValue, verifyCredentials } from '$lib/server/auth';
import { fail, redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals }) => {
  if (locals.isAuthed) {
    throw redirect(303, '/economy');
  }
  return {};
};

export const actions: Actions = {
  default: async ({ request, cookies }) => {
    const form = await request.formData();
    const username = String(form.get('username') ?? '');
    const password = String(form.get('password') ?? '');

    if (!verifyCredentials(username, password)) {
      return fail(401, { error: 'Invalid credentials' });
    }

    cookies.set(SESSION_COOKIE, buildSessionValue(), {
      path: '/',
      httpOnly: true,
      sameSite: 'lax',
      secure: false,
      maxAge: 60 * 60 * 24 * 7
    });

    throw redirect(303, '/economy');
  }
};
