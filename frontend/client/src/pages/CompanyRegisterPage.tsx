import { useState } from "react";
import { useLocation } from "wouter";
import { motion } from "framer-motion";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useRegisterCompany } from "@/hooks/use-companies";

export function CompanyRegisterPage() {
  const [, setLocation] = useLocation();
  const registerCompany = useRegisterCompany();

  const [companyName, setCompanyName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminName, setAdminName] = useState("");

  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    setError(null);
    if (!companyName.trim() || !adminEmail.trim()) {
      setError("Company name and admin email are required.");
      return;
    }

    try {
      await registerCompany.mutateAsync({
        companyName: companyName.trim(),
        adminEmail: adminEmail.trim(),
        adminName: adminName.trim() || undefined,
      });
      setLocation("/login");
    } catch (e: any) {
      setError(e?.message || "Failed to register company");
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-background">
      <Card className="w-full max-w-xl glass-panel">
        <CardContent className="p-6">
          <motion.h1
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="text-2xl font-display font-bold mb-2"
          >
            Register a New Company
          </motion.h1>
          <p className="text-muted-foreground mb-6">
            Your company admin account will be pending until the system admin approves it.
          </p>

          <div className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium">Company Name</label>
              <input
                className="w-full rounded-xl bg-muted/50 border border-border px-4 py-2 text-sm"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium">Admin Email</label>
              <input
                className="w-full rounded-xl bg-muted/50 border border-border px-4 py-2 text-sm"
                value={adminEmail}
                onChange={(e) => setAdminEmail(e.target.value)}
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium">Admin Name (optional)</label>
              <input
                className="w-full rounded-xl bg-muted/50 border border-border px-4 py-2 text-sm"
                value={adminName}
                onChange={(e) => setAdminName(e.target.value)}
              />
            </div>

            {error && <p className="text-sm text-destructive">{error}</p>}

            <Button
              size="lg"
              className="w-full"
              disabled={registerCompany.isPending}
              onClick={handleSubmit}
            >
              {registerCompany.isPending ? "Submitting..." : "Submit Registration"}
            </Button>

            <Button
              size="lg"
              variant="outline"
              className="w-full"
              disabled={registerCompany.isPending}
              onClick={() => setLocation("/login")}
            >
              Back to Login
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

