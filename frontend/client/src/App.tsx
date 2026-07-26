import { Switch, Route, Redirect } from "wouter";
import { useEffect } from "react";
import { queryClient } from "./lib/queryClient";
import { QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useAuth } from "@/hooks/use-auth";
import { useMyProfile } from "@/hooks/use-profiles";
import { UserRole } from "./types/auth";
import NotFound from "@/pages/not-found";
import { useFrontendConfig } from "./hooks/use-frontend-config"; // Import the new hook

import { LandingPage } from "@/pages/LandingPage";
import { RoleSelection } from "@/pages/RoleSelection";
import { PendingApproval } from "@/pages/PendingApproval";
import { AdminDashboard } from "@/pages/admin/AdminDashboard";
import { SupervisorDashboard } from "@/pages/supervisor/SupervisorDashboard";
import { EmployeeDashboard } from "@/pages/employee/EmployeeDashboard";
import { MonitoringSession } from "@/pages/employee/MonitoringSession";
import { SessionInsights } from "@/pages/employee/SessionInsights";
import { SupervisorAlertsPage, AdminAlertsPage, EmployeeAlertsPage } from "@/pages/alerts/AlertsPage";
import { LoginPage } from "@/pages/LoginPage";
import { CompanyRegisterPage } from "@/pages/CompanyRegisterPage";

// A wrapper to handle routing based on authentication and profile status
function ProtectedRoute({ component: Component, allowedRoles }: { component: any, allowedRoles?: UserRole[] }) {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const { data: profile, isLoading: profileLoading } = useMyProfile();

  if (authLoading || (isAuthenticated && profileLoading)) {
    return <div className="min-h-screen flex items-center justify-center bg-background text-primary">Loading AuraSense...</div>;
  }

  if (!isAuthenticated) {
    return <Redirect to="/login" />;
  }

  // If user is authenticated but has no profile, force them to role selection
  if (!profile) {
    return <Redirect to="/role-selection" />;
  }

  // If user has a profile but is not approved (e.g., supervisor pending admin approval)
  if (!profile.is_approved) {
    return <Redirect to="/pending-approval" />;
  }

  // Role-based access control
  if (allowedRoles && !allowedRoles.includes(profile.role)) {
    return <Redirect to={`/${profile.role}/dashboard`} />;
  }

  return <Component />;
}

// Router component handles intelligent redirects
function DynamicDashboard() {
  const { data: profile, isLoading } = useMyProfile();
  
  if (isLoading) return null;
  if (!profile) return <Redirect to="/role-selection" />;
  
  return <Redirect to={`/${profile.role}/dashboard`} />;
}

function RoleSelectionRoute() {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) return null;
  if (!isAuthenticated) return <Redirect to="/login" />;
  return <RoleSelection />;
}

function PendingApprovalRoute() {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) return null;
  if (!isAuthenticated) return <Redirect to="/login" />;
  return <PendingApproval />;
}

function Router() {
  return (
    <Switch>
      <Route path="/" component={LandingPage} />
      <Route path="/login" component={LoginPage} />
      <Route path="/company-register" component={CompanyRegisterPage} />
      
      {/* Onboarding Flow */}
      <Route path="/role-selection" component={RoleSelectionRoute} />
      <Route path="/pending-approval" component={PendingApprovalRoute} />

      {/* Dynamic Route that auto-forwards to the correct dashboard */}
      <Route path="/dashboard" component={() => <ProtectedRoute component={DynamicDashboard} />} />

      {/* Admin Routes */}
      <Route path="/admin/dashboard" component={() => <ProtectedRoute component={AdminDashboard} allowedRoles={[UserRole.ADMIN]} />} />
      <Route path="/admin/alerts" component={() => <ProtectedRoute component={AdminAlertsPage} allowedRoles={[UserRole.ADMIN]} />} />

      {/* Supervisor Routes */}
      <Route path="/supervisor/dashboard" component={() => <ProtectedRoute component={SupervisorDashboard} allowedRoles={[UserRole.SUPERVISOR]} />} />
      <Route path="/supervisor/team" component={() => <ProtectedRoute component={SupervisorDashboard} allowedRoles={[UserRole.SUPERVISOR]} />} />
      <Route path="/supervisor/alerts" component={() => <ProtectedRoute component={SupervisorAlertsPage} allowedRoles={[UserRole.SUPERVISOR]} />} />

      {/* Employee Routes */}
      <Route path="/employee/dashboard" component={() => <ProtectedRoute component={EmployeeDashboard} allowedRoles={[UserRole.EMPLOYEE]} />} />
      <Route path="/employee/monitoring" component={() => <ProtectedRoute component={MonitoringSession} allowedRoles={[UserRole.EMPLOYEE]} />} />
      <Route path="/employee/sessions" component={() => <ProtectedRoute component={SessionInsights} allowedRoles={[UserRole.EMPLOYEE]} />} />
      <Route path="/employee/alerts" component={() => <ProtectedRoute component={EmployeeAlertsPage} allowedRoles={[UserRole.EMPLOYEE]} />} />

      {/* Fallback */}
      <Route component={NotFound} />
    </Switch>
  );
}

function AppContent() {
  const { data: frontendConfig, isLoading: configLoading } = useFrontendConfig();

  function hexToHslParts(hex: string): string {
    const h = hex.replace("#", "");
    const r = parseInt(h.substring(0, 2), 16) / 255;
    const g = parseInt(h.substring(2, 4), 16) / 255;
    const b = parseInt(h.substring(4, 6), 16) / 255;
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    let hDeg = 0;
    let s = 0;
    const l = (max + min) / 2;
    if (max !== min) {
      const d = max - min;
      s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
      switch (max) {
        case r:
          hDeg = (g - b) / d + (g < b ? 6 : 0);
          break;
        case g:
          hDeg = (b - r) / d + 2;
          break;
        case b:
          hDeg = (r - g) / d + 4;
          break;
      }
      hDeg = hDeg * 60;
    }
    const sPct = Math.round(s * 100);
    const lPct = Math.round(l * 100);
    const hRound = Math.round(hDeg);
    return `${hRound} ${sPct}% ${lPct}%`;
  }

  useEffect(() => {
    if (frontendConfig) {
      const primaryHsl = hexToHslParts(frontendConfig.theme_colors.primary);
      const secondaryHsl = hexToHslParts(frontendConfig.theme_colors.secondary);
      document.documentElement.style.setProperty('--primary', primaryHsl);
      document.documentElement.style.setProperty('--secondary', secondaryHsl);
      document.documentElement.style.setProperty('--font-family', frontendConfig.branding_settings.font_family);
    }
  }, [frontendConfig]);

  if (configLoading) {
    return <div className="min-h-screen flex items-center justify-center bg-background text-primary">Loading Configuration...</div>;
  }

  return <Router />;
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <Toaster />
        <AppContent />
      </TooltipProvider>
    </QueryClientProvider>
  );
}

export default App;
