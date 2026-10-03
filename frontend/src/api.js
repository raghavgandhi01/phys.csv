const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8765';

export async function sendMessage(sessionId, message) {
  const res = await fetch(`${BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: sessionId, message }),
  });
  if (!res.ok) throw new Error(`Chat failed: ${res.status}`);
  return res.json();
}

/**
 * Generate dataset via SSE stream.
 * onEvent(event) called for each pipeline update.
 * Returns Promise that resolves with final data, or rejects with a human-readable error.
 */
export function generateDataset(sessionId, userDescription, onEvent) {
  return new Promise((resolve, reject) => {
    fetch(`${BASE}/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId, user_description: userDescription }),
    }).then(res => {
      if (!res.ok) {
        reject(new Error(`Server error ${res.status} — is the backend running?`));
        return;
      }

      const reader  = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      function read() {
        reader.read().then(({ done, value }) => {
          if (done) {
            // Stream closed without a 'complete' event — server was killed or crashed
            reject(new Error(
              'Connection lost mid-pipeline (server restarted or crashed). ' +
              'Please restart the backend and try again.'
            ));
            return;
          }

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          buffer = lines.pop(); // keep incomplete line

          for (const line of lines) {
            if (!line.startsWith('data: ')) continue;
            try {
              const event = JSON.parse(line.slice(6));
              onEvent(event);
              if (event.status === 'complete') { resolve(event.data); return; }
              if (event.status === 'failed' && event.layer === 'pipeline') {
                reject(new Error(event.message)); return;
              }
            } catch (_) { /* skip malformed */ }
          }
          read();
        }).catch(err => {
          reject(new Error(
            'Network connection dropped. Make sure the backend server is running on port 8765.'
          ));
        });
      }
      read();
    }).catch(err => {
      reject(new Error(
        'Cannot reach backend. Start it with: python -m uvicorn backend.app:app --host 0.0.0.0 --port 8765 --reload'
      ));
    });
  });
}
