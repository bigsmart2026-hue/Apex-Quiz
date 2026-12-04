const SHARE_VERSION = 1;
const MAX_ENCODED_LENGTH = 8000;

function encodeBase64Url(text) {
  const bytes = new TextEncoder().encode(text);
  let binary = '';
  bytes.forEach((byte) => {
    binary += String.fromCharCode(byte);
  });
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function decodeBase64Url(value) {
  const padded = value.replace(/-/g, '+').replace(/_/g, '/');
  const base64 = padded + '='.repeat((4 - (padded.length % 4)) % 4);
  const binary = atob(base64);
  const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

export function encodeSharePayload(payload) {
  if (!payload || typeof payload !== 'object') {
    throw new Error('A result payload is required.');
  }
  const encoded = encodeBase64Url(
    JSON.stringify({ ...payload, v: SHARE_VERSION }),
  );
  if (encoded.length > MAX_ENCODED_LENGTH) {
    throw new Error('This result is too large to share.');
  }
  return encoded;
}

export function decodeSharePayload(encoded) {
  if (!encoded || typeof encoded !== 'string' || encoded.length > MAX_ENCODED_LENGTH) {
    return null;
  }
  try {
    const payload = JSON.parse(decodeBase64Url(encoded));
    if (payload?.v !== SHARE_VERSION) return null;
    if (payload.kind !== 'quiz' && payload.kind !== 'arena') return null;
    return payload;
  } catch {
    return null;
  }
}

export function buildShareUrl(payload) {
  if (typeof window === 'undefined') {
    throw new Error('Sharing requires a browser.');
  }
  return new URL(`/share/${encodeSharePayload(payload)}`, window.location.origin).toString();
}

async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.setAttribute('readonly', '');
  textarea.style.position = 'fixed';
  textarea.style.opacity = '0';
  document.body.appendChild(textarea);
  textarea.select();
  const copied = document.execCommand('copy');
  document.body.removeChild(textarea);
  if (!copied) throw new Error('Clipboard access is unavailable.');
}

export async function shareOrCopy({ title, text, url }) {
  if (typeof navigator !== 'undefined' && typeof navigator.share === 'function') {
    try {
      await navigator.share({ title, text, url });
      return 'shared';
    } catch (error) {
      if (error?.name === 'AbortError') return 'cancelled';
    }
  }
  await copyText(url);
  return 'copied';
}
