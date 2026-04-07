import { useState, useEffect, useCallback } from "react";
import { getAnalytics } from "../services/analyticsService";

export const useAnalytics = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const result = await getAnalytics();
      setData(result);
      setError(null);
    } catch (err) {
      setError("Failed to fetch analytics.");
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAnalytics();
  }, [fetchAnalytics]);

  return { data, loading, error, refetch: fetchAnalytics };
};
