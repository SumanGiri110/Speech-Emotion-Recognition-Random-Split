import { useState, useEffect, useRef, useCallback } from "react";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;
const MAX_RECONNECT_ATTEMPTS = 5;
const RECONNECT_DELAY = 3000;

export function useWebSocket() {
  const [isConnected, setIsConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const messageHandlerRef = useRef<((data: any) => void) | null>(null);
  const reconnectAttemptsRef = useRef(0);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const isIntentionalCloseRef = useRef(false);

  const connect = useCallback(() => {
    // Clean up any existing connection
    if (wsRef.current) {
      isIntentionalCloseRef.current = true;
      wsRef.current.close();
      wsRef.current = null;
    }

    const token = localStorage.getItem("jwt_token");
    if (!token) {
      console.error("No JWT token found.");
      return;
    }

    const protocol = BACKEND_URL.startsWith("https") ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${new URL(BACKEND_URL).host}/api/ws/emotion-stream?token=${token}`;

    console.log("WS connecting...");
    isIntentionalCloseRef.current = false;
    const socket = new WebSocket(wsUrl);
    wsRef.current = socket;

    socket.onopen = () => {
      setIsConnected(true);
      setError(null);
      reconnectAttemptsRef.current = 0;
      console.log("WebSocket connected.");
    };

    socket.onclose = (event) => {
      setIsConnected(false);
      setError(event.reason || "Connection closed");
      console.log("WebSocket disconnected:", event.code, event.reason);

      // Don't reconnect if intentionally closed or auth/server error
      const noRetry = [1000, 1005, 4401, 4403, 4500];
      if (isIntentionalCloseRef.current || noRetry.includes(event.code)) {
        return;
      }

      if (reconnectAttemptsRef.current < MAX_RECONNECT_ATTEMPTS) {
        reconnectAttemptsRef.current++;
        console.log(`WS reconnect attempt ${reconnectAttemptsRef.current}/${MAX_RECONNECT_ATTEMPTS}`);
        reconnectTimeoutRef.current = setTimeout(connect, RECONNECT_DELAY);
      } else {
        console.error("WS max reconnect attempts reached.");
        setError("Connection failed after multiple attempts. Please refresh.");
      }
    };

    socket.onerror = () => {
      setError("WebSocket connection error");
      socket.close();
    };

    socket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        setLastMessage(data);
        if (messageHandlerRef.current) {
          messageHandlerRef.current(data);
        }
      } catch (err) {
        console.error("Failed to parse WS message", err);
      }
    };
  }, []); // empty deps — stable reference

  useEffect(() => {
    connect();
    return () => {
      isIntentionalCloseRef.current = true;
      if (reconnectTimeoutRef.current) clearTimeout(reconnectTimeoutRef.current);
      wsRef.current?.close();
    };
  }, [connect]);

  const sendJsonMessage = useCallback((message: any) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(message));
    }
  }, []);

  const disconnect = useCallback(() => {
    isIntentionalCloseRef.current = true;
    if (reconnectTimeoutRef.current) clearTimeout(reconnectTimeoutRef.current);
    wsRef.current?.close(1000, "user_disconnect");
    wsRef.current = null;
    setIsConnected(false);
  }, []);

  const onMessage = useCallback((handler: (data: any) => void) => {
    messageHandlerRef.current = handler;
  }, []);

  const offMessage = useCallback(() => {
    messageHandlerRef.current = null;
  }, []);

  return { isConnected, lastMessage, sendJsonMessage, onMessage, offMessage, disconnect, error };
}