import React, { useState, useMemo } from "react";
import CallLogsTable from "../components/tables/CallLogsTable";
import { useCallLogs } from "../hooks/useCallLogs";
import { Loader2 } from "lucide-react";

const ITEMS_PER_PAGE = 8;

const Calls = () => {
  const { data, loading, error } = useCallLogs();
  const [page, setPage] = useState(1);

  // ✅ Pagination Logic
  const totalPages = Math.ceil((data?.length || 0) / ITEMS_PER_PAGE);

  const paginatedData = useMemo(() => {
    if (!Array.isArray(data)) return [];
    const start = (page - 1) * ITEMS_PER_PAGE;
    return data.slice(start, start + ITEMS_PER_PAGE);
  }, [data, page]);

  if (loading) return (
    <div className="flex h-[50vh] items-center justify-center">
      <Loader2 className="h-8 w-8 animate-spin text-indigo-600" />
    </div>
  );

  if (error) return (
    <div className="p-8">
      <div className="rounded-md bg-destructive/15 p-4 text-destructive border border-destructive/20 text-sm">
        {error}
      </div>
    </div>
  );

  return (
    <div className="flex-1 p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold">Call Logs</h2>
      </div>

      <div className="text-muted-foreground text-xs">
        Review conversational transcripts and intent mapping managed by your AI Voice Agent.
      </div>

      <CallLogsTable logs={paginatedData} />

      {/* 🔥 Pagination */}
      {totalPages > 1 && (
        <div className="flex justify-between items-center text-sm pt-4">
          <button
            onClick={() => setPage((p) => Math.max(p - 1, 1))}
            className="px-3 py-1 bg-gray-800 rounded hover:bg-gray-700 disabled:opacity-50"
            disabled={page === 1}
          >
            Prev
          </button>

          <span>
            Page {page} / {totalPages}
          </span>

          <button
            onClick={() => setPage((p) => Math.min(p + 1, totalPages))}
            className="px-3 py-1 bg-gray-800 rounded hover:bg-gray-700 disabled:opacity-50"
            disabled={page === totalPages}
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
};

export default Calls;
