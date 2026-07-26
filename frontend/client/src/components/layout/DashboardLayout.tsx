import { ReactNode, MouseEvent } from "react";
import { Link, useLocation } from "wouter";
import { useAuth } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";
import { 
  Activity, 
  LayoutDashboard, 
  Users, 
  ShieldAlert, 
  Clock3,
  Settings,
  LogOut,
  Menu,
  BrainCircuit
} from "lucide-react";
import { useMyProfile } from "@/hooks/use-profiles";
import { useUpdateProfile } from "@/hooks/use-profiles";
import { useSessions, useUpdateSession } from "@/hooks/use-sessions";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";

export function DashboardLayout({ children }: { children: ReactNode }) {
  const [location, setLocation] = useLocation();
  const { user, logout } = useAuth();
  const { data: profile } = useMyProfile();
  const { data: activeSessions } = useSessions(
    profile?.role === "employee" && profile?.id ? { employeeId: profile.id, status: "active" } : undefined
  );
  const activeSession = activeSessions?.[0];
  const updateSession = useUpdateSession();
  const updateProfile = useUpdateProfile();

  const handleNavClick = async (e: MouseEvent, href: string) => {
    // If an employee tries to navigate away while a monitoring session is active,
    // confirm and end the active session to prevent stale/duplicate state on return.
    const leavingMonitoring =
      location === "/employee/monitoring" && profile?.role === "employee" && profile?.isOnline && href !== "/employee/monitoring";

    if (!leavingMonitoring) return;

    e.preventDefault();

    const confirmed = window.confirm(
      "Your monitoring session is currently active. Leaving now will end this session. Do you want to continue?"
    );
    if (!confirmed) return;

    try {
      if (activeSession?.id) {
        await updateSession.mutateAsync({
          id: activeSession.id as string,
          status: "completed",
          endTime: new Date(),
        });
      }
    } catch (err) {
      console.error("Failed to end session while navigating:", err);
    }

    try {
      if (profile?.id) {
        await updateProfile.mutateAsync({
          id: profile.id,
          isOnline: false,
          cameraEnabled: false,
          micEnabled: false,
        });
      }
    } catch (err) {
      console.error("Failed to update profile while navigating:", err);
    }

    setLocation(href);
  };

  const navItems = [
    { name: "Dashboard", href: `/${profile?.role}/dashboard`, icon: <LayoutDashboard className="w-5 h-5" />, roles: ["admin", "supervisor", "employee"] },
    { name: "Live Monitoring", href: "/employee/monitoring", icon: <Activity className="w-5 h-5" />, roles: ["employee"] },
    { name: "Session Insights", href: "/employee/sessions", icon: <Clock3 className="w-5 h-5" />, roles: ["employee"] },
    { name: "My Alerts", href: "/employee/alerts", icon: <ShieldAlert className="w-5 h-5" />, roles: ["employee"] },
    { name: "Team Overview", href: "/supervisor/team", icon: <Users className="w-5 h-5" />, roles: ["supervisor"] },
    { name: "Alert Center", href: "/supervisor/alerts", icon: <ShieldAlert className="w-5 h-5" />, roles: ["supervisor"] },
    { name: "System Config", href: "/admin/dashboard", icon: <Settings className="w-5 h-5" />, roles: ["admin"] },
    { name: "Alert Center", href: "/admin/alerts", icon: <ShieldAlert className="w-5 h-5" />, roles: ["admin"] },
  ];

  const filteredNav = navItems.filter(item => profile?.role && item.roles.includes(profile.role));

  return (
    <div className="min-h-screen flex bg-background/50 dark:bg-background">
      {/* Sidebar */}
      <aside className="w-72 hidden md:flex flex-col border-r border-border/50 glass-panel z-10 rounded-none h-screen sticky top-0">
        <div className="p-6 flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-primary to-secondary flex items-center justify-center text-white shadow-lg">
            <BrainCircuit className="w-6 h-6" />
          </div>
          <div>
            <h2 className="font-display font-bold text-xl leading-none text-foreground">AuraSense</h2>
            <p className="text-xs text-muted-foreground font-medium uppercase tracking-widest mt-1">Enterprise</p>
          </div>
        </div>

        <div className="px-4 py-6 flex-1 flex flex-col gap-2">
          {filteredNav.map((item) => {
            const isActive = location === item.href;
            return (
              <Link 
                // `item.href` can repeat (e.g. admin has two items pointing to `/admin/dashboard`).
                // Use a composite key to keep React reconciliation stable.
                key={`${item.href}-${item.name}`} 
                href={item.href}
                onClick={(e) => handleNavClick(e, item.href)}
                className={`
                  flex items-center gap-3 px-4 py-3 rounded-xl font-medium transition-all duration-200 group
                  ${isActive 
                    ? "bg-primary/10 text-primary shadow-sm" 
                    : "text-muted-foreground hover:bg-muted hover:text-foreground"}
                `}
              >
                <div className={`${isActive ? "text-primary" : "text-muted-foreground group-hover:text-foreground"}`}>
                  {item.icon}
                </div>
                {item.name}
              </Link>
            );
          })}
        </div>

        <div className="p-4 border-t border-border/50">
          <div className="flex items-center gap-3 px-2 py-3 mb-4 bg-muted/50 rounded-xl border border-border/50">
            <Avatar className="h-10 w-10 border border-border">
              <AvatarImage src={user?.profileImageUrl || ""} />
              <AvatarFallback className="bg-primary/20 text-primary font-bold">
                {user?.firstName?.[0] || user?.email?.[0] || "U"}
              </AvatarFallback>
            </Avatar>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold truncate text-foreground">
                {user?.firstName} {user?.lastName}
              </p>
              <p className="text-xs text-muted-foreground capitalize">
                {profile?.role || "Pending Role"}
              </p>
            </div>
          </div>
          
          <Button 
            variant="ghost" 
            className="w-full justify-start text-muted-foreground hover:text-destructive hover:bg-destructive/10"
            onClick={() => logout()}
          >
            <LogOut className="w-5 h-5 mr-3" />
            Sign Out
          </Button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col min-h-screen overflow-x-hidden relative">
        {/* Mobile Header */}
        <header className="md:hidden h-16 border-b border-border/50 glass-panel flex items-center justify-between px-4 sticky top-0 z-20">
          <div className="flex items-center gap-2">
            <BrainCircuit className="w-6 h-6 text-primary" />
            <span className="font-display font-bold text-lg">AuraSense</span>
          </div>
          <Button variant="ghost" size="icon">
            <Menu className="w-6 h-6" />
          </Button>
        </header>

        <div className="flex-1 p-4 md:p-8 lg:p-10 max-w-7xl mx-auto w-full">
          {children}
        </div>
      </main>
    </div>
  );
}
