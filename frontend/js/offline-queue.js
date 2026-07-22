/**
 * Offline queue for attendance actions. Rural schools are the whole
 * point of this problem statement, and rural connectivity is
 * unreliable — so every attendance-marking call goes through here
 * instead of a bare fetch(). If the network request fails (offline, or
 * the backend's briefly unreachable), the action is saved to
 * localStorage and retried automatically once the browser reports
 * being back online, or when flushQueue() is called manually (e.g. a
 * "Sync Now" button).
 *
 * File uploads (face/QR photos) are stored as base64 data URLs since
 * Blobs can't go into localStorage directly — reconstructed into a
 * real Blob on flush. Fine at the scale this runs at (a classroom's
 * worth of queued photos in a day, not thousands).
 */
const QUEUE_KEY = 'attendance_offline_queue';

function readQueue() {
  try {
    return JSON.parse(localStorage.getItem(QUEUE_KEY) || '[]');
  } catch (e) {
    return [];
  }
}

function writeQueue(queue) {
  localStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
}

function queueLength() {
  return readQueue().length;
}

async function blobToDataURL(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });
}

async function dataURLToBlob(dataURL) {
  const res = await fetch(dataURL);
  return res.blob();
}

/**
 * Attempts a fetch immediately. If it fails (network error - not an
 * HTTP error status, which means the server WAS reachable and
 * responded, just with a rejection), the request is queued for later
 * and this returns { queued: true } instead of throwing.
 *
 * `body` can be a plain object (sent as JSON) or a FormData containing
 * a single File/Blob under `fileField` (sent as multipart).
 */
async function sendOrQueue(url, { method = 'POST', authToken, body, fileField } = {}) {
  const headers = {};
  if (authToken) headers['Authorization'] = `Bearer ${authToken}`;

  const doSend = async () => {
    if (fileField && body instanceof FormData) {
      return fetch(url, { method, headers, body });
    }
    headers['Content-Type'] = 'application/json';
    return fetch(url, { method, headers, body: JSON.stringify(body) });
  };

  try {
    const res = await doSend();
    return { queued: false, response: res };
  } catch (networkError) {
    // Genuine network failure (offline, DNS, connection refused) —
    // queue it. An HTTP error status doesn't land here since fetch()
    // only rejects on actual network failure, not 4xx/5xx.
    const entry = { url, method, createdAt: new Date().toISOString() };

    if (fileField && body instanceof FormData) {
      const file = body.get(fileField);
      entry.type = 'formdata';
      entry.fileField = fileField;
      entry.fileDataURL = await blobToDataURL(file);
      entry.fileName = file.name || 'capture.jpg';
      entry.otherFields = {};
      for (const [key, val] of body.entries()) {
        if (key !== fileField) entry.otherFields[key] = val;
      }
    } else {
      entry.type = 'json';
      entry.body = body;
    }

    const queue = readQueue();
    queue.push(entry);
    writeQueue(queue);
    return { queued: true };
  }
}

async function flushQueue(authToken, onProgress) {
  const queue = readQueue();
  if (queue.length === 0) return { synced: 0, remaining: 0 };

  const remaining = [];
  let synced = 0;

  for (const entry of queue) {
    try {
      const headers = authToken ? { Authorization: `Bearer ${authToken}` } : {};
      let res;

      if (entry.type === 'formdata') {
        const blob = await dataURLToBlob(entry.fileDataURL);
        const fd = new FormData();
        fd.append(entry.fileField, blob, entry.fileName);
        for (const [k, v] of Object.entries(entry.otherFields || {})) fd.append(k, v);
        res = await fetch(entry.url, { method: entry.method, headers, body: fd });
      } else {
        headers['Content-Type'] = 'application/json';
        res = await fetch(entry.url, { method: entry.method, headers, body: JSON.stringify(entry.body) });
      }

      if (res.ok) {
        synced++;
      } else {
        remaining.push(entry); // server rejected it (e.g. 401) - keep for manual review, don't silently drop
      }
    } catch (e) {
      remaining.push(entry); // still offline, try again next time
    }
    if (onProgress) onProgress(synced, queue.length);
  }

  writeQueue(remaining);
  return { synced, remaining: remaining.length };
}

// Auto-sync whenever the browser regains connectivity
window.addEventListener('online', () => {
  const token = localStorage.getItem('auth_token');
  if (queueLength() > 0) {
    flushQueue(token).then(({ synced }) => {
      if (synced > 0 && window.toaster) {
        window.toaster.show(`Synced ${synced} queued attendance record(s)`, 'success');
      }
    });
  }
});
