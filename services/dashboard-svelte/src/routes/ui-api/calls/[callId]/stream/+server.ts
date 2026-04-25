import { apiRequest } from '$lib/server/api';
import { error } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export const GET: RequestHandler = async ({ locals, params, request }) => {
  if (!locals.isAuthed) {
    throw error(401, 'Authentication required');
  }

  const encoder = new TextEncoder();
  let cancelled = false;

  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      const send = (chunk: string) => {
        controller.enqueue(encoder.encode(chunk));
      };

      request.signal.addEventListener('abort', () => {
        cancelled = true;
        try {
          controller.close();
        } catch {
          // ignored
        }
      });

      (async () => {
        let lastFingerprint: string | null = null;

        while (!cancelled) {
          try {
            const [call, transcript, override, economics] = await Promise.all([
              apiRequest<Record<string, unknown>>(`/v1/calls/${params.callId}`),
              apiRequest<Array<Record<string, unknown>>>(`/v1/calls/${params.callId}/transcript`),
              apiRequest<{ text: string | null }>(`/v1/calls/${params.callId}/next-turn`),
              apiRequest<Record<string, unknown>>(`/v1/calls/${params.callId}/economics`)
            ]);

            const fingerprint = JSON.stringify({
              updated_at: call.updated_at,
              status: call.status,
              override: override.text,
              turn_count: transcript.length,
              last_turn_id: transcript.length ? transcript[transcript.length - 1]?.id : null,
              total_estimated_usdc: economics.total_estimated_usdc
            });

            if (fingerprint !== lastFingerprint) {
              send(
                `event: snapshot\ndata: ${JSON.stringify({
                  call,
                  transcript,
                  override: override.text,
                  economics
                })}\n\n`
              );
              lastFingerprint = fingerprint;
            } else {
              send(': heartbeat\n\n');
            }
          } catch (err) {
            const detail = err instanceof Error ? err.message : 'Unknown stream error';
            send(`event: error\ndata: ${JSON.stringify({ detail })}\n\n`);
          }

          await sleep(1000);
        }
      })().catch(() => {
        if (!cancelled) {
          cancelled = true;
          try {
            controller.close();
          } catch {
            // ignored
          }
        }
      });
    },
    cancel() {
      cancelled = true;
    }
  });

  return new Response(stream, {
    headers: {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      Connection: 'keep-alive',
      'X-Accel-Buffering': 'no'
    }
  });
};
