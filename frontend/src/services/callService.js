import api from "./api";

export const getCallLogs = async () => {
  const response = await api.get("/calls");
  console.log("Call Logs:", response.data);
  return response.data;
};
