import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, buildUrl } from "@shared/routes";
import { User } from "../types/auth"; // Import User from local types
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

export function useMyProfile() {
  return useQuery({
    queryKey: [api.profiles.me.path],
    queryFn: async (): Promise<User | null> => {
      const res = await fetch(`${BACKEND_URL}${api.profiles.me.path}`, { headers: getAuthHeaders() });
      if (res.status === 404) return null;
      if (res.status === 401) return null;
      if (!res.ok) throw new Error("Failed to fetch profile");
      const data = await res.json();
      // Assuming the backend /api/user/me endpoint returns a User object directly
      return data as User;
    },
    retry: false,
  });
}

export function useProfiles(filters?: { role?: string; status?: string }) {
  return useQuery({
    queryKey: [api.profiles.list.path, filters],
    queryFn: async (): Promise<User[]> => {
      const params = new URLSearchParams();
      if (filters?.role) params.append("role", filters.role);
      if (filters?.status) params.append("status", filters.status);
      
      const url = `${BACKEND_URL}${api.profiles.list.path}?${params.toString()}`;
      const res = await fetch(url, { headers: getAuthHeaders() });
      if (!res.ok) throw new Error("Failed to fetch profiles");
      
      const data = await res.json();
      // Assuming the backend /api/admin/users (or similar) returns a list of User objects
      return data as User[];
    },
  });
}

// Assumes a POST endpoint exists for creating profiles, falling back to a mock approach if not
export function useCreateProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (profileData: Partial<User>) => { // Use User type here
      const res = await fetch(`${BACKEND_URL}/api/admin/users`, { // Assuming admin endpoint for user creation
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify(profileData),
      });
      if (!res.ok) throw new Error("Failed to create profile");
      return res.json() as unknown as User;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [api.profiles.me.path] });
      queryClient.invalidateQueries({ queryKey: [api.profiles.list.path] });
    },
  });
}

export function useUpdateProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, ...updates }: { id: string } & Partial<User>) => {
      const url = `${BACKEND_URL}/api/profiles/${id}`;  // ← fix this line
      const res = await fetch(url, {
        method: "PUT",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify(updates),
      });
      if (!res.ok) throw new Error("Failed to update profile");
      return res.json() as unknown as User;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [api.profiles.me.path] });
      queryClient.invalidateQueries({ queryKey: [api.profiles.list.path] });
    },
  });
}