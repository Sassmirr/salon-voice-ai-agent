import { useState, useEffect, useCallback } from "react";
import { getCallLogs } from "../services/callService";

export const useCallLogs = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchCallLogs = useCallback(async () => {
    setLoading(true);
    try {
      const result = await getCallLogs();
      setData(result || []);
      setError(null);
    } catch (err) {
      setError("Failed to fetch call logs.");
      setData([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchCallLogs();
  }, [fetchCallLogs]);

  return { data, loading, error, refetch: fetchCallLogs };
};
