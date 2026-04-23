import React, { useEffect, useRef } from "react";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";

const BookingChart = ({ data }) => {
  const scrollRef = useRef(null);

  useEffect(() => {
    // Auto-scroll to the end (most recent data) on load
    if (scrollRef.current) {
      scrollRef.current.scrollLeft = scrollRef.current.scrollWidth;
    }
  }, [data]);

  return (
    <div className="rounded-2xl border bg-card shadow-sm p-6 overflow-hidden">
      <div className="flex flex-col space-y-1.5 pb-4">
        <h3 className="font-semibold leading-none tracking-tight">Booking Trends</h3>
        <p className="text-sm text-muted-foreground">Number of appointments over the last 30 days</p>
      </div>
      <div 
        ref={scrollRef}
        className="h-[300px] w-full overflow-x-auto custom-scrollbar scroll-smooth"
      >
        <div style={{ width: "1200px", height: "100%" }}>
          <LineChart 
            width={1200} 
            height={280} 
            data={data} 
            margin={{ top: 5, right: 30, bottom: 5, left: 0 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
            <XAxis 
              dataKey="name" 
              stroke="hsl(var(--muted-foreground))"
              fontSize={10}
              tickLine={false}
              axisLine={false} 
              interval={0}
              angle={-45}
              textAnchor="end"
              height={60}
            />
            <YAxis 
              stroke="hsl(var(--muted-foreground))"
              fontSize={12}
              tickLine={false}
              axisLine={false}
              tickFormatter={(value) => `${value}`}
            />
            <Tooltip 
              contentStyle={{ backgroundColor: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: "12px", boxShadow: "0 10px 15px -3px rgb(0 0 0 / 0.1)" }}
              itemStyle={{ color: "hsl(var(--foreground))" }}
            />
            <Line 
              type="monotone" 
              dataKey="bookings" 
              stroke="hsl(var(--primary))" 
              strokeWidth={3}
              dot={{ r: 4, fill: "hsl(var(--primary))", strokeWidth: 2, stroke: "hsl(var(--card))" }}
              activeDot={{ r: 6, fill: "hsl(var(--primary))", stroke: "hsl(var(--card))", strokeWidth: 2 }} 
              animationDuration={1500}
            />
          </LineChart>
        </div>
      </div>
    </div>
  );
};

export default BookingChart;
