import { useState, useEffect, useCallback, useRef } from "react";
import { getAnalytics } from "../services/analyticsService";
import toast from "react-hot-toast";

export const useAnalytics = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const processedEventIds = useRef(new Set());

  const fetchAnalytics = useCallback(async (isSilent = false) => {
    if (!isSilent) setLoading(true);
    try {
      const result = await getAnalytics();
      setData(result);
      setError(null);
    } catch (err) {
      setError("Failed to fetch analytics.");
      setData(null);
    } finally {
      if (!isSilent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAnalytics();
    
    // Setup real-time updates via WebSocket
    const baseUrl = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
    const wsUrl = baseUrl.replace(/^http/, "ws") + "/ws/dashboard-updates";
    
    let socket;
    let reconnectTimer;

    const connect = () => {
      socket = new WebSocket(wsUrl);
      
      socket.onopen = () => {
        console.log("✅ WebSocket connected. Syncing data...");
        fetchAnalytics(true); // Silent sync on reconnect
      };

      socket.onmessage = (event) => {
        // Legacy support
        if (event.data === "UPDATE_ANALYTICS") {
          fetchAnalytics(true);
          return;
        }

        try {
          const eventData = JSON.parse(event.data);
          
          // ── DEDUPLICATION ──
          if (processedEventIds.current.has(eventData.id)) {
            return;
          }
          processedEventIds.current.add(eventData.id);

          // ── TOAST ALERTS ──
          if (eventData.message) {
            const toastOptions = { 
              duration: 5000,
              icon: eventData.source === 'voice' ? '🎙️' : '🖥️' 
            };

            if (eventData.type === "appointment_cancelled") {
              toast.error(eventData.message, toastOptions);
            } else if (eventData.type === "appointment_created") {
              toast.success(eventData.message, toastOptions);
            } else {
              toast(eventData.message, toastOptions);
            }
          }

          // Always sync data on any valid event
          fetchAnalytics(true);

        } catch (e) {
          console.warn("⚠️ WebSocket message error:", e);
        }
      };

      socket.onclose = () => {
        console.warn("⚠️ WebSocket disconnected. Reconnecting in 5s...");
        reconnectTimer = setTimeout(connect, 5000);
      };

      socket.onerror = (err) => {
        console.error("❌ WebSocket error:", err);
        socket.close();
      };
    };

    connect();

    return () => {
      if (socket) socket.close();
      if (reconnectTimer) clearTimeout(reconnectTimer);
    };
  }, [fetchAnalytics]);

  return { data, loading, error, refetch: fetchAnalytics };
};
