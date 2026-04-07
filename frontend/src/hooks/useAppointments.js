import { useState, useEffect, useCallback } from "react";
import { getAppointments, addAppointment as apiAddAppointment, updateAppointment as apiUpdateAppointment, cancelAppointment as apiCancelAppointment } from "../services/appointmentService";
import toast from "react-hot-toast";
import api from "../services/api";

export const useAppointments = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchAppointments = useCallback(async () => {
    setLoading(true);
    try {
      const result = await getAppointments();
      // Ensure result is always an array for safe rendering
      setData(Array.isArray(result) ? result : []);
      setError(null);
    } catch (err) {
      console.error("API Error in useAppointments:", err);
      setError("Failed to fetch appointments.");
      setData([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAppointments();
  }, [fetchAppointments]);

  const addAppointment = async (apptData) => {
    try {
      await apiAddAppointment(apptData);
      await fetchAppointments();
      return true;
    } catch (err) {
      console.error("Failed to add appointment", err);
      toast.error("Failed to add appointment");
      return false;
    }
  };

  const updateAppointment = async (id, apptData) => {
    try {
      await apiUpdateAppointment(id, apptData);
      await fetchAppointments();
      return true;
    } catch (err) {
      console.error("Failed to update appointment", err);
      toast.error("Failed to update appointment");
      return false;
    }
  };

  const cancelAppointment = async (id) => {
    try {
      await apiCancelAppointment(id);
      setData((prev) => prev.map(app => app.id === id ? { ...app, status: "cancelled" } : app));
      toast.success("Appointment cancelled");
    } catch (err) {
      console.error("Failed to cancel appointment", err);
      toast.error("Failed to cancel appointment");
    }
  };

  const deleteAppointment = async (id) => {
    try {
      await api.delete(`/appointments/${id}`);
      setData((prev) => prev.filter(app => app.id !== id));
      toast.success("Appointment deleted successfully!");
    } catch (err) {
      console.error("Failed to delete appointment", err);
      toast.error("Failed to delete appointment");
    }
  };

  return { data, loading, error, refetch: fetchAppointments, addAppointment, updateAppointment, cancelAppointment, deleteAppointment };
};
