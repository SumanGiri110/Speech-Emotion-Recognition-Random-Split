import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, buildUrl } from "@shared/routes";
import type { MonitoringSession } from "@shared/schema";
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

const emotionPointSchema = z.object({
  t: z.number().optional(),
  video: z.record(z.string(), z.number()).optional(),
  audio: z.record(z.string(), z.number()).optional(),
  fused: z.record(z.string(), z.number()).optional(),
});

const sessionSchemaWithDates = z.object({
  id: z.string(),
  status: z.string(),
  employeeId: z.string(),
  startTime: z.coerce.date().nullable().optional(),
  endTime: z.coerce.date().nullable().optional(),
  timeline: z.array(emotionPointSchema).optional(),
});

function toNumericRecord(input: unknown): Record<string, number> | undefined {
  if (!input || typeof input !== "object") return undefined;
  const out: Record<string, number> = {};
  for (const [k, v] of Object.entries(input as Record<string, unknown>)) {
    const n = typeof v === "number" ? v : Number(v);
    if (Number.isFinite(n)) out[k] = n;
  }
  return out;
}

function normalizeSession(raw: any): any {
  const timeline = Array.isArray(raw?.timeline)
    ? raw.timeline.map((pt: any) => ({
        t: typeof pt?.t === "number" ? pt.t : undefined,
        video: toNumericRecord(pt?.video),
        audio: toNumericRecord(pt?.audio),
        fused: toNumericRecord(pt?.fused),
      }))
    : undefined;

  return {
    ...raw,
    id: String(raw?.id ?? raw?._id ?? ""),
    status: String(raw?.status ?? "active"),
    employeeId: String(raw?.employeeId ?? raw?.user_id ?? raw?.userId ?? ""),
    startTime: raw?.startTime ?? raw?.start_time ?? null,
    endTime: raw?.endTime ?? raw?.end_time ?? null,
    timeline,
  };
}

function normalizeSessionsPayload(data: unknown): any[] {
  if (Array.isArray(data)) return data.map(normalizeSession);
  if (data && typeof data === "object") {
    const container = data as any;
    if (Array.isArray(container.sessions)) return container.sessions.map(normalizeSession);
    if (Array.isArray(container.data)) return container.data.map(normalizeSession);
  }
  return [];
}

export function useSessions(filters?: { employeeId?: string | number; status?: string }) {
  return useQuery({
    queryKey: [api.sessions.list.path, filters],
    enabled: !!filters?.employeeId,
    refetchOnMount: "always",
    refetchOnWindowFocus: true,
    queryFn: async () => {
      const params = new URLSearchParams();
      if (filters?.employeeId) params.append("employeeId", filters.employeeId.toString());
      if (filters?.status) params.append("status", filters.status);
      
      const url = `${BACKEND_URL}${api.sessions.list.path}?${params.toString()}`;
      const res = await fetch(url, { headers: getAuthHeaders() });
      if (!res.ok) throw new Error("Failed to fetch sessions");
      
      const data = await res.json();
      const normalizedData = normalizeSessionsPayload(data);
      const schemaWithDates = z.array(sessionSchemaWithDates);
      return parseWithLogging(schemaWithDates, normalizedData, "sessions.list") as MonitoringSession[];
    },
  });
}

export function useCreateSession() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (sessionData: { employeeId: string | number, status: string }) => {
      const res = await fetch(`${BACKEND_URL}${api.sessions.create.path}`, {
        method: api.sessions.create.method,
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify(sessionData),
      });
      if (!res.ok) throw new Error("Failed to create session");
      
      const data = await res.json();
      const normalizedCreate = Array.isArray(data)
        ? data.map(normalizeSession)
        : normalizeSession(data);

      // Backend is expected to return a single created session object.
      // If it mistakenly returns a list, normalize it so Zod won't crash and
      // the monitoring bootstrap can continue safely.
      const normalized = parseWithLogging(
        z.union([sessionSchemaWithDates, z.array(sessionSchemaWithDates)]),
        normalizedCreate,
        "sessions.create"
      );

      return Array.isArray(normalized) ? normalized[normalized.length - 1] : normalized;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [api.sessions.list.path] });
    },
  });
}

export function useUpdateSession() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, ...updates }: { id: string } & Partial<MonitoringSession>) => {
      const url = `${BACKEND_URL}${buildUrl(api.sessions.update.path, { id })}`;
      const res = await fetch(url, {
        method: api.sessions.update.method,
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify(updates),
      });
      if (!res.ok) throw new Error("Failed to update session");
      
      const data = await res.json();
      return parseWithLogging(sessionSchemaWithDates, normalizeSession(data), "sessions.update");
    },
    onSuccess: (updated) => {
      // Keep all cached session lists in sync immediately.
      queryClient.setQueriesData(
        { queryKey: [api.sessions.list.path] },
        (oldData: MonitoringSession[] | undefined) => {
          if (!oldData) return oldData;
          return oldData.map((s) => (s.id === updated.id ? ({ ...s, ...updated } as MonitoringSession) : s));
        }
      );
      queryClient.invalidateQueries({ queryKey: [api.sessions.list.path], refetchType: "all" });
    },
  });
}
