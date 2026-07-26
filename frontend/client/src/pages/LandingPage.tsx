import { useLocation } from "wouter";
import { useAuth } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";
import { 
  BrainCircuit, 
  ShieldCheck, 
  Activity, 
  LineChart, 
  ArrowRight, 
  CheckCircle2,
  Users,
  Zap,
  Lock
} from "lucide-react";
import { motion } from "framer-motion";

export function LandingPage() {
  const { isAuthenticated } = useAuth();
  const [, setLocation] = useLocation();
  const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;

  const handleGetStarted = () => {
    if (isAuthenticated) {
      setLocation("/dashboard");
    } else {
      setLocation("/login");
    }
  };

  return (
    <div className="min-h-screen bg-background selection:bg-primary/20">
      {/* Navigation */}
      <nav className="fixed top-0 w-full z-50 glass-panel border-none bg-background/80 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <div className="flex items-center gap-2 cursor-pointer" onClick={() => setLocation("/")}>
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-primary to-secondary flex items-center justify-center shadow-lg shadow-primary/20">
                <BrainCircuit className="w-5 h-5 text-white" />
              </div>
              <span className="font-display font-bold text-xl tracking-tight">AuraSense</span>
            </div>
            
            <div className="hidden md:flex items-center gap-8">
              <a href="#features" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Features</a>
              <a href="#how-it-works" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">How it Works</a>
              <a href="#security" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Security</a>
              <div className="h-4 w-px bg-border" />
              <Button variant="ghost" className="text-sm font-medium" onClick={() => setLocation("/login")}>
                Login
              </Button>
              <Button size="sm" className="font-semibold shadow-lg shadow-primary/25" onClick={handleGetStarted}>
                Get Started
              </Button>
            </div>
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section className="relative pt-32 pb-20 lg:pt-48 lg:pb-32 overflow-hidden">
        {/* Background Gradients */}
        <div className="absolute top-0 left-1/2 -translate-x-1/2 w-full h-full -z-10">
          <div className="absolute top-[-10%] left-[-10%] w-[40%] h-[40%] bg-primary/10 blur-[120px] rounded-full" />
          <div className="absolute bottom-[10%] right-[-5%] w-[30%] h-[30%] bg-secondary/10 blur-[100px] rounded-full" />
        </div>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid lg:grid-cols-2 gap-12 items-center">
            <motion.div
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.6 }}
            >
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-primary/10 border border-primary/20 text-primary text-xs font-bold uppercase tracking-wider mb-6">
                <Zap className="w-3 h-3" />
                Next-Gen Workforce Intelligence
              </div>
              <h1 className="text-5xl lg:text-7xl font-display font-extrabold mb-6 leading-[1.1] tracking-tight text-gradient">
                Monitor Wellbeing, <br />
                <span className="text-gradient-primary">With Precision AI.</span>
              </h1>
              <p className="text-xl text-muted-foreground mb-10 max-w-lg leading-relaxed">
                India's first privacy-first emotional AI platform. Connect with real-time biometric insights to foster a healthier, more productive organization.
              </p>
              
              <div className="flex flex-col sm:flex-row gap-4 mb-12">
                <Button size="lg" className="h-14 px-8 text-lg font-bold shadow-2xl shadow-primary/30 group" onClick={handleGetStarted}>
                  Get Started for Free
                  <ArrowRight className="ml-2 w-5 h-5 group-hover:translate-x-1 transition-transform" />
                </Button>
                <Button size="lg" variant="outline" className="h-14 px-8 text-lg font-bold glass-panel border-none">
                  Book a Demo
                </Button>
              </div>

              <div className="flex items-center gap-8 text-sm font-medium text-muted-foreground/80">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                  Verified Biometrics
                </div>
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                  Real-time Tracking
                </div>
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                  4.8+ Rating
                </div>
              </div>
            </motion.div>

            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.8, delay: 0.2 }}
              className="relative"
            >
              <div className="relative z-10 p-2 rounded-3xl glass-panel bg-white/40 dark:bg-black/20 shadow-2xl shadow-primary/10">
                <div className="bg-background/80 backdrop-blur-sm rounded-2xl p-6 lg:p-10 border border-white/20">
                  <div className="flex items-center justify-between mb-8">
                    <h3 className="text-xl font-bold flex items-center gap-2">
                      <Activity className="w-5 h-5 text-primary" />
                      Live Monitoring
                    </h3>
                    <div className="px-2 py-1 rounded-md bg-emerald-500/10 text-emerald-500 text-[10px] font-bold uppercase tracking-widest animate-pulse">
                      Live
                    </div>
                  </div>
                  
                  <div className="space-y-6">
                    <div className="space-y-2">
                      <label className="text-xs font-bold uppercase tracking-wider text-muted-foreground/60">Organization Unit</label>
                      <div className="h-12 w-full rounded-xl bg-muted/50 border border-border flex items-center px-4 text-sm font-medium">
                        Select Department
                      </div>
                    </div>
                    <div className="space-y-2">
                      <label className="text-xs font-bold uppercase tracking-wider text-muted-foreground/60">Risk Threshold</label>
                      <div className="h-12 w-full rounded-xl bg-muted/50 border border-border flex items-center px-4 text-sm font-medium">
                        Select Level
                      </div>
                    </div>
                    <Button className="w-full h-14 text-lg font-bold shadow-xl shadow-primary/20 group">
                      View Insights
                      <ArrowRight className="ml-2 w-5 h-5 group-hover:translate-x-1 transition-transform" />
                    </Button>
                  </div>
                </div>
              </div>

              {/* Decorative elements */}
              <div className="absolute -top-6 -right-6 w-32 h-32 bg-secondary/20 blur-3xl rounded-full -z-10" />
              <div className="absolute -bottom-6 -left-6 w-32 h-32 bg-primary/20 blur-3xl rounded-full -z-10" />
            </motion.div>
          </div>
        </div>
      </section>

      {/* Stats Section */}
      <section className="py-12 border-y border-border/50 bg-muted/30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-8">
            <div className="text-center">
              <div className="text-4xl font-display font-extrabold text-gradient mb-1">8,928+</div>
              <div className="text-xs font-bold uppercase tracking-widest text-muted-foreground/60">Sessions Monitored</div>
            </div>
            <div className="text-center">
              <div className="text-4xl font-display font-extrabold text-gradient mb-1">456+</div>
              <div className="text-xs font-bold uppercase tracking-widest text-muted-foreground/60">Orgs Connected</div>
            </div>
            <div className="text-center">
              <div className="text-4xl font-display font-extrabold text-gradient mb-1">4.2★</div>
              <div className="text-xs font-bold uppercase tracking-widest text-muted-foreground/60">Average Wellbeing</div>
            </div>
            <div className="text-center">
              <div className="text-4xl font-display font-extrabold text-gradient mb-1">2,748+</div>
              <div className="text-xs font-bold uppercase tracking-widest text-muted-foreground/60">Active Employees</div>
            </div>
          </div>
        </div>
      </section>

      {/* Features Grid */}
      <section id="features" className="py-24">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-20">
            <h2 className="text-3xl lg:text-5xl font-display font-extrabold mb-4 tracking-tight">Everything you need to <span className="text-gradient-primary">scale wellbeing.</span></h2>
            <p className="text-lg text-muted-foreground font-medium">Built for the modern enterprise, AuraSense provides the tools to monitor and improve organizational health.</p>
          </div>

          <div className="grid md:grid-cols-3 gap-8">
            {[
              {
                icon: ShieldCheck,
                title: "Privacy First",
                desc: "Enterprise-grade security with end-to-end encrypted biometric analysis.",
                color: "text-emerald-500",
                bg: "bg-emerald-500/10"
              },
              {
                icon: Activity,
                title: "Real-time Insights",
                desc: "Instant stress and fatigue detection powered by edge-AI processing.",
                color: "text-blue-500",
                bg: "bg-blue-500/10"
              },
              {
                icon: LineChart,
                title: "Trend Analysis",
                desc: "Identify long-term patterns and seasonal burnout risks with ease.",
                color: "text-primary",
                bg: "bg-primary/10"
              }
            ].map((feature, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.1 }}
                className="p-8 rounded-2xl glass-panel hover-lift border-none bg-card/40"
              >
                <div className={`w-12 h-12 rounded-xl ${feature.bg} flex items-center justify-center mb-6`}>
                  <feature.icon className={`w-6 h-6 ${feature.color}`} />
                </div>
                <h3 className="text-xl font-bold mb-3">{feature.title}</h3>
                <p className="text-muted-foreground leading-relaxed">{feature.desc}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* Security CTA */}
      <section id="security" className="py-24 bg-slate-950 text-white relative overflow-hidden">
        <div className="absolute top-0 left-0 w-full h-full bg-[radial-gradient(circle_at_50%_50%,rgba(99,102,241,0.1),transparent)]" />
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 relative z-10">
          <div className="flex flex-col lg:flex-row items-center justify-between gap-12">
            <div className="max-w-xl">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/20 border border-emerald-500/30 text-emerald-400 text-xs font-bold uppercase tracking-wider mb-6">
                <Lock className="w-3 h-3" />
                Enterprise Grade Security
              </div>
              <h2 className="text-4xl lg:text-6xl font-display font-extrabold mb-6 tracking-tight">Your data, <br />staying <span className="text-emerald-400">your data.</span></h2>
              <p className="text-lg text-slate-400 font-medium leading-relaxed">We utilize advanced zero-knowledge proofs and on-device processing to ensure individual privacy while delivering organizational insights.</p>
            </div>
            <div className="flex gap-4">
              <Button size="lg" className="h-14 px-8 font-bold bg-white text-black hover:bg-slate-200 shadow-2xl" onClick={handleGetStarted}>
                Join 500+ Organizations
              </Button>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="py-12 border-t border-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col md:flex-row justify-between items-center gap-8">
            <div className="flex items-center gap-2">
              <div className="w-6 h-6 rounded bg-primary flex items-center justify-center">
                <BrainCircuit className="w-4 h-4 text-white" />
              </div>
              <span className="font-display font-bold text-lg tracking-tight">AuraSense</span>
            </div>
            <div className="flex gap-8 text-sm font-medium text-muted-foreground">
              <a href="#" className="hover:text-foreground transition-colors">Privacy</a>
              <a href="#" className="hover:text-foreground transition-colors">Terms</a>
              <a href="#" className="hover:text-foreground transition-colors">Contact</a>
            </div>
            <div className="text-sm text-muted-foreground font-medium">
              © 2026 AuraSense AI. All rights reserved.
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
