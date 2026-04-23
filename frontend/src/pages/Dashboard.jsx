import React, { useMemo, useRef } from "react";
import StatCard from "../components/cards/StatCard";
import BookingChart from "../components/charts/BookingChart";
import { useAnalytics } from "../hooks/useAnalytics";
import { useAppointments } from "../hooks/useAppointments";
import { Link } from "react-router-dom";
import { CalendarCheck, PhoneMissed, PhoneCall, XCircle, ArrowRight, Loader2, Lightbulb } from "lucide-react";
import { getAISummary } from "../services/analyticsService";

const Dashboard = () => {
  const { data: analytics, loading: analyticsLoading, error: analyticsError } = useAnalytics();
  const { data: appointments, loading: apptLoading } = useAppointments();

  const loading = analyticsLoading || apptLoading;

  // Fallback Logic: Transform appointments to chart data if backend trends missing
  const chartData = useMemo(() => {
    if (analytics?.bookingTrends && analytics.bookingTrends.length > 0) {
      return analytics.bookingTrends;
    }
    if (!appointments || appointments.length === 0) return [];

    // Transform logic: tally by date
    const grouped = appointments.reduce((acc, curr) => {
      // Group by date instead of time for "Number of bookings on each day" accuracy
      const dateKey = curr.date || "Unknown";
      acc[dateKey] = (acc[dateKey] || 0) + 1;
      return acc;
    }, {});
    
    // Convert to sorted array with day-of-week labels
    return Object.entries(grouped)
      .map(([date, bookings]) => {
        try {
          const d = new Date(date);
          return {
            name: d.toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short' }),
            bookings,
            rawDate: date
          };
        } catch (e) {
          return { name: date, bookings, rawDate: date };
        }
      })
      .sort((a, b) => new Date(a.rawDate) - new Date(b.rawDate));
  }, [analytics, appointments]);

  const [aiHighlights, setAiHighlights] = React.useState([]);
  const [loadingAI, setLoadingAI] = React.useState(false);
  const hasFetched = useRef(false);

  React.useEffect(() => {
    if (hasFetched.current) return;
    hasFetched.current = true;

    const fetchAI = async () => {
      // 1. Check sessionStorage cache
      const cached = sessionStorage.getItem("ai_insights_short");
      if (cached) {
        try {
          const { data, timestamp } = JSON.parse(cached);
          // 5 minute TTL (300,000ms)
          if (Date.now() - timestamp < 300000) {
            setAiHighlights(data);
            return;
          }
        } catch (e) {
          sessionStorage.removeItem("ai_insights_short");
        }
      }

      // 2. Fetch fresh insights
      setLoadingAI(true);
      try {
        const data = await getAISummary("short");
        const insights = data.insights || [];
        setAiHighlights(insights);
        
        // 3. Store in sessionStorage
        sessionStorage.setItem("ai_insights_short", JSON.stringify({
          data: insights,
          timestamp: Date.now()
        }));
      } catch (err) {
        console.error("Failed to fetch AI highlights", err);
      } finally {
        setLoadingAI(false);
      }
    };
    fetchAI();
  }, []);

  if (loading) return (
    <div className="flex h-[50vh] items-center justify-center">
      <Loader2 className="h-8 w-8 animate-spin text-indigo-600" />
    </div>
  );

  if (analyticsError && !analytics) return (
    <div className="p-8">
      <div className="rounded-md bg-destructive/15 p-4 text-destructive border border-destructive/20 text-sm">
        {analyticsError}
      </div>
    </div>
  );

  return (
    <div className="flex-1 space-y-6 p-8 pt-6">
      <div className="flex items-center justify-between space-y-2">
        <h2 className="text-3xl font-bold tracking-tight">Overview</h2>
        <div className="flex items-center space-x-2">
          <Link to="/appointments" className="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors hover:bg-indigo-700 h-9 px-4 py-2 bg-indigo-600 text-white shadow">
            Manage Appointments
          </Link>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <StatCard title="Total Bookings" value={analytics?.totalBookings || 0} icon={CalendarCheck} />
        <StatCard title="Cancelled" value={analytics?.cancelled || 0} icon={XCircle} />
        <StatCard title="Calls Handled" value={analytics?.callsHandled || 0} icon={PhoneCall} />
        <StatCard title="Missed Calls" value={analytics?.missedCalls || 0} icon={PhoneMissed} />
      </div>

      {/* AI Highlights Section */}
      <div className="grid gap-4 md:grid-cols-1">
        <div className="rounded-2xl border bg-card/50 shadow-sm p-6 overflow-hidden relative group transition-all hover:bg-card">
          <div className="absolute top-0 right-0 p-8 opacity-5 group-hover:opacity-10 transition-opacity">
            <Lightbulb className="h-24 w-24 text-indigo-500" />
          </div>
          
          <div className="flex items-center gap-2 mb-4">
            <div className="p-2 bg-indigo-500/10 rounded-lg">
              <Lightbulb className="h-5 w-5 text-indigo-500" />
            </div>
            <h3 className="font-semibold text-lg">AI Business Highlights</h3>
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            {loadingAI ? (
              [1, 2].map((i) => (
                <div key={i} className="h-16 bg-muted/50 animate-pulse rounded-xl border border-border/50"></div>
              ))
            ) : aiHighlights.length > 0 ? (
              aiHighlights.map((insight, idx) => (
                <div key={idx} className="flex items-start gap-3 p-3 rounded-xl bg-muted/30 border border-border/50 hover:border-indigo-500/30 transition-colors">
                  <div className="h-2 w-2 rounded-full bg-indigo-500 mt-2 shrink-0"></div>
                  <p className="text-sm leading-relaxed text-foreground/90">{insight}</p>
                </div>
              ))
            ) : (
              <div className="col-span-2 text-sm text-muted-foreground italic py-2">
                No insights available at the moment.
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-7 border-t border-border pt-6 mt-6">
        <div className="col-span-4">
          <BookingChart data={chartData} />
        </div>
        
        <div className="col-span-3 rounded-2xl border bg-card shadow-sm p-6 flex flex-col">
          <h3 className="font-semibold leading-none tracking-tight mb-4">AI Performance</h3>
          <div className="flex-1 flex flex-col justify-center space-y-8">
            <div>
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-medium">Success Rate</span>
                <span className="text-sm text-gray-300">{analytics?.successRate || 0}%</span>
              </div>
              <div className="h-2 w-full bg-secondary rounded-full overflow-hidden">
                <div className="h-full bg-green-500 rounded-full" style={{ width: `${analytics?.successRate || 0}%` }}></div>
              </div>
            </div>
            
            <div>
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-medium">Failed Calls</span>
                <span className="text-sm text-gray-300">{analytics?.failedCalls || 0}</span>
              </div>
              <div className="h-2 w-full bg-secondary rounded-full overflow-hidden">
                <div className="h-full bg-destructive rounded-full" style={{ width: `${((analytics?.failedCalls || 0) / (analytics?.callsHandled || 1)) * 100}%` }}></div>
              </div>
            </div>
          </div>
          
          <div className="mt-6 pt-6 border-t flex justify-between">
            <span className="text-sm text-gray-300">Monitor intent resolution mapping</span>
            <Link to="/calls" className="text-sm text-indigo-500 flex items-center hover:underline">
              View Call Logs <ArrowRight className="ml-1 h-3 w-3" />
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Dashboard;
