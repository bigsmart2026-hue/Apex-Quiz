/**
 * Apex Arena host APIs: content library, drafts, publishing, and async
 * AI generation jobs. Player/room realtime APIs arrive in later milestones.
 */
import { apiFetch, publicApiFetch } from './apiClient';

const BASE = '/api/arena/v1';

const unwrap = (response) => response?.data ?? response;

export async function listArenaQuizzes({ limit = 20, offset = 0, status } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (status) params.set('status', status);
  const response = await apiFetch(`${BASE}/quizzes?${params.toString()}`);
  return unwrap(response);
}

export async function getArenaQuiz(quizId) {
  const response = await apiFetch(`${BASE}/quizzes/${quizId}`);
  return unwrap(response);
}

export async function createArenaQuiz(payload) {
  const response = await apiFetch(`${BASE}/quizzes`, { method: 'POST', json: payload });
  return unwrap(response);
}

export async function updateArenaQuiz(quizId, payload) {
  const response = await apiFetch(`${BASE}/quizzes/${quizId}`, {
    method: 'PATCH',
    json: payload,
  });
  return unwrap(response);
}

export async function deleteArenaQuiz(quizId) {
  const response = await apiFetch(`${BASE}/quizzes/${quizId}`, { method: 'DELETE' });
  return unwrap(response);
}

export async function duplicateArenaQuiz(quizId) {
  const response = await apiFetch(`${BASE}/quizzes/${quizId}/duplicate`, { method: 'POST' });
  return unwrap(response);
}

export async function publishArenaQuiz(quizId) {
  const response = await apiFetch(`${BASE}/quizzes/${quizId}/publish`, { method: 'POST' });
  return unwrap(response);
}

export async function getArenaDraft(quizId) {
  const response = await apiFetch(`${BASE}/quizzes/${quizId}/draft`);
  return unwrap(response);
}

export async function getArenaVersion(quizId, versionId) {
  const response = await apiFetch(`${BASE}/quizzes/${quizId}/versions/${versionId}`);
  return unwrap(response);
}

export async function generateArenaFromTopic({
  title,
  subject,
  topic,
  questionCount,
  difficulty,
  questionTypes,
  autoPublish = false,
}) {
  const response = await apiFetch(`${BASE}/quizzes/generate/topic`, {
    method: 'POST',
    json: {
      title: title || undefined,
      subject: subject || undefined,
      topic,
      question_count: questionCount,
      difficulty,
      question_types: questionTypes,
      auto_publish: autoPublish,
    },
  });
  return unwrap(response);
}

export async function generateArenaFromPdf(file, {
  title,
  subject,
  topic,
  questionCount,
  difficulty,
  questionTypes,
  autoPublish = false,
}) {
  const formData = new FormData();
  formData.append('file', file, file.name);
  formData.append('question_count', String(questionCount));
  formData.append('difficulty', difficulty || 'medium');
  formData.append('question_types', (questionTypes || ['mcq']).join(','));
  formData.append('auto_publish', autoPublish ? 'true' : 'false');
  if (title) formData.append('title', title);
  if (subject) formData.append('subject', subject);
  if (topic) formData.append('topic', topic);

  const response = await apiFetch(`${BASE}/quizzes/generate/pdf`, {
    method: 'POST',
    formData,
  });
  return unwrap(response);
}

export async function getArenaJob(jobId) {
  const response = await apiFetch(`${BASE}/jobs/${jobId}`);
  return unwrap(response);
}

function participantHeaders(participantToken) {
  return { 'X-Arena-Participant': participantToken };
}

export async function createArenaRoom(payload) {
  const response = await apiFetch(`${BASE}/rooms`, { method: 'POST', json: payload });
  return unwrap(response);
}

export async function joinArenaRoom(payload) {
  const response = await publicApiFetch(`${BASE}/rooms/join`, {
    method: 'POST',
    json: payload,
  });
  return unwrap(response);
}

export async function listHostedArenaRooms(limit = 20) {
  const response = await apiFetch(`${BASE}/rooms/hosted?limit=${limit}`);
  return unwrap(response);
}

export async function getArenaRoom(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}`, {
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function getArenaRoomResults(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/results`, {
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function getHostedArenaRoomResults(roomId) {
  const response = await apiFetch(`${BASE}/rooms/hosted/${roomId}/results`);
  return unwrap(response);
}

export async function rematchArenaRoom(roomId) {
  const response = await apiFetch(`${BASE}/rooms/hosted/${roomId}/rematch`, {
    method: 'POST',
  });
  return unwrap(response);
}

export async function getArenaWsTicket(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/ticket`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function updateArenaRoomSettings(roomId, participantToken, payload) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/settings`, {
    method: 'PATCH',
    json: payload,
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function startArenaRoom(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/start`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function submitArenaAnswer(roomId, participantToken, selectedOptionId) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/answers`, {
    method: 'POST',
    json: { selected_option_id: selectedOptionId },
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function revealArenaQuestion(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/reveal`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function pauseArenaRoom(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/pause`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function resumeArenaRoom(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/resume`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function cancelArenaRoom(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/cancel`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function nextArenaQuestion(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/next`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function endArenaRoom(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/end`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function kickArenaParticipant(roomId, participantToken, participantId) {
  const response = await publicApiFetch(
    `${BASE}/rooms/${roomId}/kick/${participantId}`,
    {
      method: 'POST',
      headers: participantHeaders(participantToken),
    },
  );
  return unwrap(response);
}

export async function setArenaReady(roomId, participantToken, ready) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/ready`, {
    method: 'POST',
    json: { ready },
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function leaveArenaRoom(roomId, participantToken) {
  const response = await publicApiFetch(`${BASE}/rooms/${roomId}/leave`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export async function listArenaEvents({ limit = 20, offset = 0, status } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (status) params.set('status', status);
  const response = await apiFetch(`${BASE}/events?${params.toString()}`);
  return unwrap(response);
}

export async function createArenaEvent(payload) {
  const response = await apiFetch(`${BASE}/events`, { method: 'POST', json: payload });
  return unwrap(response);
}

export async function getArenaEvent(eventId) {
  const response = await apiFetch(`${BASE}/events/${eventId}`);
  return unwrap(response);
}

export async function updateArenaEvent(eventId, payload) {
  const response = await apiFetch(`${BASE}/events/${eventId}`, {
    method: 'PATCH',
    json: payload,
  });
  return unwrap(response);
}

export async function deleteArenaEvent(eventId) {
  const response = await apiFetch(`${BASE}/events/${eventId}`, { method: 'DELETE' });
  return unwrap(response);
}

export async function publishArenaEvent(eventId) {
  const response = await apiFetch(`${BASE}/events/${eventId}/publish`, {
    method: 'POST',
  });
  return unwrap(response);
}

export async function claimArenaEventResult(eventId, participantToken) {
  const response = await apiFetch(`${BASE}/events/${eventId}/claim`, {
    method: 'POST',
    headers: participantHeaders(participantToken),
  });
  return unwrap(response);
}

export function arenaWsUrl() {
  if (import.meta.env.VITE_ARENA_WS_URL) return import.meta.env.VITE_ARENA_WS_URL;
  if (import.meta.env.DEV) return 'ws://localhost:8001/ws/arena';
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}/ws/arena`;
}

const TERMINAL = new Set(['succeeded', 'failed']);

/**
 * Poll an Arena generation job until it succeeds or fails.
 * @param {string} jobId
 * @param {{onProgress?: (job: object) => void, intervalMs?: number, timeoutMs?: number, signal?: AbortSignal}} options
 */
export async function waitForArenaJob(jobId, {
  onProgress,
  intervalMs = 1500,
  timeoutMs = 5 * 60 * 1000,
  signal,
} = {}) {
  const startedAt = Date.now();
  let lastJob = null;

  while (true) {
    if (signal?.aborted) {
      throw new DOMException('Generation cancelled', 'AbortError');
    }
    const job = await getArenaJob(jobId);
    lastJob = job;
    onProgress?.(job);

    if (TERMINAL.has(job.status)) {
      if (job.status === 'failed') {
        throw new Error(job.error || 'Arena generation failed');
      }
      return job;
    }
    if (Date.now() - startedAt > timeoutMs) {
      const error = new Error('Arena generation is taking longer than expected. Check the worker and try again.');
      error.job = lastJob;
      throw error;
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}

export function arenaErrorMessage(err) {
  if (err?.name === 'BackendUnavailableError' || err?.code === 'BACKEND_UNAVAILABLE') {
    return 'The backend is not reachable. Start the API on port 8000 and try again.';
  }
  if (err?.status === 404) {
    if (err.message && !err.message.includes('Arena is not enabled')) {
      return err.message;
    }
    return 'Arena is not enabled on this server yet. Set ARENA_ENABLED=true in the backend environment and restart it.';
  }
  if (err?.code === 'TIER_LIMIT_EXCEEDED') {
    return `${err.message} Upgrade your plan or try again next month.`;
  }
  return err?.message || 'Something went wrong. Please try again.';
}

export { BASE as ARENA_API_BASE };
