import api from "./api";

export const getAnalytics = async () => {
  const response = await api.get("/analytics");
  return response.data;
};

export const getAISummary = async (mode = "full", force = false) => {
  const response = await api.get(`/api/insights/ai-summary?mode=${mode}&force=${force}`);
  return response.data;
};

export const getBookingTrends = async (days = 30) => {
  const response = await api.get(`/analytics/booking-trends?days=${days}`);
  return response.data;
};
