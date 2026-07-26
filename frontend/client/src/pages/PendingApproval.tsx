import { useEffect } from "react";
import { useLocation } from "wouter";
import { motion } from "framer-motion";
import { Clock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useMyProfile } from "@/hooks/use-profiles";
import { useAuth } from "@/hooks/use-auth";

export function PendingApproval() {
  const [, setLocation] = useLocation();
  const { logout } = useAuth();
  const { data: profile, refetch } = useMyProfile();

  // Poll for approval status
  useEffect(() => {
    const interval = setInterval(() => {
      refetch();
    }, 5000);
    return () => clearInterval(interval);
  }, [refetch]);

  useEffect(() => {
    if (profile && profile.is_approved) {
      setLocation(`/${profile.role}/dashboard`);
    }
  }, [profile, setLocation]);

  return (
    <div className="min-h-screen bg-background flex flex-col items-center justify-center p-4">
      <motion.div 
        initial={{ scale: 0.9, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        className="max-w-md w-full text-center glass-panel p-10 rounded-3xl"
      >
        <div className="w-24 h-24 bg-amber-500/10 text-amber-500 rounded-full flex items-center justify-center mx-auto mb-8 shadow-inner">
          <Clock className="w-12 h-12 animate-pulse" />
        </div>
        
        <h1 className="text-3xl font-display font-bold mb-4">Pending Approval</h1>
        <p className="text-muted-foreground mb-8 text-lg leading-relaxed">
          Your request for <span className="font-semibold text-foreground capitalize">{profile?.role}</span> access is currently being reviewed by an administrator. You will be redirected automatically once approved.
        </p>

        <div className="flex flex-col gap-4">
          <Button variant="outline" onClick={() => logout()}>
            Sign Out
          </Button>
        </div>
      </motion.div>
    </div>
  );
}
