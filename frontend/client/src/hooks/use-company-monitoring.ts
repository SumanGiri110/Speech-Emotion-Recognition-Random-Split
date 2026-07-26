import { useQuery } from "@tanstack/react-query";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;

function getAuthHeaders(): Record<string, string> {
  const token = localStorage.getItem("jwt_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export interface CompanySupervisorMonitoring {
  id: string;
  email: string;
  name?: string;
  employeeCount: number;
  highRiskCount: number;
  highPositiveCount: number;
  employees: Array<any>;
}

export interface CompanyMonitoringOverview {
  summary: {
    monitoredCount: number;
    highRiskCount: number;
    highPositiveCount: number;
    points: number;
  };
  supervisors: CompanySupervisorMonitoring[];
}

export function useCompanyMonitoringOverview(
  points: number = 5,
  historyLimit: number = 5,
  enabled: boolean = true
) {
  return useQuery<CompanyMonitoringOverview>({
    queryKey: ["company.monitoring.overview", points, historyLimit],
    enabled,
    staleTime: 10_000,
    retry: false,
    queryFn: async () => {
      const url = `${BACKEND_URL}/api/companies/monitoring/overview?points=${encodeURIComponent(
        String(points)
      )}&history_limit=${encodeURIComponent(String(historyLimit))}`;
      const res = await fetch(url, { headers: getAuthHeaders() });
      if (!res.ok) throw new Error("Failed to fetch company monitoring overview");
      return (await res.json()) as CompanyMonitoringOverview;
    },
  });
}

