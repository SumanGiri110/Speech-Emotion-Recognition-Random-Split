import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;

export interface Company {
  id: string;
  name: string;
  status: "pending" | "approved";
  admin_email?: string;
}

export function useApprovedCompanies() {
  return useQuery<Company[]>({
    queryKey: ["companies.approved"],
    staleTime: 30_000,
    refetchOnWindowFocus: true,
    refetchOnMount: true,
    queryFn: async () => {
      const res = await fetch(`${BACKEND_URL}/api/companies/approved`);
      if (!res.ok) throw new Error("Failed to fetch approved companies");
      const data = await res.json();
      return (data as any[])
        .map((c) => ({
        id: c.id || c._id,
        name: c.name,
        status: c.status,
        admin_email: c.admin_email,
        }))
        .filter((c) => c.name !== "DefaultCompany");
    },
    retry: false,
  });
}

export function useRegisterCompany() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { companyName: string; adminEmail: string; adminName?: string }) => {
      const res = await fetch(`${BACKEND_URL}/api/companies/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error("Failed to register company");
      return res.json();
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["companies.approved"] });
    },
  });
}

