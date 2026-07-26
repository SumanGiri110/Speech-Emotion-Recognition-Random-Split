import { useEffect, useMemo, useState } from "react";
import { useLocation } from "wouter";
import { useAuth } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";
import { BrainCircuit, Check, ChevronsUpDown } from "lucide-react";
import { motion } from "framer-motion";
import { useApprovedCompanies } from "@/hooks/use-companies";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { cn } from "@/lib/utils";

export function LoginPage() {
  const { isAuthenticated, isLoading } = useAuth();
  const [, setLocation] = useLocation();
  const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;

  const { data: companies, isLoading: companiesLoading } = useApprovedCompanies();
  const [selectedCompanyId, setSelectedCompanyId] = useState<string | null>(null);
  const [companyOpen, setCompanyOpen] = useState(false);
  const selectedCompanyName = useMemo(
    () => companies?.find((c) => c.id === selectedCompanyId)?.name,
    [companies, selectedCompanyId]
  );

  const loginWithGoogle = async (
    role: "employee" | "supervisor" | "admin",
    companyId?: string | null
  ) => {
    try {
      const url = new URL(`${BACKEND_URL}/api/auth/google/login`);
      url.searchParams.set("role", role);
      if (companyId) url.searchParams.set("companyId", companyId);
      const res = await fetch(url.toString());
      if (!res.ok) throw new Error("Failed to initiate login");
      const { authorization_url } = await res.json();
      window.location.href = authorization_url;
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      setLocation("/dashboard");
    }
  }, [isAuthenticated, isLoading, setLocation]);

  if (isLoading) return null;

  return (
    <div className="min-h-screen flex bg-background">
      {/* Left Panel - Visuals */}
      <div className="hidden lg:flex w-1/2 relative bg-slate-950 items-center justify-center overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-primary/20 via-background/0 to-background/0" />
        <div className="absolute top-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-primary/50 to-transparent opacity-50" />
        <div className="absolute bottom-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-primary/50 to-transparent opacity-50" />
        
        <img 
          src="https://images.unsplash.com/photo-1551288049-bebda4e38f71?q=80&w=2070&auto=format&fit=crop" 
          alt="Data visualization abstract" 
          className="absolute inset-0 w-full h-full object-cover opacity-20 mix-blend-luminosity"
        />

        <div className="relative z-10 max-w-lg px-12 text-center text-white">
          <motion.div 
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8 }}
            className="mb-8 flex justify-center"
          >
            <div className="w-20 h-20 rounded-2xl bg-gradient-to-br from-primary to-secondary flex items-center justify-center shadow-2xl shadow-primary/20 border border-white/10">
              <BrainCircuit className="w-10 h-10 text-white" />
            </div>
          </motion.div>
          <h1 className="text-5xl font-display font-bold mb-6 tracking-tight leading-tight">
            Enterprise <span className="text-transparent bg-clip-text bg-gradient-to-r from-indigo-400 to-violet-400">Intelligence</span>
          </h1>
          <p className="text-lg text-slate-400 font-medium leading-relaxed">
            Access your secure workforce monitoring dashboard and emotional intelligence tools.
          </p>
        </div>
      </div>

      {/* Right Panel - Auth */}
      <div className="w-full lg:w-1/2 flex items-center justify-center p-8 sm:p-12 relative bg-card">
        <div className="max-w-md w-full">
          <div className="lg:hidden flex items-center gap-3 mb-12">
            <BrainCircuit className="w-8 h-8 text-primary" />
            <span className="font-display font-bold text-2xl tracking-tight">AuraSense</span>
          </div>

          <motion.div 
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.6 }}
          >
            <h2 className="text-3xl font-display font-bold text-foreground mb-2">Welcome Back</h2>
            <p className="text-muted-foreground mb-8">Sign in to access your dashboard and monitoring tools.</p>

            <div className="space-y-4">
              <div className="space-y-2">
                <label className="text-xs font-bold uppercase tracking-wider text-muted-foreground/70">
                  Company
                </label>
                <Popover open={companyOpen} onOpenChange={setCompanyOpen}>
                  <PopoverTrigger asChild>
                    <Button
                      variant="outline"
                      role="combobox"
                      aria-expanded={companyOpen}
                      className="w-full h-12 justify-between rounded-xl bg-muted/50 border-border text-sm font-normal"
                      disabled={companiesLoading}
                    >
                      <span className="truncate">
                        {selectedCompanyName || (companiesLoading ? "Loading companies..." : "Search company...")}
                      </span>
                      <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
                    </Button>
                  </PopoverTrigger>
                  <PopoverContent align="start" className="w-[var(--radix-popover-trigger-width)] p-0 z-[80]">
                    <Command>
                      <CommandInput placeholder="Search company..." />
                      <CommandList>
                        <CommandEmpty>No companies found.</CommandEmpty>
                        <CommandGroup>
                          {(companies || []).map((c) => (
                            <CommandItem
                              key={c.id}
                              value={`${c.name} ${c.id}`}
                              onSelect={() => {
                                setSelectedCompanyId(c.id);
                                setCompanyOpen(false);
                              }}
                            >
                              <Check
                                className={cn(
                                  "mr-2 h-4 w-4",
                                  selectedCompanyId === c.id ? "opacity-100" : "opacity-0"
                                )}
                              />
                              {c.name}
                            </CommandItem>
                          ))}
                        </CommandGroup>
                      </CommandList>
                    </Command>
                  </PopoverContent>
                </Popover>
              </div>

              <Button
                size="lg"
                className="w-full h-14 text-lg font-semibold bg-foreground text-background hover:bg-foreground/90 shadow-xl hover:-translate-y-0.5 transition-all duration-200"
                disabled={companiesLoading || !selectedCompanyId}
                onClick={() => loginWithGoogle("employee", selectedCompanyId)}
              >
                Log In as Employee
              </Button>

              <Button
                size="lg"
                variant="outline"
                className="w-full h-14 text-lg font-semibold"
                disabled={companiesLoading || !selectedCompanyId}
                onClick={() => loginWithGoogle("supervisor", selectedCompanyId)}
              >
                Log In as Supervisor
              </Button>

              <Button
                size="lg"
                variant="ghost"
                className="w-full h-12 text-lg font-semibold"
                onClick={() => loginWithGoogle("admin")}
              >
                Log In as Admin
              </Button>

              <Button
                size="lg"
                variant="outline"
                className="w-full h-12 text-lg font-semibold"
                onClick={() => setLocation("/company-register")}
              >
                Register a New Company
              </Button>

              <p className="text-center text-sm text-muted-foreground mt-6">
                By continuing, you agree to our <a href="#" className="underline hover:text-foreground">Terms of Service</a> and <a href="#" className="underline hover:text-foreground">Privacy Policy</a>.
              </p>
            </div>
          </motion.div>
        </div>
      </div>
    </div>
  );
}
