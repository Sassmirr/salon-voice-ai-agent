import React, { useState, useMemo } from "react";
import AppointmentTable from "../components/tables/AppointmentTable";
import { useAppointments } from "../hooks/useAppointments";
import { useServices } from "../hooks/useServices";
import { Plus, Loader2, X } from "lucide-react";
import toast from "react-hot-toast";
import ConfirmModal from "../components/modals/ConfirmModal";

const ITEMS_PER_PAGE = 8;

const Appointments = () => {
  const { data, loading, error, cancelAppointment, addAppointment, updateAppointment, deleteAppointment } = useAppointments();
  const { data: services } = useServices();

  const [dateFilter, setDateFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");

  const [page, setPage] = useState(1);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [modalType, setModalType] = useState("add");

  const [confirmModal, setConfirmModal] = useState({
    isOpen: false, id: null, actionType: null, title: "", message: ""
  });

  const [formData, setFormData] = useState({
    id: null,
    name: "",
    phone: "",
    service: "",
    date: "",
    time: "",
    status: "booked"
  });

  // ✅ Filtering
  const filteredData = useMemo(() => {
    if (!Array.isArray(data)) return [];
    let filtered = [...data];

    if (statusFilter !== "all") {
      filtered = filtered.filter(app => {
        const query = statusFilter.toLowerCase();
        if (query === "confirmed") return app.status === "booked" || app.status === "confirmed";
        return app.status === query;
      });
    }

    const today = new Date().toISOString().split("T")[0];

    if (dateFilter === "today") {
      filtered = filtered.filter(app => app.date === today);
    } else if (dateFilter === "week") {
      const weekAgo = new Date();
      weekAgo.setDate(weekAgo.getDate() - 7);
      filtered = filtered.filter(app => new Date(app.date) >= weekAgo);
    } else if (dateFilter === "month") {
      const monthAgo = new Date();
      monthAgo.setMonth(monthAgo.getMonth() - 1);
      filtered = filtered.filter(app => new Date(app.date) >= monthAgo);
    }

    return filtered;
  }, [data, dateFilter, statusFilter]);

  // ✅ Pagination Logic
  const totalPages = Math.ceil(filteredData.length / ITEMS_PER_PAGE);

  const paginatedData = useMemo(() => {
    const start = (page - 1) * ITEMS_PER_PAGE;
    return filteredData.slice(start, start + ITEMS_PER_PAGE);
  }, [filteredData, page]);

  // Reset page when filters change
  React.useEffect(() => {
    setPage(1);
  }, [dateFilter, statusFilter]);

  const handleEditClick = (appt) => {
    setModalType("edit");
    setFormData({
      id: appt.id,
      name: appt.name || "",
      phone: appt.phone || "",
      service: appt.service || "",
      date: appt.date || "",
      time: appt.time || "",
      status: appt.status || "booked"
    });
    setIsModalOpen(true);
  };

  const handleAddClick = () => {
    setModalType("add");
    setFormData({
      id: null,
      name: "",
      phone: "",
      service: services?.[0]?.name || "",
      date: new Date().toISOString().split("T")[0],
      time: "10:00",
      status: "booked"
    });
    setIsModalOpen(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    let success = false;

    if (modalType === "add") {
      success = await addAppointment(formData);
      if (success) toast.success("Appointment added!");
    } else {
      success = await updateAppointment(formData.id, formData);
      if (success) toast.success("Appointment updated!");
    }

    if (success) setIsModalOpen(false);
  };

  const handleCancelTrigger = (id) => {
    setConfirmModal({
      isOpen: true,
      id,
      actionType: "cancel",
      title: "Cancel Appointment",
      message: "Are you sure?"
    });
  };

  const handleDeleteTrigger = (id) => {
    setConfirmModal({
      isOpen: true,
      id,
      actionType: "delete",
      title: "Delete Appointment",
      message: "This cannot be undone."
    });
  };

  const executeConfirmAction = async () => {
    if (confirmModal.actionType === "cancel") {
      await cancelAppointment(confirmModal.id);
    } else if (confirmModal.actionType === "delete") {
      await deleteAppointment(confirmModal.id);
    }
    setConfirmModal({ ...confirmModal, isOpen: false, id: null });
  };

  if (loading) {
    return (
      <div className="flex h-[50vh] items-center justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-indigo-600" />
      </div>
    );
  }

  if (error) {
    return <div className="p-4 text-sm text-red-500">{error}</div>;
  }

  return (
    <div className="flex-1 p-4 space-y-4">

      {/* 🔥 Header Row (Filters + Button Together) */}
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold">Appointments</h2>

        <div className="flex items-center gap-2">

          <select
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value)}
            className="h-8 px-2 text-sm rounded bg-gray-800"
          >
            <option value="all">All Time</option>
            <option value="today">Today</option>
            <option value="week">Week</option>
            <option value="month">Month</option>
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-8 px-2 text-sm rounded bg-gray-800"
          >
            <option value="all">All Status</option>
            <option value="confirmed">Confirmed</option>
            <option value="cancelled">Cancelled</option>
          </select>

          <button
            onClick={handleAddClick}
            className="flex items-center gap-1 px-3 py-1.5 text-sm bg-indigo-600 rounded hover:bg-indigo-700"
          >
            <Plus className="h-4 w-4" />
            Add Appointment
          </button>

        </div>
      </div>

      {/* ✅ Table */}
      <AppointmentTable
        appointments={paginatedData}
        onCancel={handleCancelTrigger}
        onEdit={handleEditClick}
        onDelete={handleDeleteTrigger}
      />

      {/* 🔥 Pagination */}
      {totalPages > 1 && (
        <div className="flex justify-between items-center text-sm">
          <button
            onClick={() => setPage((p) => Math.max(p - 1, 1))}
            className="px-3 py-1 bg-gray-800 rounded"
          >
            Prev
          </button>

          <span>
            Page {page} / {totalPages}
          </span>

          <button
            onClick={() => setPage((p) => Math.min(p + 1, totalPages))}
            className="px-3 py-1 bg-gray-800 rounded"
          >
            Next
          </button>
        </div>
      )}

      {/* Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 flex items-center justify-center bg-black/50">
          <div className="bg-gray-900 p-5 rounded-xl w-full max-w-md">
            <div className="flex justify-between mb-4">
              <h3 className="font-semibold">
                {modalType === "add" ? "Add Appointment" : "Edit Appointment"}
              </h3>
              <X onClick={() => setIsModalOpen(false)} className="cursor-pointer" />
            </div>

            <form onSubmit={handleSubmit} className="space-y-3 text-sm">
              <input required placeholder="Name"
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                className="w-full p-2 rounded bg-gray-800" />

              <input required placeholder="Phone"
                value={formData.phone}
                onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                className="w-full p-2 rounded bg-gray-800" />

              <select value={formData.service}
                onChange={(e) => setFormData({ ...formData, service: e.target.value })}
                className="w-full p-2 rounded bg-gray-800">
                {services?.map(s => <option key={s.id}>{s.name}</option>)}
              </select>

              <div className="flex gap-2">
                <input type="date" value={formData.date}
                  onChange={(e) => setFormData({ ...formData, date: e.target.value })}
                  className="w-full p-2 rounded bg-gray-800" />

                <input type="time" value={formData.time}
                  onChange={(e) => setFormData({ ...formData, time: e.target.value })}
                  className="w-full p-2 rounded bg-gray-800" />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setIsModalOpen(false)}
                  className="px-3 py-1 bg-gray-700 rounded">Cancel</button>

                <button type="submit"
                  className="px-3 py-1 bg-indigo-600 rounded">
                  Save
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <ConfirmModal
        isOpen={confirmModal.isOpen}
        title={confirmModal.title}
        message={confirmModal.message}
        confirmText="Confirm"
        isDestructive
        onConfirm={executeConfirmAction}
        onCancel={() => setConfirmModal({ ...confirmModal, isOpen: false })}
      />
    </div>
  );
};

export default Appointments;