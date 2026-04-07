import React, { useState } from "react";
import { useServices } from "../hooks/useServices";
import { Loader2, Trash2 } from "lucide-react";
import toast from "react-hot-toast";
import ConfirmModal from "../components/modals/ConfirmModal";

const Settings = () => {
  const { data: services, loading, error, addService, deleteService } = useServices();
  const [newName, setNewName] = useState("");
  const [newPrice, setNewPrice] = useState("");
  const [confirmModal, setConfirmModal] = useState({ isOpen: false, serviceId: null });

  const handleAddService = async () => {
    if (!newName || !newPrice) {
      toast.error("Please enter a name and price.");
      return;
    }
    const success = await addService({ name: newName, price: parseInt(newPrice) });
    if (success) {
      setNewName("");
      setNewPrice("");
      toast.success("Service added successfully");
    }
  };

  const handleDeleteTrigger = (id) => {
    setConfirmModal({ isOpen: true, serviceId: id });
  };

  const executeDelete = async () => {
    if (confirmModal.serviceId) {
      await deleteService(confirmModal.serviceId);
    }
    setConfirmModal({ isOpen: false, serviceId: null });
  };

  if (loading) return (
    <div className="flex h-[50vh] items-center justify-center">
      <Loader2 className="h-8 w-8 animate-spin text-indigo-600" />
    </div>
  );

  return (
    <div className="flex-1 space-y-6 p-8 pt-6 max-w-4xl">
      <div className="flex items-center justify-between space-y-2">
        <h2 className="text-3xl font-bold tracking-tight">Settings</h2>
      </div>
      
      {error && (
        <div className="rounded-md bg-destructive/15 p-4 text-destructive border border-destructive/20 text-sm">
          {error}
        </div>
      )}
      
      <div className="grid gap-6">
        <div className="rounded-2xl border bg-card text-card-foreground shadow-sm">
          <div className="px-6 py-4 border-b">
            <h3 className="font-semibold leading-none tracking-tight">Services Map</h3>
            <p className="text-sm text-muted-foreground mt-1.5">Manage services available for customer booking.</p>
          </div>
          <div className="p-6 space-y-4">
            {services?.map((service) => (
              <div key={service.id} className="flex items-center gap-4 bg-muted/30 p-2 rounded-md">
                <div className="flex-1 px-3 text-sm font-medium">{service.name}</div>
                <div className="w-24 text-sm text-muted-foreground pr-4">₹{service.price}</div>
                <button 
                  onClick={() => handleDeleteTrigger(service.id)}
                  className="p-2 text-muted-foreground hover:text-destructive transition-colors hover:bg-destructive/10 rounded-full"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
            
            <div className="border-t pt-4 mt-6 flex items-center gap-4">
               <input 
                 type="text" 
                 placeholder="Service Name" 
                 value={newName}
                 onChange={(e) => setNewName(e.target.value)}
                 className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-sm" 
               />
               <input 
                 type="number" 
                 placeholder="Price" 
                 value={newPrice}
                 onChange={(e) => setNewPrice(e.target.value)}
                 className="flex h-9 w-32 rounded-md border border-input bg-background px-3 py-1 text-sm shadow-sm" 
               />
               <button 
                 onClick={handleAddService}
                 className="bg-gray-700 text-gray-200 hover:bg-gray-600 font-medium h-9 px-4 py-2 inline-flex items-center justify-center rounded-md text-sm transition-colors whitespace-nowrap"
               >
                 Add Service
               </button>
            </div>
          </div>
        </div>
      </div>

      <ConfirmModal
        isOpen={confirmModal.isOpen}
        title="Delete Service"
        message="Are you sure you want to permanently delete this service? This action cannot be undone."
        confirmText="Yes, Delete"
        isDestructive={true}
        onConfirm={executeDelete}
        onCancel={() => setConfirmModal({ isOpen: false, serviceId: null })}
      />
    </div>
  );
};

export default Settings;
