import { env } from '$env/dynamic/private';
import { error } from '@sveltejs/kit';

export type Json = Record<string, unknown> | unknown[];

function apiBaseUrl(): string {
  return env.API_BASE_URL || 'http://api:8000';
}

function apiToken(): string {
  const token = env.API_AUTH_TOKEN;
  if (!token) {
    throw error(500, 'API_AUTH_TOKEN is not configured');
  }
  return token;
}

export async function apiRequest<T = Json>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers || {});
  headers.set('Authorization', `Bearer ${apiToken()}`);
  if (!headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(`${apiBaseUrl()}${path}`, {
    ...init,
    headers
  });

  const text = await response.text();
  const payload = text ? safeJson(text) : null;

  if (!response.ok) {
    const detail =
      payload && typeof payload === 'object' && payload !== null && 'detail' in payload
        ? (payload as { detail: unknown }).detail
        : payload || `HTTP ${response.status}`;
    throw error(response.status, typeof detail === 'string' ? detail : JSON.stringify(detail));
  }

  return (payload as T) ?? ({} as T);
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}
