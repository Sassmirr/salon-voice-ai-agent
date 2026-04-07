import { useState, useEffect, useCallback } from "react";
import { getServices, addService as apiAddService, deleteService as apiDeleteService } from "../services/serviceService";
import toast from "react-hot-toast";

export const useServices = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchServices = useCallback(async () => {
    setLoading(true);
    try {
      const result = await getServices();
      setData(result || []);
      setError(null);
    } catch (err) {
      setError("Failed to fetch services.");
      setData([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchServices();
  }, [fetchServices]);

  const addService = async (serviceData) => {
    try {
      await apiAddService(serviceData);
      await fetchServices(); // Refresh after add
      return true;
    } catch (err) {
      console.error("Add failed", err);
      toast.error("Failed to add service");
      return false;
    }
  };

  const deleteService = async (id) => {
    try {
      await apiDeleteService(id);
      setData((prev) => prev.filter(s => s.id !== id));
      toast.success("Service deleted");
    } catch (err) {
      console.error("Delete failed", err);
      toast.error("Failed to delete service");
    }
  };

  return { data, loading, error, refetch: fetchServices, addService, deleteService };
};
