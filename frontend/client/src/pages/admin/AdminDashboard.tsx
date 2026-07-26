import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { useMyProfile } from "@/hooks/use-profiles";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Check, X, ShieldAlert, Users, Database } from "lucide-react";
import { useCompanyMonitoringOverview } from "@/hooks/use-company-monitoring";

export function AdminDashboard() {
  const queryClient = useQueryClient();
  const { data: profile } = useMyProfile();

  const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;
  const isSystemAdmin = !!profile?.is_system_admin;

  const fetchJson = async (url: string, opts?: RequestInit) => {
    const res = await fetch(url, opts);
    if (!res.ok) throw new Error("Request failed");
    return res.json();
  };

  const getAuthHeaders = (): Record<string, string> => {
    const token = localStorage.getItem("jwt_token");
    return token ? { Authorization: `Bearer ${token}` } : {};
  };

  const pendingCompaniesQuery = useQuery({
    queryKey: ["companies.pending"],
    enabled: !!profile && isSystemAdmin,
    staleTime: Infinity,
    retry: false,
    queryFn: async () =>
      fetchJson(`${BACKEND_URL}/api/companies/pending`, { headers: getAuthHeaders() }),
  });

  const pendingEmployeesQuery = useQuery({
    queryKey: ["tenants.pending", "employee"],
    enabled: !!profile && !isSystemAdmin,
    staleTime: Infinity,
    retry: false,
    queryFn: async () =>
      fetchJson(`${BACKEND_URL}/api/tenants/me/pending?role=employee`, { headers: getAuthHeaders() }),
  });

  const pendingSupervisorsQuery = useQuery({
    queryKey: ["tenants.pending", "supervisor"],
    enabled: !!profile && !isSystemAdmin,
    staleTime: Infinity,
    retry: false,
    queryFn: async () =>
      fetchJson(`${BACKEND_URL}/api/tenants/me/pending?role=supervisor`, { headers: getAuthHeaders() }),
  });

  const pendingCompanies = pendingCompaniesQuery.data || [];
  const pendingEmployees = pendingEmployeesQuery.data || [];
  const pendingSupervisors = pendingSupervisorsQuery.data || [];

  const { data: companyMonitoring, isLoading: companyMonitoringLoading } = useCompanyMonitoringOverview(
    5,
    5,
    !!profile && !isSystemAdmin
  );

  const [selectedCompanyIds, setSelectedCompanyIds] = useState<string[]>([]);
  const [activeTab, setActiveTab] = useState<"employee" | "supervisor">("employee");
  const [selectedEmails, setSelectedEmails] = useState<string[]>([]);

  const toggle = (value: string, current: string[], setCurrent: (next: string[]) => void) => {
    if (current.includes(value)) setCurrent(current.filter((v) => v !== value));
    else setCurrent([...current, value]);
  };

  const [expandedSupervisorEmail, setExpandedSupervisorEmail] = useState<string | null>(null);

  const bulkApproveCompanies = useMutation({
    mutationFn: async (companyIds: string[]) =>
      fetchJson(`${BACKEND_URL}/api/companies/bulk-approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify({ companyIds }),
      }),
    onSuccess: async () => {
      setSelectedCompanyIds([]);
      await queryClient.invalidateQueries({ queryKey: ["companies.pending"] });
    },
  });

  const bulkRejectCompanies = useMutation({
    mutationFn: async (companyIds: string[]) =>
      fetchJson(`${BACKEND_URL}/api/companies/bulk-reject`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify({ companyIds }),
      }),
    onSuccess: async () => {
      setSelectedCompanyIds([]);
      await queryClient.invalidateQueries({ queryKey: ["companies.pending"] });
    },
  });

  const bulkApproveTenants = useMutation({
    mutationFn: async ({ role, emails }: { role: "employee" | "supervisor"; emails: string[] }) =>
      fetchJson(`${BACKEND_URL}/api/tenants/me/pending/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify({ role, emails }),
      }),
    onSuccess: async () => {
      setSelectedEmails([]);
      await queryClient.invalidateQueries({ queryKey: ["tenants.pending"] });
    },
  });

  const bulkRejectTenants = useMutation({
    mutationFn: async ({ role, emails }: { role: "employee" | "supervisor"; emails: string[] }) =>
      fetchJson(`${BACKEND_URL}/api/tenants/me/pending/reject`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify({ role, emails }),
      }),
    onSuccess: async () => {
      setSelectedEmails([]);
      await queryClient.invalidateQueries({ queryKey: ["tenants.pending"] });
    },
  });

  return (
    <DashboardLayout>
      <div className="mb-8">
        <h1 className="text-3xl font-display font-bold text-foreground">
          {isSystemAdmin ? "System Administration" : "Company Administration"}
        </h1>
        <p className="text-muted-foreground mt-1">
          {isSystemAdmin ? "Approve company registrations." : "Approve employee and supervisor access requests."}
        </p>
      </div>

      {isSystemAdmin ? (
        <Card className="glass-panel border-0">
          <CardContent className="p-4 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-display font-bold">Pending Companies</h2>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  disabled={selectedCompanyIds.length === 0}
                  onClick={() => bulkApproveCompanies.mutateAsync(selectedCompanyIds)}
                >
                  <Check className="w-4 h-4 mr-2" /> Approve Selected
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={selectedCompanyIds.length === 0}
                  onClick={() => bulkRejectCompanies.mutateAsync(selectedCompanyIds)}
                >
                  <X className="w-4 h-4 mr-2" /> Reject Selected
                </Button>
              </div>
            </div>

            {pendingCompanies.length === 0 ? (
              <div className="p-6 text-muted-foreground flex items-center gap-3">
                <ShieldAlert className="w-5 h-5 opacity-50" />
                No pending company registrations.
              </div>
            ) : (
              <div className="divide-y border-border/50">
                {pendingCompanies.map((c: any) => (
                  <div key={c.id} className="p-3 flex items-center justify-between">
                    <div>
                      <p className="font-semibold">{c.name}</p>
                      <p className="text-xs text-muted-foreground">{c.admin_email}</p>
                    </div>
                    <input
                      type="checkbox"
                      checked={selectedCompanyIds.includes(c.id)}
                      onChange={() =>
                        toggle(c.id, selectedCompanyIds, (next) => setSelectedCompanyIds(next))
                      }
                    />
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      ) : (
        <>
          <Card className="glass-panel border-0">
            <CardContent className="p-4 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-display font-bold">Pending Access Requests</h2>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant={activeTab === "employee" ? "default" : "outline"}
                  onClick={() => {
                    setActiveTab("employee");
                    setSelectedEmails([]);
                  }}
                >
                  Employees
                </Button>
                <Button
                  size="sm"
                  variant={activeTab === "supervisor" ? "default" : "outline"}
                  onClick={() => {
                    setActiveTab("supervisor");
                    setSelectedEmails([]);
                  }}
                >
                  Supervisors
                </Button>
              </div>
            </div>

            <div className="flex items-center justify-between">
              <div className="text-sm text-muted-foreground">
                Select multiple and approve/reject in bulk.
              </div>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  disabled={selectedEmails.length === 0}
                  onClick={() =>
                    bulkApproveTenants.mutateAsync({ role: activeTab, emails: selectedEmails })
                  }
                >
                  <Check className="w-4 h-4 mr-2" /> Approve Selected
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={selectedEmails.length === 0}
                  onClick={() =>
                    bulkRejectTenants.mutateAsync({ role: activeTab, emails: selectedEmails })
                  }
                >
                  <X className="w-4 h-4 mr-2" /> Reject Selected
                </Button>
              </div>
            </div>

            {(activeTab === "employee" ? pendingEmployees : pendingSupervisors).length === 0 ? (
              <div className="p-6 text-muted-foreground flex items-center gap-3">
                <ShieldAlert className="w-5 h-5 opacity-50" />
                No pending {activeTab} requests.
              </div>
            ) : (
              <div className="divide-y border-border/50">
                {(activeTab === "employee" ? pendingEmployees : pendingSupervisors).map((u: any) => (
                  <div key={u.id || u.email} className="p-3 flex items-center justify-between">
                    <div>
                      <p className="font-semibold">{u.firstName || u.name || u.email}</p>
                      <p className="text-xs text-muted-foreground">{u.email}</p>
                    </div>
                    <input
                      type="checkbox"
                      checked={selectedEmails.includes(u.email)}
                      onChange={() =>
                        toggle(u.email, selectedEmails, (next) => setSelectedEmails(next))
                      }
                    />
                  </div>
                ))}
              </div>
            )}
            </CardContent>
          </Card>

          <div className="mt-8">
            <h2 className="text-xl font-display font-bold mb-4">Company Monitoring Overview</h2>
            {companyMonitoringLoading ? (
              <Card className="glass-panel border-0">
                <CardContent className="p-6 text-muted-foreground">Loading monitoring overview...</CardContent>
              </Card>
            ) : (companyMonitoring?.supervisors || []).length === 0 ? (
              <Card className="glass-panel border-0">
                <CardContent className="p-6 text-muted-foreground">No supervisors found for your company.</CardContent>
              </Card>
            ) : (
              <div className="space-y-4">
                {companyMonitoring?.supervisors.map((sup: any) => {
                  const expanded = expandedSupervisorEmail === sup.email;
                  return (
                    <Card key={sup.id || sup.email} className="glass-panel border-0">
                      <CardContent className="p-4">
                        <div className="flex items-center justify-between">
                          <div>
                            <p className="font-semibold">{sup.name || sup.email}</p>
                            <p className="text-xs text-muted-foreground">{sup.email}</p>
                          </div>
                          <div className="flex gap-2">
                            <Badge variant="destructive" className="bg-destructive/15 text-destructive">
                              High Risk: {sup.highRiskCount}
                            </Badge>
                            <Badge variant="outline" className="border-emerald-500/30 text-emerald-500">
                              High Positive: {sup.highPositiveCount}
                            </Badge>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                setExpandedSupervisorEmail(expanded ? null : sup.email)
                              }
                            >
                              {expanded ? "Hide" : "View"}
                            </Button>
                          </div>
                        </div>

                        {expanded && (
                          <div className="mt-4 space-y-2">
                            {sup.employees.slice(0, 8).map((e: any) => (
                              <div
                                key={e.id || e.email}
                                className="flex items-center justify-between text-sm"
                              >
                                <div className="min-w-0">
                                  <p className="font-medium truncate">{e.name || e.email}</p>
                                  <p className="text-xs text-muted-foreground">
                                    Latest: {e.latestEmotion} ({Math.round(e.latestConfidence * 100)}%)
                                  </p>
                                </div>
                                <Badge
                                  variant={e.highRisk ? "destructive" : e.highPositive ? "default" : "secondary"}
                                  className={
                                    e.highRisk
                                      ? "bg-destructive/15 text-destructive"
                                      : e.highPositive
                                      ? "bg-emerald-500/15 text-emerald-500"
                                      : ""
                                  }
                                >
                                  {e.highRisk ? "High Risk" : e.highPositive ? "High Positive" : "Normal"}
                                </Badge>
                              </div>
                            ))}
                          </div>
                        )}
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            )}
          </div>
        </>
      )}
    </DashboardLayout>
  );
}
