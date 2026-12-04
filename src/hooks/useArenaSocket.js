import { useCallback, useEffect, useRef, useState } from 'react';
import { arenaWsUrl, getArenaWsTicket } from '../services/backend/arenaService';

const TERMINAL_CLOSE_CODES = new Set([1000, 4000, 4003, 4401, 4403]);

export function useArenaSocket({
  roomId,
  participantToken,
  enabled = true,
  onEvent,
}) {
  const [status, setStatus] = useState('idle');
  const socketRef = useRef(null);
  const eventRef = useRef(onEvent);

  useEffect(() => {
    eventRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    if (!enabled || !roomId || !participantToken) {
      setStatus('idle');
      return undefined;
    }

    let cancelled = false;
    let retry = 0;
    let retryTimer = null;

    const connect = async () => {
      if (cancelled) return;
      setStatus(retry === 0 ? 'connecting' : 'reconnecting');
      try {
        const ticket = await getArenaWsTicket(roomId, participantToken);
        if (cancelled) return;
        const socket = new WebSocket(
          `${arenaWsUrl()}?ticket=${encodeURIComponent(ticket.ws_ticket)}`,
        );
        socketRef.current = socket;

        socket.onopen = () => {
          retry = 0;
          setStatus('open');
        };

        socket.onmessage = (message) => {
          let parsed;
          try {
            parsed = JSON.parse(message.data);
          } catch {
            return;
          }
          if (parsed?.v !== 1) return;
          if (parsed.type === 'ping') {
            if (socket.readyState === WebSocket.OPEN) {
              socket.send(JSON.stringify({ v: 1, type: 'pong' }));
            }
            return;
          }
          eventRef.current?.(parsed);
        };

        socket.onclose = (event) => {
          socketRef.current = null;
          if (cancelled) return;
          if (TERMINAL_CLOSE_CODES.has(event.code)) {
            setStatus('closed');
            return;
          }
          retry += 1;
          setStatus('reconnecting');
          retryTimer = setTimeout(connect, Math.min(1000 * retry, 5000));
        };
      } catch (err) {
        if (cancelled) return;
        if (err?.status === 401 || err?.status === 403) {
          setStatus('closed');
          eventRef.current?.({ v: 1, type: 'session.ended', data: {} });
          return;
        }
        retry += 1;
        setStatus('reconnecting');
        retryTimer = setTimeout(connect, Math.min(1000 * retry, 5000));
      }
    };

    connect();

    return () => {
      cancelled = true;
      if (retryTimer) clearTimeout(retryTimer);
      const socket = socketRef.current;
      socketRef.current = null;
      if (socket) {
        try {
          socket.close(1000, 'leaving');
        } catch {
          // ignore
        }
      }
    };
  }, [roomId, participantToken, enabled]);

  const send = useCallback((payload) => {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) return false;
    socket.send(JSON.stringify({ v: 1, ...payload }));
    return true;
  }, []);

  return { status, send };
}

export default useArenaSocket;
