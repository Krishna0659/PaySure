import { WS_ORIGIN } from '@/lib/config';
import { useState, useEffect, useRef, useCallback } from 'react';

const WS_BASE = WS_ORIGIN;
const MAX_RETRIES = 5;
const BASE_BACKOFF_MS = 1000;

/**
 * useWebSocketChat — real-time chat hook for invoice rooms.
 *
 * @param {string} invoiceId  - The invoice UUID to connect to
 * @param {object} options
 * @param {boolean} options.enabled   - Connect only when true (e.g. chat tab active)
 * @param {function} options.getToken - Clerk getToken() function
 * @param {function} options.onMessage - Called with each incoming message object
 * @returns {{ connected: boolean, sendMessage: function }}
 */
export function useWebSocketChat(invoiceId, { enabled, getToken, onMessage }) {
  const [connected, setConnected] = useState(false);
  const wsRef = useRef(null);
  const retryCountRef = useRef(0);
  const retryTimerRef = useRef(null);
  const isMountedRef = useRef(true);

  const cleanup = useCallback(() => {
    if (retryTimerRef.current) {
      clearTimeout(retryTimerRef.current);
      retryTimerRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.onclose = null; // prevent reconnect on intentional close
      wsRef.current.close();
      wsRef.current = null;
    }
    setConnected(false);
  }, []);

  const connect = useCallback(async function connectSocket() {
    if (!isMountedRef.current || !invoiceId) return;

    try {
      const token = await getToken({ skipCache: true });
      if (!token || !isMountedRef.current) return;

      const url = `${WS_BASE}/api/v1/ws/chat/${invoiceId}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!isMountedRef.current) { ws.close(); return; }
        retryCountRef.current = 0;
        ws.send(JSON.stringify({type: 'authenticate', token}));
      };

      ws.onmessage = (event) => {
        if (!isMountedRef.current) return;
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'authenticated') { setConnected(true); return; }
          if (msg.error) return; // server-side error frame, ignore
          onMessage?.(msg);
        } catch {
          // malformed frame — ignore
        }
      };

      ws.onerror = () => {
        // onerror is always followed by onclose — handle reconnect there
      };

      ws.onclose = (event) => {
        if (!isMountedRef.current) return;
        setConnected(false);
        wsRef.current = null;

        // Expired short-lived tokens (4001) retry with a fresh Clerk token.
        // Disabled/unauthorized accounts (4003) and missing rooms (4004) stop.
        if (event.code === 4003 || event.code === 4004) return;

        if (retryCountRef.current < MAX_RETRIES) {
          const delay = BASE_BACKOFF_MS * Math.pow(2, retryCountRef.current);
          retryCountRef.current += 1;
          retryTimerRef.current = setTimeout(() => {
            if (isMountedRef.current) connectSocket();
          }, delay);
        }
      };
    } catch {
      // getToken failed — don't retry
    }
  }, [invoiceId, getToken, onMessage]);

  useEffect(() => {
    isMountedRef.current = true;

    if (enabled && invoiceId) {
      retryCountRef.current = 0;
      connect();
    }

    return () => {
      isMountedRef.current = false;
      cleanup();
    };
  }, [enabled, invoiceId]); // eslint-disable-line react-hooks/exhaustive-deps

  const sendMessage = useCallback((content, fileUrl = null, fileName = null) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ content, file_url: fileUrl, file_name: fileName }));
    }
  }, []);

  return { connected, sendMessage };
}
