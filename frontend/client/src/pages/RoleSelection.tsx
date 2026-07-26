import { useState, useEffect } from "react";
import { useLocation } from "wouter";
import { motion } from "framer-motion";
import { UserCog, MonitorPlay, Users } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useCreateProfile, useMyProfile } from "@/hooks/use-profiles";
import { useAuth } from "@/hooks/use-auth";
import { UserRole } from "@/types/auth";

export function RoleSelection() {
  const [, setLocation] = useLocation();
  const { user } = useAuth();
  const { data: profile, isLoading: isProfileLoading } = useMyProfile();
  const { mutate: createProfile, isPending } = useCreateProfile();
  const [selectedRole, setSelectedRole] = useState<string | null>(null);

  useEffect(() => {
    if (!isProfileLoading && profile) {
      if (profile.status === "pending") {
        setLocation("/pending-approval");
      } else {
        setLocation(`/${profile.role}/dashboard`);
      }
    }
  }, [profile, isProfileLoading, setLocation]);

  const handleCreateProfile = () => {
    if (!selectedRole || !user?.claims?.sub) return;
    
    createProfile({
      userId: user.claims.sub,
      role: selectedRole as UserRole,
      status: selectedRole === "employee" ? "approved" : "pending" // Auto-approve employees for demo
    });
  };

  const roles = [
    { id: "employee", title: "Employee", desc: "Join monitoring sessions and view personal analytics.", icon: MonitorPlay },
    { id: "supervisor", title: "Supervisor", desc: "Monitor team health, manage alerts, and review sessions.", icon: Users },
    { id: "admin", title: "Administrator", desc: "Configure system, manage users, and view organization insights.", icon: UserCog },
  ];

  return (
    <div className="min-h-screen bg-background flex flex-col items-center justify-center p-4">
      <div className="max-w-4xl w-full">
        <div className="text-center mb-12">
          <motion.h1 
            initial={{ opacity: 0, y: -20 }}
            animate={{ opacity: 1, y: 0 }}
            className="text-4xl font-display font-bold mb-4"
          >
            Welcome, {user?.firstName || 'User'}!
          </motion.h1>
          <motion.p 
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.1 }}
            className="text-xl text-muted-foreground"
          >
            Please select your role to configure your workspace.
          </motion.p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-12">
          {roles.map((role, i) => {
            const isSelected = selectedRole === role.id;
            return (
              <motion.div
                key={role.id}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: i * 0.1 + 0.2 }}
                onClick={() => setSelectedRole(role.id)}
                className="cursor-pointer"
              >
                <Card className={`
                  h-full transition-all duration-300 border-2
                  ${isSelected 
                    ? "border-primary bg-primary/5 shadow-xl shadow-primary/20 scale-105" 
                    : "border-border/50 hover:border-primary/50 hover:shadow-lg bg-card"}
                `}>
                  <CardContent className="p-8 text-center flex flex-col items-center h-full">
                    <div className={`
                      w-16 h-16 rounded-full mb-6 flex items-center justify-center transition-colors
                      ${isSelected ? "bg-primary text-white shadow-lg" : "bg-muted text-muted-foreground"}
                    `}>
                      <role.icon className="w-8 h-8" />
                    </div>
                    <h3 className="text-2xl font-bold font-display mb-3">{role.title}</h3>
                    <p className="text-muted-foreground leading-relaxed">{role.desc}</p>
                  </CardContent>
                </Card>
              </motion.div>
            );
          })}
        </div>

        <motion.div 
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.6 }}
          className="flex justify-center"
        >
          <Button 
            size="lg" 
            className="w-full md:w-auto px-12 h-14 text-lg"
            disabled={!selectedRole || isPending}
            onClick={handleCreateProfile}
          >
            {isPending ? "Setting up workspace..." : "Continue to Dashboard"}
          </Button>
        </motion.div>
      </div>
    </div>
  );
}
