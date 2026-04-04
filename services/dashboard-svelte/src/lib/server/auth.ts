import { env } from '$env/dynamic/private';

export const SESSION_COOKIE = 'dashboard_session';

function getUsername(): string {
  return env.DASHBOARD_USERNAME || 'admin';
}

function getPassword(): string {
  return env.DASHBOARD_PASSWORD || '';
}

export function buildSessionValue(): string {
  return `${getUsername()}:${getPassword()}`;
}

export function verifyCredentials(username: string, password: string): boolean {
  return username === getUsername() && password === getPassword();
}

export function isSessionValid(session: string | undefined): boolean {
  if (!session) return false;
  return session === buildSessionValue();
}
