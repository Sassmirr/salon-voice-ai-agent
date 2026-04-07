import React from "react";
import CallLogsTable from "../components/tables/CallLogsTable";
import { useCallLogs } from "../hooks/useCallLogs";
import { Loader2 } from "lucide-react";

const Calls = () => {
  const { data, loading, error } = useCallLogs();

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
      <div className="flex items-center justify-between space-y-2">
        <h2 className="text-xl font-semibold">Call Logs</h2>
      </div>

      <div className="text-muted-foreground text-xs">
        Review conversational transcripts and intent mapping managed by your AI Voice Agent.
      </div>

      <CallLogsTable logs={data} />
    </div>
  );
};

export default Calls;
