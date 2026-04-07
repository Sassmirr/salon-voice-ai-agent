import React from "react";
import { AlertTriangle } from "lucide-react";

const ConfirmModal = ({ isOpen, title, message, onConfirm, onCancel, confirmText = "Confirm", cancelText = "Cancel", isDestructive = false }) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm">
      <div className="bg-card w-full max-w-sm rounded-2xl shadow-lg border p-6 flex flex-col gap-4">
        <div className="flex items-center gap-3">
          <div className={`p-2 rounded-full ${isDestructive ? 'bg-destructive/10 text-destructive' : 'bg-primary/10 text-primary'}`}>
            <AlertTriangle className="h-6 w-6" />
          </div>
          <h3 className="text-lg font-semibold">{title}</h3>
        </div>
        <p className="text-sm text-muted-foreground">{message}</p>
        
        <div className="flex justify-end gap-3 mt-4">
          <button 
            onClick={onCancel} 
            className="h-10 px-4 py-2 font-medium bg-muted text-foreground hover:bg-accent rounded-md transition-colors"
          >
            {cancelText}
          </button>
          <button 
            onClick={onConfirm} 
            className={`h-10 px-4 py-2 font-medium text-white rounded-md transition-colors shadow-sm
              ${isDestructive ? 'bg-destructive hover:bg-destructive/90' : 'bg-indigo-600 hover:bg-indigo-700'}`}
          >
            {confirmText}
          </button>
        </div>
      </div>
    </div>
  );
};

export default ConfirmModal;
