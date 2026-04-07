import React, { useState } from "react";
import { cn } from "../../lib/utils";
import { ChevronDown, ChevronUp } from "lucide-react";

const CallLogsTable = ({ logs = [] }) => {
  const [expandedRow, setExpandedRow] = useState(null);

  const toggleRow = (id) => {
    setExpandedRow(expandedRow === id ? null : id);
  };

  return (
    <div className="rounded-xl border bg-card shadow-sm overflow-hidden flex flex-col h-[65vh]">

      {/* 🔥 Scroll only inside table */}
      <div className="overflow-y-auto flex-1">

        <table className="w-full text-xs text-left">

          {/* Header */}
          <thead className="text-[11px] text-muted-foreground uppercase bg-muted/50 border-b sticky top-0 z-10">
            <tr>
              <th className="px-4 py-3 font-medium">Caller</th>
              <th className="px-4 py-3 font-medium">Time</th>
              <th className="px-4 py-3 font-medium">Duration</th>
              <th className="px-4 py-3 font-medium">Intent</th>
              <th className="px-4 py-3 font-medium">Outcome</th>
              <th className="px-4 py-3 font-medium text-center">Details</th>
            </tr>
          </thead>

          {/* Body */}
          <tbody className="divide-y divide-border">

            {logs.map((log) => {
              const rowId = log.id || log.phone + log.time;

              return (
                <React.Fragment key={rowId}>

                  {/* Main Row */}
                  <tr className="hover:bg-muted/40 transition-colors">
                    <td className="px-4 py-2 font-medium">{log.phone}</td>
                    <td className="px-4 py-2 text-muted-foreground">{log.time}</td>
                    <td className="px-4 py-2 text-muted-foreground">{log.duration}</td>
                    <td className="px-4 py-2">{log.intent}</td>

                    {/* Status */}
                    <td className="px-4 py-2">
                      <span
                        className={cn(
                          "px-2 py-[2px] rounded-full text-[10px] font-medium",
                          log.status?.toLowerCase() === "success"
                            ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                            : "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400"
                        )}
                      >
                        {log.status}
                      </span>
                    </td>

                    {/* Expand Button */}
                    <td className="px-4 py-2 text-center">
                      <button
                        onClick={() => toggleRow(rowId)}
                        className="p-1.5 rounded hover:bg-accent text-muted-foreground"
                      >
                        {expandedRow === rowId ? (
                          <ChevronUp className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </td>
                  </tr>

                  {/* Expanded Row */}
                  {expandedRow === rowId && (
                    <tr className="bg-muted/20">
                      <td colSpan="6" className="px-4 py-4">

                          {/* Transcript */}
                          <div className="w-full">
                            <h4 className="font-medium mb-1 text-muted-foreground uppercase text-[10px]">Transcript</h4>
                            <div className="p-3 rounded-lg bg-muted/30 border border-border/50 font-mono whitespace-pre-wrap max-h-[300px] overflow-auto text-[11px] leading-relaxed">
                              {log.transcript || "No transcript available"}
                            </div>
                          </div>

                      </td>
                    </tr>
                  )}

                </React.Fragment>
              );
            })}

            {/* Empty State */}
            {logs.length === 0 && (
              <tr>
                <td colSpan="6" className="py-10 text-center text-muted-foreground text-sm">
                  No call logs yet
                </td>
              </tr>
            )}

          </tbody>
        </table>
      </div>
    </div>
  );
};

export default CallLogsTable;