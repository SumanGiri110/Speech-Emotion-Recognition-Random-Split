import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, buildUrl } from "@shared/routes";
import type { Alert } from "@shared/schema";
import { z } from "zod";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;

function getAuthHeaders(): Record<string, string> {
  const token = localStorage.getItem("jwt_token");
  return token ? { "Authorization": `Bearer ${token}` } : {};
}

function parseWithLogging<T>(schema: z.ZodSchema<T>, data: unknown, label: string): T {
  const result = schema.safeParse(data);
  if (!result.success) {
    console.error(`[Zod] ${label} validation failed:`, result.error.format());
    throw result.error;
  }
  return result.data;
}

export type AlertItem = Alert & {
  employee_name?: string;
  employee_email?: string;
  userId?: string;
  level?: string;
  emotion?: string;
  score?: number;
};

export function useAlerts(
  filters?: { employeeId?: string; resolved?: boolean; level?: string },
  pollMs?: number
) {
  return useQuery({
    queryKey: [api.alerts.list.path, filters],
    queryFn: async () => {
      const params = new URLSearchParams();
      if (filters?.employeeId) params.append("employeeId", filters.employeeId.toString());
      if (filters?.resolved !== undefined) params.append("resolved", filters.resolved.toString());
      if (filters?.level) params.append("level", filters.level);
      
      const url = `${BACKEND_URL}${api.alerts.list.path}?${params.toString()}`;
      const res = await fetch(url, { headers: getAuthHeaders() });
      if (!res.ok) throw new Error("Failed to fetch alerts");
      
      const data = await res.json();
      const schemaWithDates = z.array(z.object({
        id: z.string(),
        user_id: z.string().optional(),
        type: z.string().optional(),
        message: z.string().optional(),
        timestamp: z.coerce.date().nullable().optional(),
        resolved: z.boolean().optional(),
        employee_name: z.string().optional(),
        employee_email: z.string().optional()
      }));
      const parsed = parseWithLogging(schemaWithDates, data, "alerts.list");
      return parsed.map((a) => ({
        ...a,
        userId: a.user_id,
        level: a.type,
      })) as AlertItem[];
    },
    refetchInterval: pollMs ?? false,
  });
}

export function useResolveAlert() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const url = `${BACKEND_URL}${buildUrl(api.alerts.resolve.path, { id })}`;
      const res = await fetch(url, {
        method: "PUT",
        headers: getAuthHeaders(),
      });
      if (!res.ok) throw new Error("Failed to resolve alert");
      
      const data = await res.json();
      const schemaWithDates = z.object({
        id: z.string(),
        message: z.string().optional(),
        type: z.string().optional(),
        user_id: z.string().optional(),
        resolved: z.boolean().nullable(),
        timestamp: z.coerce.date().nullable().optional()
      });
      return parseWithLogging(schemaWithDates, data, "alerts.resolve");
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [api.alerts.list.path] });
    },
  });
}
