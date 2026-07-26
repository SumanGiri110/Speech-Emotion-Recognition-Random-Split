import { useQuery, useQueryClient } from "@tanstack/react-query";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;

function getAuthHeaders(): Record<string, string> {
  const token = localStorage.getItem("jwt_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export interface MonitoringEmployee {
  id: string;
  email: string;
  name?: string;
  isOnline?: boolean;
  highRisk: boolean;
  highPositive: boolean;
  isCustomerAngry: boolean;
  riskLevel: "high" | "low";
  latestEmotion: string;
  latestConfidence: number;
  averageNegativeScore?: number;
  averagePositiveScore?: number;
  sessionHistory: Array<{
    id: string;
    status: string;
    startTime?: string | Date | null;
    endTime?: string | Date | null;
  }>;
}

export interface MonitoringOverview {
  summary: {
    monitoredCount: number;
    highRiskCount: number;
    highPositiveCount: number;
    angryCustomerCount: number;
    points: number;
  };
  employees: MonitoringEmployee[];
}

export function useSupervisorMonitoringOverview(points: number = 5, historyLimit: number = 5) {
  return useQuery<MonitoringOverview>({
    queryKey: ["supervisor.monitoring.overview", points, historyLimit],
    staleTime: 10_000,
    retry: false,
    queryFn: async () => {
      const url = `${BACKEND_URL}/api/supervisor/monitoring/overview?points=${encodeURIComponent(
        String(points)
      )}&history_limit=${encodeURIComponent(String(historyLimit))}`;
      const res = await fetch(url, { headers: getAuthHeaders() });
      if (!res.ok) throw new Error("Failed to fetch monitoring overview");
      return (await res.json()) as MonitoringOverview;
    },
  });
}

export function useSupervisorSearchEmployees() {
  const queryClient = useQueryClient();
  const search = async (q: string) => {
    const url = `${BACKEND_URL}/api/supervisor/search-employees?q=${encodeURIComponent(q)}`;
    const res = await fetch(url, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error("Failed to search employees");
    return (await res.json()) as Array<any>;
  };
  return { search, invalidate: () => queryClient.invalidateQueries({ queryKey: ["supervisor.monitoring.overview"] }) };
}

