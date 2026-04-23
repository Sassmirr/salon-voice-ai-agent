import React, { useRef, useState, useEffect, useCallback } from "react";
import StatCard from "../components/cards/StatCard";
import { useAnalytics } from "../hooks/useAnalytics";
import { Clock, Star, TrendingDown, Lightbulb, Loader2, RefreshCw, BarChart3 } from "lucide-react";
import { getAISummary, getBookingTrends } from "../services/analyticsService";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip, ResponsiveContainer, Cell } from "recharts";

const Insights = () => {
  const { data: analytics, loading, error, refetch } = useAnalytics();
  const [aiInsights, setAiInsights] = useState([]);
  const [loadingAI, setLoadingAI] = useState(false);
  const [errorAI, setErrorAI] = useState(null);
  const [historicalTrends, setHistoricalTrends] = useState([]);
  const [loadingTrends, setLoadingTrends] = useState(false);
  const historicalScrollRef = useRef(null);
  const hasFetched = useRef(false);

  const fetchAIInsights = useCallback(async (force = false) => {
    // 1. Check Cache if not forcing
    if (!force) {
      const cached = sessionStorage.getItem("ai_insights_full");
      if (cached) {
        try {
          const { data, timestamp } = JSON.parse(cached);
          // 5 minute TTL
          if (Date.now() - timestamp < 300000) {
            setAiInsights(data);
            return;
          }
        } catch (e) {
          sessionStorage.removeItem("ai_insights_full");
        }
      }
    }

    setLoadingAI(true);
    setErrorAI(null);
    try {
      const data = await getAISummary("full", force);
      const insights = data.insights || [];
      setAiInsights(insights);
      sessionStorage.setItem("ai_insights_full", JSON.stringify({ data: insights, timestamp: Date.now() }));
    } catch (err) {
      console.error("Error fetching AI insights:", err);
      setErrorAI("Failed to load AI insights.");
    } finally {
      setLoadingAI(false);
    }
  }, []);

  const fetchHistoricalTrends = useCallback(async () => {
    setLoadingTrends(true);
    try {
      const data = await getBookingTrends(60); 
      // Robust mapping to handle potential field name discrepancies
      const mapped = data.map(d => ({
        name: d.name || d.day || "Unknown",
        bookings: d.bookings !== undefined ? d.bookings : (d.count !== undefined ? d.count : 0)
      }));
      setHistoricalTrends(mapped);
    } catch (err) {
      console.error("Error fetching historical trends:", err);
    } finally {
      setLoadingTrends(false);
    }
  }, []);

  useEffect(() => {
    // Auto-scroll Insights chart to front (recent data)
    // Delayed to ensure Recharts has finished rendering and updated scrollWidth
    const timer = setTimeout(() => {
      if (historicalScrollRef.current && historicalTrends.length > 0) {
        historicalScrollRef.current.scrollLeft = historicalScrollRef.current.scrollWidth;
      }
    }, 800);
    return () => clearTimeout(timer);
  }, [historicalTrends]);

  useEffect(() => {
    if (hasFetched.current) return;
    hasFetched.current = true;
    fetchAIInsights();
    fetchHistoricalTrends();
  }, [fetchAIInsights, fetchHistoricalTrends]);

  const handleRefresh = async () => {
    sessionStorage.removeItem("ai_insights_full");
    refetch(); 
    await Promise.all([
      fetchAIInsights(true),
      fetchHistoricalTrends()
    ]);
  };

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

  if (!analytics) return null;
  const { servicePopularity, totalBookings, cancelled } = analytics;
  const colors = ["hsl(var(--primary))", "hsl(var(--secondary))", "hsl(var(--accent))", "hsl(var(--muted-foreground))"];

  return (
    <div className="flex-1 space-y-6 p-8 pt-6">
      <div className="flex items-center justify-between space-y-2">
        <h2 className="text-3xl font-bold tracking-tight">Business Insights</h2>
        <button
          onClick={handleRefresh}
          className="flex items-center gap-2 rounded-lg transition-colors hover:bg-indigo-700 h-9 px-4 py-2 bg-indigo-600 text-white shadow text-sm"
        >
          <RefreshCw className={`h-4 w-4 ${(loading || loadingAI || loadingTrends) ? "animate-spin" : ""}`} />
          Refresh Data
        </button>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <StatCard title="Total Bookings" value={totalBookings || 0} icon={Clock} description="Appointments across system" />
        <StatCard title="Top Service" value={servicePopularity?.[0]?.name || "N/A"} icon={Star} description={`${servicePopularity?.[0]?.value || 0} bookings tracked`} />
        <StatCard title="Cancellation Rate" value={`${totalBookings ? Math.round((cancelled / totalBookings) * 100) : 0}%`} icon={TrendingDown} description="Total cancellations vs bookings" />
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-7 pt-2">
        <div className="col-span-4 rounded-2xl border bg-card shadow-sm p-6">
          <div className="flex flex-col space-y-1.5 pb-4">
            <h3 className="font-semibold leading-none tracking-tight">Service Popularity</h3>
            <p className="text-sm text-muted-foreground">Distribution of booked services</p>
          </div>
          <div className="h-[300px] w-full mt-4">
            {servicePopularity && servicePopularity.length > 0 ? (
                <BarChart width={500} height={280} data={servicePopularity} margin={{ top: 0, right: 0, bottom: 0, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="hsl(var(--border))" />
                  <XAxis dataKey="name" stroke="hsl(var(--muted-foreground))" fontSize={12} tickLine={false} axisLine={false} />
                  <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} tickLine={false} axisLine={false} />
                  <RechartsTooltip cursor={{ fill: "hsl(var(--muted))", opacity: 0.2 }} contentStyle={{ backgroundColor: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: "8px" }} itemStyle={{ color: "hsl(var(--foreground))" }} />
                  <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                    {servicePopularity.map((entry, index) => <Cell key={`cell-${index}`} fill={colors[index % colors.length]} />)}
                  </Bar>
                </BarChart>
            ) : (
              <div className="flex h-full items-center justify-center text-muted-foreground text-sm">No service data available.</div>
            )}
          </div>
        </div>

        <div className="col-span-3 rounded-2xl border bg-card shadow-sm p-6">
          <div className="flex flex-col space-y-1.5 pb-4 border-b">
            <h3 className="font-semibold leading-none tracking-tight flex items-center">
              <Lightbulb className="mr-2 h-5 w-5 text-yellow-500" /> AI Generated Insights
            </h3>
          </div>
          <div className="pt-6 space-y-6">
            {loadingAI ? (
              <div className="flex flex-col items-center justify-center py-10 space-y-3">
                <Loader2 className="h-8 w-8 animate-spin text-primary" />
                <p className="text-sm text-muted-foreground animate-pulse">Generating AI business insights...</p>
              </div>
            ) : errorAI ? (
              <div className="text-destructive text-sm p-4 bg-destructive/10 rounded-lg border border-destructive/20">{errorAI}</div>
            ) : aiInsights && aiInsights.length > 0 ? (
              aiInsights.map((insight, idx) => (
                <div key={idx} className="flex gap-4 group transition-all">
                  <div className="flex bg-primary/10 h-8 w-8 items-center justify-center rounded-full shrink-0 group-hover:bg-primary/20 transition-colors">
                    <span className="text-sm font-semibold text-primary">{idx + 1}</span>
                  </div>
                  <p className="text-sm leading-relaxed text-foreground/90">{insight}</p>
                </div>
              ))
            ) : (
              <div className="text-muted-foreground text-sm flex items-center justify-center py-10 italic">No insights generated yet. Try refreshing.</div>
            )}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border bg-card shadow-sm p-6">
        <div className="flex flex-col space-y-1.5 pb-6">
          <div className="flex items-center gap-2">
            <div className="p-2 bg-indigo-500/10 rounded-lg">
              <BarChart3 className="h-5 w-5 text-indigo-500" />
            </div>
            <h3 className="font-semibold leading-none tracking-tight">Last 60 Days Booking Context</h3>
          </div>
          <p className="text-sm text-muted-foreground">Historical volume across the last 2 months</p>
        </div>
        
        <div 
          ref={historicalScrollRef}
          className="h-[350px] w-full overflow-x-auto custom-scrollbar scroll-smooth"
        >
          <div style={{ width: "1800px", height: "100%" }}>
            {loadingTrends ? (
              <div className="flex h-full items-center justify-center">
                <Loader2 className="h-8 w-8 animate-spin text-indigo-500" />
              </div>
            ) : historicalTrends.length > 0 ? (
              <BarChart 
                width={1800} 
                height={320} 
                data={historicalTrends} 
                margin={{ top: 10, right: 30, left: 0, bottom: 20 }}
              >
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="hsl(var(--border))" />
                <XAxis 
                  dataKey="name" 
                  stroke="hsl(var(--muted-foreground))" 
                  fontSize={10} 
                  tickLine={false} 
                  axisLine={false}
                  interval={0}
                  angle={-45}
                  textAnchor="end"
                  height={70}
                />
                <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} tickLine={false} axisLine={false} />
                <RechartsTooltip 
                  cursor={{ fill: "hsl(var(--muted))", opacity: 0.1 }}
                  contentStyle={{ backgroundColor: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: "12px" }}
                />
                <Bar 
                  dataKey="bookings" 
                  fill="hsl(var(--primary))" 
                  radius={[4, 4, 0, 0]} 
                  animationDuration={2000}
                />
              </BarChart>
            ) : (
              <div className="flex h-full items-center justify-center text-muted-foreground text-sm italic">No historical data available.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default Insights;
