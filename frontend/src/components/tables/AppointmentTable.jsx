import { cn } from "../../lib/utils";
import { Edit2, XCircle, Trash2 } from "lucide-react";

const AppointmentTable = ({ appointments, onCancel, onEdit, onDelete }) => {
  return (
    <div className="rounded-xl border bg-card shadow-sm overflow-hidden flex flex-col h-[65vh]">

      {/* 🔥 Table Container (scroll only here) */}
      <div className="overflow-y-auto flex-1">

        <table className="w-full text-xs text-left">

          {/* Header */}
          <thead className="text-[11px] text-muted-foreground uppercase bg-muted/50 border-b sticky top-0 z-10">
            <tr>
              <th className="px-4 py-3 font-medium">Customer</th>
              <th className="px-4 py-3 font-medium">Phone</th>
              <th className="px-4 py-3 font-medium">Service</th>
              <th className="px-4 py-3 font-medium">Date & Time</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium text-right">Actions</th>
            </tr>
          </thead>

          {/* Body */}
          <tbody className="divide-y divide-border">

            {appointments?.map((app) => (
              <tr
                key={app.id || app.time}
                className="hover:bg-muted/40 transition-colors"
              >
                <td className="px-4 py-2 font-medium">{app.name}</td>
                <td className="px-4 py-2 text-muted-foreground">{app.phone}</td>
                <td className="px-4 py-2">{app.service}</td>
                <td className="px-4 py-2">
                  {app.date} {app.time}
                </td>

                <td className="px-4 py-2">
                  <span
                    className={cn(
                      "px-2 py-[2px] rounded-full text-[10px] font-medium capitalize",
                      app.status === "confirmed" &&
                      "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                      app.status === "booked" &&
                      "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
                      app.status === "cancelled" &&
                      "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400"
                    )}
                  >
                    {app.status}
                  </span>
                </td>

                {/* Actions */}
                <td className="px-4 py-2 text-right">
                  <div className="flex justify-end gap-1">

                    <button
                      onClick={() => onEdit(app)}
                      className="p-1.5 hover:text-primary hover:bg-accent rounded"
                    >
                      <Edit2 className="h-3.5 w-3.5" />
                    </button>

                    <button
                      onClick={() => onCancel(app.id)}
                      className="p-1.5 hover:text-orange-500 hover:bg-orange-500/10 rounded"
                      title="Cancel"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                    </button>

                    <button
                      onClick={() => onDelete(app.id)}
                      className="p-1.5 hover:text-destructive hover:bg-destructive/10 rounded"
                      title="Delete"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>

                  </div>
                </td>
              </tr>
            ))}

            {/* Empty state */}
            {appointments.length === 0 && (
              <tr>
                <td colSpan="6" className="py-10 text-center text-muted-foreground text-sm">
                  No appointments found
                </td>
              </tr>
            )}

          </tbody>
        </table>
      </div>
    </div>
  );
};

export default AppointmentTable;