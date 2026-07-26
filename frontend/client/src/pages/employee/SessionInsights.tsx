import { useEffect, useMemo, useState } from "react";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { useMyProfile } from "@/hooks/use-profiles";
import { useSessions } from "@/hooks/use-sessions";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { format } from "date-fns";

function toStress(point: any): number {
  const fused = point?.fused || {};
  return Math.min(
    100,
    ((fused.angry || 0) * 100) +
      ((fused.sad || 0) * 50) +
      ((fused.fear || 0) * 75) +
      ((fused.disgust || 0) * 25)
  );
}

function dominantEmotion(point: any): string {
  const fused = point?.fused || {};
  const entries = Object.entries(fused) as Array<[string, number]>;
  if (!entries.length) return "neutral";
  return entries.sort((a, b) => b[1] - a[1])[0][0];
}

export function SessionInsights() {
  const { data: profile } = useMyProfile();
  const { data: sessions, isLoading } = useSessions({ employeeId: profile?.id });

  const completed = useMemo(
    () => (sessions || []).filter((s: any) => s.status === "completed"),
    [sessions]
  );

  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get("sessionId");
    if (fromUrl) setSelectedId(fromUrl);
  }, []);
  const selected = useMemo(
    () => completed.find((s: any) => s.id === selectedId) || completed[0],
    [completed, selectedId]
  );

  const stats = useMemo(() => {
    if (!selected) return null;
    const timeline = (selected as any).timeline || [];
    const stressPoints = timeline.map(toStress);
    const avgStress =
      stressPoints.length > 0
        ? Math.round(stressPoints.reduce((a: number, b: number) => a + b, 0) / stressPoints.length)
        : 0;

    const emotionCounts: Record<string, number> = {};
    for (const pt of timeline) {
      const d = dominantEmotion(pt);
      emotionCounts[d] = (emotionCounts[d] || 0) + 1;
    }
    const topEmotions = Object.entries(emotionCounts)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 4);

    return {
      avgStress,
      points: timeline.length,
      topEmotions,
      startedAt: (selected as any).startTime || (selected as any).endTime,
      endedAt: (selected as any).endTime,
    };
  }, [selected]);

  return (
    <DashboardLayout>
      <div className="h-[calc(100vh-10rem)] grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="glass-panel border-0 lg:col-span-1 overflow-hidden">
          <CardContent className="p-0 h-full overflow-y-auto">
            <div className="p-4 border-b border-border/50 font-display font-bold">Sessions</div>
            {isLoading ? (
              <div className="p-4 text-sm text-muted-foreground">Loading sessions...</div>
            ) : completed.length === 0 ? (
              <div className="p-4 text-sm text-muted-foreground">No completed sessions yet.</div>
            ) : (
              <div className="divide-y border-border/50">
                {completed.map((s: any) => {
                  const startedAt = s.startTime || s.endTime;
                  const active = (selected?.id || completed[0]?.id) === s.id;
                  return (
                    <button
                      key={s.id}
                      onClick={() => setSelectedId(s.id)}
                      className={`w-full text-left p-4 hover:bg-muted/30 ${active ? "bg-primary/5" : ""}`}
                    >
                      <div className="font-semibold">Monitoring Session</div>
                      <div className="text-xs text-muted-foreground mt-1">
                        {startedAt ? format(new Date(startedAt), "MMM dd, yyyy - HH:mm") : "Unknown"}
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="glass-panel border-0 lg:col-span-2">
          <CardContent className="p-6 h-full overflow-y-auto">
            {!selected || !stats ? (
              <div className="text-muted-foreground">Select a session to view details.</div>
            ) : (
              <div className="space-y-6">
                <div>
                  <h2 className="text-2xl font-display font-bold">Session Details</h2>
                  <p className="text-sm text-muted-foreground mt-1">
                    {stats.startedAt ? format(new Date(stats.startedAt), "PPP p") : "Unknown"}{" "}
                    {stats.endedAt ? `- ${format(new Date(stats.endedAt), "PPP p")}` : ""}
                  </p>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div className="p-4 rounded-xl border border-border/50 bg-muted/20">
                    <div className="text-xs text-muted-foreground uppercase">Avg Stress</div>
                    <div className="text-2xl font-bold">{stats.avgStress}</div>
                  </div>
                  <div className="p-4 rounded-xl border border-border/50 bg-muted/20">
                    <div className="text-xs text-muted-foreground uppercase">Emotion Points</div>
                    <div className="text-2xl font-bold">{stats.points}</div>
                  </div>
                  <div className="p-4 rounded-xl border border-border/50 bg-muted/20">
                    <div className="text-xs text-muted-foreground uppercase">Status</div>
                    <div className="text-2xl font-bold capitalize">{(selected as any).status}</div>
                  </div>
                </div>

                <div>
                  <h3 className="font-display font-bold mb-2">Most Common Emotions</h3>
                  <div className="flex flex-wrap gap-2">
                    {stats.topEmotions.length === 0 ? (
                      <span className="text-sm text-muted-foreground">No emotion data in this session.</span>
                    ) : (
                      stats.topEmotions.map(([emotion, count]) => (
                        <Badge key={emotion} variant="outline">
                          {emotion}: {count}
                        </Badge>
                      ))
                    )}
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
}

