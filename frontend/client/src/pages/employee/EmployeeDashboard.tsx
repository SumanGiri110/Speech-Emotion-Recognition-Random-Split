import { Link } from "wouter";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { StatCard } from "@/components/ui/StatCard";
import { Button } from "@/components/ui/button";
import { Play, Clock, HeartPulse, Calendar } from "lucide-react";
import { useSessions } from "@/hooks/use-sessions";
import { useMyProfile } from "@/hooks/use-profiles";
import { Card, CardContent } from "@/components/ui/card";
import { format } from "date-fns";
import { useMemo } from "react";

export function EmployeeDashboard() {
  const { data: profile } = useMyProfile();
  const { data: sessions, isLoading } = useSessions({ employeeId: profile?.id });

  const activeSession = sessions?.find(s => s.status === "active");
  const completedSessions = sessions?.filter(s => s.status === "completed") || [];
  const completedThisWeek = useMemo(() => {
    const now = new Date();
    const weekAgo = new Date(now);
    weekAgo.setDate(now.getDate() - 7);
    return completedSessions.filter((s: any) => {
      const ts = s.endTime || s.startTime;
      return ts ? new Date(ts) >= weekAgo : false;
    }).length;
  }, [completedSessions]);

  const analytics = useMemo(() => {
    const allPoints = completedSessions.flatMap((s: any) => s.timeline || []);
    if (!allPoints.length) {
      return {
        avgStressLevel: "Low",
        weeklyTrend: "Flat",
        topEmotion: "Neutral",
      };
    }

    const stressVals = allPoints.map((pt: any) => {
      const fused = pt?.fused || {};
      return Math.min(
        100,
        ((fused.angry || 0) * 100) +
          ((fused.sad || 0) * 50) +
          ((fused.fear || 0) * 75) +
          ((fused.disgust || 0) * 25)
      );
    });
    const avgStress = stressVals.reduce((a: number, b: number) => a + b, 0) / stressVals.length;
    const avgStressLevel = avgStress >= 65 ? "High" : avgStress >= 35 ? "Medium" : "Low";

    const emotionCounts: Record<string, number> = {};
    for (const pt of allPoints) {
      const fused = pt?.fused || {};
      const entries = Object.entries(fused) as Array<[string, number]>;
      if (!entries.length) continue;
      const top = entries.sort((a, b) => b[1] - a[1])[0][0];
      emotionCounts[top] = (emotionCounts[top] || 0) + 1;
    }
    const topEmotion =
      Object.entries(emotionCounts).sort((a, b) => b[1] - a[1])[0]?.[0] || "Neutral";

    const recent = completedSessions
      .filter((s: any) => !!(s.endTime || s.startTime))
      .sort(
        (a: any, b: any) =>
          new Date(b.endTime || b.startTime).getTime() - new Date(a.endTime || a.startTime).getTime()
      )
      .slice(0, 6);
    const firstHalf = recent.slice(Math.floor(recent.length / 2));
    const secondHalf = recent.slice(0, Math.floor(recent.length / 2));

    const score = (ss: any[]) =>
      ss
        .flatMap((s: any) => s.timeline || [])
        .map((pt: any) => {
          const fused = pt?.fused || {};
          return ((fused.angry || 0) * 100) + ((fused.sad || 0) * 50) + ((fused.fear || 0) * 75);
        })
        .reduce((a: number, b: number) => a + b, 0);
    const trendDelta = score(secondHalf) - score(firstHalf);
    const weeklyTrend = trendDelta > 20 ? "Rising" : trendDelta < -20 ? "Improving" : "Stable";

    return { avgStressLevel, weeklyTrend, topEmotion: topEmotion[0].toUpperCase() + topEmotion.slice(1) };
  }, [completedSessions]);

  return (
    <DashboardLayout>
      <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 mb-8">
        <div>
          <h1 className="text-3xl font-display font-bold text-foreground">My Dashboard</h1>
          <p className="text-muted-foreground mt-1">Track your wellness and monitoring sessions.</p>
        </div>
        
        {activeSession ? (
          <Link href="/employee/monitoring">
            <Button size="lg" className="bg-emerald-600 hover:bg-emerald-700 text-white shadow-lg shadow-emerald-500/25 animate-pulse">
              <Activity className="mr-2 w-5 h-5" />
              Return to Active Session
            </Button>
          </Link>
        ) : (
          <Link href="/employee/monitoring">
            <Button size="lg" className="bg-primary hover:bg-primary/90 shadow-lg shadow-primary/25">
              <Play className="mr-2 w-5 h-5" />
              Start New Session
            </Button>
          </Link>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        <StatCard 
          title="Total Sessions" 
          value={sessions?.length || 0} 
          icon={<Clock className="w-6 h-6" />} 
          delay={0.1}
        />
        <StatCard 
          title="Avg Stress Level" 
          value={analytics.avgStressLevel}
          icon={<HeartPulse className="w-6 h-6" />} 
          trend={{ value: completedThisWeek, isPositive: analytics.weeklyTrend === "Improving" }}
          delay={0.2}
        />
        <StatCard 
          title="Most Common Emotion" 
          value={analytics.topEmotion}
          icon={<Activity className="w-6 h-6" />} 
          delay={0.3}
        />
        <StatCard 
          title="Weekly Trend" 
          value={analytics.weeklyTrend} 
          icon={<Activity className="w-6 h-6" />} 
          delay={0.4}
        />
      </div>

      <h2 className="text-xl font-display font-bold mb-4">Recent History</h2>
      <Card className="glass-panel border-0">
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-8 text-center text-muted-foreground">Loading history...</div>
          ) : completedSessions.length === 0 ? (
            <div className="p-12 text-center text-muted-foreground flex flex-col items-center">
              <Calendar className="w-12 h-12 mb-4 opacity-20" />
              <p>No completed sessions yet.</p>
            </div>
          ) : (
            <div className="divide-y border-border/50">
              {completedSessions.map((session) => (
                <Link key={session.id} href={`/employee/sessions?sessionId=${session.id}`}>
                <div className="p-4 flex items-center justify-between hover:bg-muted/30 transition-colors cursor-pointer">
                  <div className="flex items-center gap-4">
                    <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center text-primary">
                      <Clock className="w-5 h-5" />
                    </div>
                    <div>
                      <p className="font-semibold text-foreground">Monitoring Session</p>
                      <p className="text-sm text-muted-foreground">
                        {session.startTime
                          ? format(new Date(session.startTime), 'MMM dd, yyyy - HH:mm')
                          : session.endTime
                          ? format(new Date(session.endTime), 'MMM dd, yyyy - HH:mm')
                          : 'Unknown'}
                      </p>
                    </div>
                  </div>
                  <div className="text-right">
                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-500">
                      Completed
                    </span>
                  </div>
                </div>
                </Link>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </DashboardLayout>
  );
}

// Ensure Activity icon is imported locally here since used above
import { Activity } from "lucide-react";
