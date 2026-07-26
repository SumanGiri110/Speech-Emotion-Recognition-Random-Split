import { useEffect, useMemo, useState } from "react";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { useAlerts } from "@/hooks/use-alerts";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { AlertCircle, CheckCircle2, Activity, Users, Sparkles, Angry } from "lucide-react";
import { format } from "date-fns";
import { useQueryClient } from "@tanstack/react-query";
import { useSupervisorMonitoringOverview } from "@/hooks/use-supervisor-monitoring";

export function SupervisorDashboard() {
  const queryClient = useQueryClient();
  const points = 5;
  const historyLimit = 5;
  const { data: monitoring, isLoading: monitoringLoading } = useSupervisorMonitoringOverview(points, historyLimit);
  const { data: alerts, isLoading: alertsLoading } = useAlerts({ resolved: false });

  const team = monitoring?.employees || [];
  const activeEmployees = useMemo(() => team.filter((e) => !!e.isOnline), [team]);
  const highRiskEmployees = useMemo(() => team.filter((e) => e.highRisk && e.isOnline), [team]);
  const highPositiveEmployees = useMemo(() => team.filter((e) => e.highPositive && e.isOnline), [team]);
  const angryEmployees = useMemo(() => team.filter((e) => e.isCustomerAngry && e.isOnline), [team]);

  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<Array<any>>([]);
  const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;

  const getAuthHeaders = (): Record<string, string> => {
    const token = localStorage.getItem("jwt_token");
    return token ? { Authorization: `Bearer ${token}` } : {};
  };

  useEffect(() => {
    const q = searchQuery.trim();
    if (!q || q.length < 2) {
      setSearchResults([]);
      return;
    }
    const t = setTimeout(async () => {
      try {
        const res = await fetch(
          `${BACKEND_URL}/api/supervisor/search-employees?q=${encodeURIComponent(q)}`,
          { headers: getAuthHeaders() }
        );
        if (!res.ok) throw new Error("search_failed");
        const data = await res.json();
        setSearchResults(data || []);
      } catch {
        setSearchResults([]);
      }
    }, 300);
    return () => clearTimeout(t);
  }, [searchQuery]);

  const addEmployeeToMonitoring = async (employeeEmail: string) => {
    await fetch(`${BACKEND_URL}/api/supervisor/add-employee/${encodeURIComponent(employeeEmail)}`, {
      method: "POST",
      headers: { ...getAuthHeaders() },
    });
    setSearchQuery("");
    setSearchResults([]);
    await queryClient.invalidateQueries({ queryKey: ["supervisor.monitoring.overview"] });
  };

  const removeEmployeeFromMonitoring = async (employeeEmail: string) => {
    await fetch(`${BACKEND_URL}/api/supervisor/remove-employee/${encodeURIComponent(employeeEmail)}`, {
      method: "DELETE",
      headers: { ...getAuthHeaders() },
    });
    await queryClient.invalidateQueries({ queryKey: ["supervisor.monitoring.overview"] });
  };

  return (
    <DashboardLayout>
      <div className="mb-8">
        <h1 className="text-3xl font-display font-bold text-foreground">Tenant Monitoring</h1>
        <p className="text-muted-foreground mt-1">
          High-risk / high-positive classification derived from recent fused emotion points.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
        <Card className="glass-panel border-0 bg-gradient-to-br from-card to-card">
          <CardContent className="p-6 flex items-center gap-4">
            <div className="w-12 h-12 rounded-xl bg-blue-500/10 flex items-center justify-center text-blue-500">
              <Users className="w-6 h-6" />
            </div>
            <div>
              <p className="text-sm text-muted-foreground font-medium">Total Team Size</p>
              <p className="text-3xl font-display font-bold">{monitoring?.summary.monitoredCount || 0}</p>
            </div>
          </CardContent>
        </Card>

        <Card className="glass-panel border-0 bg-gradient-to-br from-card to-card">
          <CardContent className="p-6 flex items-center gap-4">
            <div className="w-12 h-12 rounded-xl bg-emerald-500/10 flex items-center justify-center text-emerald-500">
              <Activity className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <p className="text-sm text-muted-foreground font-medium">Active Now</p>
              <p className="text-3xl font-display font-bold">{activeEmployees.length}</p>
            </div>
          </CardContent>
        </Card>

        <Card className="glass-panel border-0 bg-gradient-to-br from-orange-500/5 to-orange-500/10 border-orange-500/20">
          <CardContent className="p-6 flex items-center gap-4">
            <div className="w-12 h-12 rounded-xl bg-orange-500 flex items-center justify-center text-white shadow-lg shadow-orange-500/40">
              <Angry className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <p className="text-sm text-orange-500 font-medium">Angry Customers Now</p>
              <p className="text-3xl font-display font-bold text-orange-500">
                {monitoring?.summary.angryCustomerCount || 0}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card className="glass-panel border-0 bg-gradient-to-br from-destructive/5 to-destructive/10 border-destructive/20">
          <CardContent className="p-6 flex items-center gap-4">
            <div className="w-12 h-12 rounded-xl bg-destructive flex items-center justify-center text-white shadow-lg shadow-destructive/40">
              <AlertCircle className="w-6 h-6" />
            </div>
            <div>
              <p className="text-sm text-destructive font-medium">Critical Alerts</p>
              <p className="text-3xl font-display font-bold text-destructive">{alerts?.length || 0}</p>
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Left Column: Team List */}
        <div className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-display font-bold">Monitored Employees</h2>
            <div className="flex gap-2">
              <Badge variant="destructive" className="bg-destructive/15 text-destructive">
                High Risk: {monitoring?.summary.highRiskCount || 0}
              </Badge>
              <Badge variant="outline" className="border-emerald-500/30 text-emerald-500">
                High Positive: {monitoring?.summary.highPositiveCount || 0}
              </Badge>
            </div>
          </div>

          {monitoringLoading ? (
            <div className="p-8 text-center text-muted-foreground">Loading monitoring...</div>
          ) : team.length === 0 ? (
            <Card className="glass-panel p-8 text-center text-muted-foreground">
              No monitored employees yet.
            </Card>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {team.map((emp) => {
                const expanded = expandedId === emp.id;
                return (
                  <Card
                    key={emp.id}
                    className={`glass-panel overflow-hidden hover:border-primary/30 transition-all cursor-pointer ${
                      emp.isCustomerAngry && emp.isOnline ? "ring-2 ring-orange-500/60" : ""
                    }`}
                    onClick={() => setExpandedId(expanded ? null : emp.id)}
                  >
                    <div
                      className={`h-1.5 w-full ${
                        !emp.isOnline ? "bg-muted" : emp.highRisk ? "bg-destructive" : emp.highPositive ? "bg-emerald-500" : "bg-emerald-500/60"
                      }`}
                    />
                    <CardContent className="p-5">
                      <div className="flex justify-between items-start mb-4">
                        <div>
                          <p className="font-bold text-lg leading-tight">{emp.name || emp.email}</p>
                          <p className="text-xs text-muted-foreground mt-1">{emp.email}</p>
                        </div>
                        <div className="flex flex-col items-end gap-1">
                          <Badge
                            variant={emp.isOnline ? "default" : "secondary"}
                            className={
                              emp.isOnline
                                ? "bg-emerald-500/10 text-emerald-500 hover:bg-emerald-500/20"
                                : ""
                            }
                          >
                            {emp.isOnline ? "Online" : "Offline"}
                          </Badge>
                          {emp.isCustomerAngry && emp.isOnline && (
                            <Badge className="bg-orange-500/15 text-orange-500 hover:bg-orange-500/20 flex items-center gap-1">
                              <Angry className="w-3 h-3" /> Angry
                            </Badge>
                          )}
                        </div>
                      </div>

                      <div className="space-y-3 bg-muted/30 p-3 rounded-lg border border-border/50">
                        <div className="flex justify-between text-sm">
                          <span className="text-muted-foreground">Latest (Fused)</span>
                          <span className="font-semibold">
                            {emp.latestEmotion}{" "}
                            <span className="text-muted-foreground font-normal">({Math.round(emp.latestConfidence * 100)}%)</span>
                          </span>
                        </div>
                        <div className="flex justify-between text-sm">
                          <span className="text-muted-foreground">Classification</span>
                          <span
                            className={`font-semibold capitalize ${
                              emp.highRisk ? "text-destructive" : emp.highPositive ? "text-emerald-500" : "text-emerald-500"
                            }`}
                          >
                            {emp.highRisk ? "High Risk" : emp.highPositive ? "High Positive" : "Normal"}
                          </span>
                        </div>
                        <div className="flex justify-between text-sm">
                          <span className="text-muted-foreground">Neg/Pos Avg</span>
                          <span className="font-semibold">
                            {(emp.averageNegativeScore || 0).toFixed(2)} / {(emp.averagePositiveScore || 0).toFixed(2)}
                          </span>
                        </div>
                      </div>

                      {expanded && (
                        <div className="mt-4 space-y-3">
                          <div className="flex items-center gap-2 text-sm text-muted-foreground">
                            <Sparkles className="w-4 h-4" />
                            Recent session history
                          </div>
                          <div className="space-y-2">
                            {emp.sessionHistory.slice(0, 4).map((s) => (
                              <div key={s.id} className="flex justify-between text-xs text-muted-foreground">
                                <span className="capitalize">{s.status}</span>
                                <span>
                                  {s.startTime
                                    ? format(new Date(s.startTime), "MMM dd, yyyy - HH:mm")
                                    : "Unknown"}
                                </span>
                              </div>
                            ))}
                          </div>
                          <div className="pt-2">
                            <Button
                              size="sm"
                              variant="outline"
                              className="text-destructive hover:bg-destructive hover:text-white"
                              onClick={(e) => {
                                e.stopPropagation();
                                removeEmployeeFromMonitoring(emp.email);
                              }}
                            >
                              Remove from Monitoring
                            </Button>
                          </div>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}

          {/* Add to monitoring */}
          <Card className="glass-panel border-0 mt-6">
            <CardContent className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="font-display font-bold">Add Employees to Monitor</h3>
                <Badge variant="outline">Company-scoped</Badge>
              </div>
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search by email or name..."
                className="w-full rounded-xl bg-muted/50 border border-border px-4 py-2 text-sm"
              />
              {searchQuery.trim().length >= 2 && (
                <div className="space-y-2">
                  {searchResults.length === 0 ? (
                    <p className="text-sm text-muted-foreground">No employees found.</p>
                  ) : (
                    searchResults.slice(0, 8).map((emp) => (
                      <div key={emp.id || emp.email} className="flex items-center justify-between">
                        <div>
                          <p className="text-sm font-medium">{emp.name || emp.email}</p>
                          <p className="text-xs text-muted-foreground">{emp.email}</p>
                        </div>
                        <Button
                          size="sm"
                          onClick={() => addEmployeeToMonitoring(emp.email)}
                          className="bg-emerald-600 hover:bg-emerald-700"
                        >
                          Add
                        </Button>
                      </div>
                    ))
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Right Column: Alerts */}
        <div className="space-y-4">
          <h2 className="text-xl font-display font-bold">Angry Customers</h2>
          <Card className="glass-panel border-0 overflow-hidden">
            <div className="p-4 border-b border-border/50 bg-orange-500/10">
              <h3 className="font-semibold flex items-center gap-2 text-orange-500">
                <Angry className="w-4 h-4" />
                Flagged right now
              </h3>
            </div>
            <div className="max-h-64 overflow-y-auto p-4 space-y-3">
              {monitoringLoading ? (
                <div className="text-center text-sm text-muted-foreground py-4">Loading...</div>
              ) : angryEmployees.length === 0 ? (
                <div className="text-center text-sm text-muted-foreground py-4">
                  No angry customers detected right now.
                </div>
              ) : (
                angryEmployees.map((emp) => (
                  <div
                    key={emp.id}
                    className="bg-orange-500/5 border border-orange-500/30 rounded-xl p-3 flex items-center justify-between"
                  >
                    <div>
                      <p className="text-sm font-semibold">{emp.name || emp.email}</p>
                      <p className="text-xs text-muted-foreground">{emp.email}</p>
                    </div>
                    <Badge className="bg-orange-500/15 text-orange-500 hover:bg-orange-500/20">
                      {Math.round(emp.latestConfidence * 100)}%
                    </Badge>
                  </div>
                ))
              )}
            </div>
          </Card>

          <h2 className="text-xl font-display font-bold pt-2">Action Center</h2>
          <Card className="glass-panel border-0 h-[600px] flex flex-col">
            <div className="p-4 border-b border-border/50 bg-muted/20">
              <h3 className="font-semibold flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-amber-500" /> 
                Unresolved Alerts
              </h3>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-3">
              {alertsLoading ? (
                <div className="text-center text-sm text-muted-foreground py-8">Loading alerts...</div>
              ) : alerts?.length === 0 ? (
                <div className="text-center flex flex-col items-center justify-center h-full text-muted-foreground">
                  <CheckCircle2 className="w-12 h-12 mb-3 opacity-20 text-emerald-500" />
                  <p>All clear! No pending alerts.</p>
                </div>
              ) : (
                alerts?.map(alert => (
                  <div key={alert.id} className="bg-card border border-destructive/20 rounded-xl p-3 shadow-sm relative overflow-hidden">
                    <div className="absolute left-0 top-0 bottom-0 w-1 bg-destructive" />
                    <div className="flex justify-between items-start mb-2 pl-2">
                      <Badge variant="destructive" className="text-[10px] uppercase tracking-wider">{alert.type}</Badge>
                      <span className="text-[10px] text-muted-foreground">
                        {alert.timestamp ? format(new Date(alert.timestamp), 'HH:mm:ss') : ''}
                      </span>
                    </div>
                    <p className="text-sm font-medium pl-2 mb-3">{alert.message}</p>
                    <div className="flex justify-between items-center pl-2">
                      <span className="text-xs text-muted-foreground">Emp #{alert.employeeId}</span>
                    </div>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      </div>
    </DashboardLayout>
  );
}
