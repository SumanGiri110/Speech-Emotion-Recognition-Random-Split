import { useMemo, useState } from "react";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { useAlerts, useResolveAlert, type AlertItem } from "@/hooks/use-alerts";
import { useMyProfile } from "@/hooks/use-profiles";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

function timeAgo(v?: Date | string | null): string {
  if (!v) return "Unknown time";
  const d = new Date(v);
  const sec = Math.max(1, Math.floor((Date.now() - d.getTime()) / 1000));
  if (sec < 60) return `${sec}s ago`;
  if (sec < 3600) return `${Math.floor(sec / 60)}m ago`;
  if (sec < 86400) return `${Math.floor(sec / 3600)}h ago`;
  return `${Math.floor(sec / 86400)}d ago`;
}

function severityClasses(level?: string): string {
  if (level === "critical") return "bg-red-500/10 text-red-400";
  if (level === "warning") return "bg-amber-500/10 text-amber-400";
  return "bg-blue-500/10 text-blue-400";
}

function AlertsContent({
  title,
  canResolve,
  filterByLevel,
}: {
  title: string;
  canResolve: boolean;
  filterByLevel: boolean;
}) {
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [level, setLevel] = useState<string>("");
  const { data: alerts = [], isLoading } = useAlerts(
    { resolved: false, level: filterByLevel && level ? level : undefined },
    30_000
  );
  const resolveAlert = useResolveAlert();

  const selectedIds = useMemo(
    () => Object.keys(selected).filter((id) => selected[id]),
    [selected]
  );

  const onResolveOne = async (id: string) => {
    await resolveAlert.mutateAsync(id);
  };

  const onResolveSelected = async () => {
    await Promise.all(selectedIds.map((id) => resolveAlert.mutateAsync(id)));
    setSelected({});
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between gap-4">
          <h1 className="text-3xl font-display font-bold text-foreground">{title}</h1>
          <div className="flex items-center gap-2">
            {filterByLevel && (
              <select
                className="h-10 rounded-lg border border-border bg-card px-3 text-sm"
                value={level}
                onChange={(e) => setLevel(e.target.value)}
              >
                <option value="">All Levels</option>
                <option value="info">Info</option>
                <option value="warning">Warning</option>
                <option value="critical">Critical</option>
              </select>
            )}
            {canResolve && (
              <Button
                variant="outline"
                disabled={selectedIds.length === 0 || resolveAlert.isPending}
                onClick={onResolveSelected}
              >
                Resolve Selected ({selectedIds.length})
              </Button>
            )}
          </div>
        </div>

        {isLoading ? (
          <Card><CardContent className="p-6 text-muted-foreground">Loading alerts...</CardContent></Card>
        ) : alerts.length === 0 ? (
          <Card><CardContent className="p-6 text-muted-foreground">No active alerts.</CardContent></Card>
        ) : (
          <div className="grid grid-cols-1 gap-4">
            {alerts.map((alert: AlertItem) => (
              <Card key={alert.id}>
                <CardHeader className="pb-2">
                  <CardTitle className="text-base flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      {canResolve && (
                        <input
                          type="checkbox"
                          checked={!!selected[alert.id]}
                          onChange={(e) =>
                            setSelected((prev) => ({ ...prev, [alert.id]: e.target.checked }))
                          }
                        />
                      )}
                      <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${severityClasses(alert.level)}`}>
                        {(alert.level || "info").toUpperCase()}
                      </span>
                    </div>
                    <span className="text-xs text-muted-foreground">{timeAgo(alert.timestamp)}</span>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-1">
                  <p className="text-sm font-medium text-foreground">
                    {alert.employee_name || alert.employee_email || "Employee"}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {alert.message || "Negative emotion threshold triggered"}
                  </p>
                  {canResolve && (
                    <div className="pt-2">
                      <Button size="sm" variant="outline" onClick={() => onResolveOne(alert.id)}>
                        Resolve
                      </Button>
                    </div>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}

export function SupervisorAlertsPage() {
  return <AlertsContent title="Supervisor Alerts" canResolve={true} filterByLevel={true} />;
}

export function AdminAlertsPage() {
  return <AlertsContent title="Company Alerts" canResolve={true} filterByLevel={true} />;
}

export function EmployeeAlertsPage() {
  return <AlertsContent title="My Alerts" canResolve={false} filterByLevel={false} />;
}
