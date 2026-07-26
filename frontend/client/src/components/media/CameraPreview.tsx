import { useEffect, useRef } from "react";
import { motion } from "framer-motion";
import { VideoOff, MicOff, Maximize, AlertCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface CameraPreviewProps {
  isRecording?: boolean;
  emotion?: string;
  riskLevel?: string;
  stream?: MediaStream | null;
  confidence?: number;
}

export function CameraPreview({
  isRecording = false,
  emotion = "Neutral",
  riskLevel = "Low",
  stream = null,
  confidence = 0,
}: CameraPreviewProps) {
  const videoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    if (!videoRef.current) return;
    // Attach/detach the MediaStream to the visible video element.
    // This avoids timing issues where `stream` arrives before the video ref mounts.
    videoRef.current.srcObject = stream;
  }, [stream, isRecording]);

  const isHighRisk = riskLevel.toLowerCase() === "high";

  return (
    <div className="relative rounded-2xl overflow-hidden bg-black/90 aspect-video w-full shadow-2xl border border-white/10 group">
      {isRecording ? (
        stream ? (
          <>
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full h-full object-cover"
            />

            {/* AI Analysis Overlay */}
            <div className="absolute inset-0 pointer-events-none">
              <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.03)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.03)_1px,transparent_1px)] bg-[size:40px_40px] [mask-image:radial-gradient(ellipse_60%_60%_at_50%_50%,#000_70%,transparent_100%)]" />

              <motion.div
                className="absolute left-1/3 top-1/4 w-1/3 h-1/2 border border-primary/50 rounded-xl bg-primary/5"
                animate={{
                  x: [0, 5, -5, 0],
                  y: [0, -5, 5, 0],
                  scale: [1, 1.02, 0.98, 1],
                }}
                transition={{ repeat: Infinity, duration: 4, ease: "easeInOut" }}
              >
                <div className="absolute -top-6 left-0 flex gap-2">
                  <Badge
                    variant={isHighRisk ? "destructive" : "secondary"}
                    className="font-mono text-xs shadow-lg backdrop-blur-md bg-background/80"
                  >
                    {emotion}
                  </Badge>
                  <Badge
                    variant="outline"
                    className="font-mono text-xs text-primary border-primary/50 shadow-lg backdrop-blur-md bg-background/80"
                  >
                    Conf: {confidence}%
                  </Badge>
                </div>

                {/* Corner brackets */}
                <div className="absolute -left-1 -top-1 w-4 h-4 border-l-2 border-t-2 border-primary rounded-tl-md" />
                <div className="absolute -right-1 -top-1 w-4 h-4 border-r-2 border-t-2 border-primary rounded-tr-md" />
                <div className="absolute -left-1 -bottom-1 w-4 h-4 border-l-2 border-b-2 border-primary rounded-bl-md" />
                <div className="absolute -right-1 -bottom-1 w-4 h-4 border-r-2 border-b-2 border-primary rounded-br-md" />
              </motion.div>
            </div>

            {/* REC indicator */}
            <div className="absolute top-4 right-4 flex items-center gap-3">
              <motion.div
                animate={{ opacity: [1, 0.5, 1] }}
                transition={{ repeat: Infinity, duration: 2 }}
                className="flex items-center gap-2 bg-black/50 backdrop-blur-md px-3 py-1.5 rounded-full border border-white/10"
              >
                <div className="w-2.5 h-2.5 rounded-full bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.8)]" />
                <span className="text-xs font-semibold text-white tracking-widest uppercase">REC</span>
              </motion.div>
            </div>
          </>
        ) : (
          // Recording started but stream not yet assigned — show loading state
          <div className="absolute inset-0 flex flex-col items-center justify-center text-muted-foreground">
            <motion.div
              animate={{ opacity: [0.4, 1, 0.4] }}
              transition={{ repeat: Infinity, duration: 1.5 }}
              className="p-6 rounded-full bg-white/5 border border-white/10 mb-4"
            >
              <VideoOff className="w-8 h-8" />
            </motion.div>
            <p className="font-medium text-lg">Initializing Camera...</p>
            <p className="text-sm opacity-70 mt-1">Requesting media access</p>
          </div>
        )
      ) : (
        <div className="absolute inset-0 flex flex-col items-center justify-center text-muted-foreground">
          <div className="p-6 rounded-full bg-white/5 border border-white/10 mb-4">
            <VideoOff className="w-8 h-8" />
          </div>
          <p className="font-medium text-lg">Camera Offline</p>
          <p className="text-sm opacity-70 mt-1">Start a session to begin monitoring</p>
        </div>
      )}

      {/* Controls Overlay */}
      <div className="absolute bottom-4 left-1/2 -translate-x-1/2 flex items-center gap-4 bg-black/60 backdrop-blur-lg px-6 py-3 rounded-full border border-white/10 opacity-0 group-hover:opacity-100 transition-opacity duration-300">
        <button className="text-white/70 hover:text-white transition-colors">
          <MicOff className="w-5 h-5" />
        </button>
        <button className="text-white/70 hover:text-white transition-colors">
          <VideoOff className="w-5 h-5" />
        </button>
        <div className="w-px h-6 bg-white/20" />
        <button className="text-white/70 hover:text-white transition-colors">
          <Maximize className="w-5 h-5" />
        </button>
      </div>

      {isHighRisk && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="absolute inset-0 border-4 border-destructive rounded-2xl pointer-events-none"
        >
          <div className="absolute top-4 left-4 bg-destructive text-destructive-foreground px-4 py-2 rounded-lg font-bold flex items-center gap-2 shadow-lg animate-pulse">
            <AlertCircle className="w-5 h-5" />
            HIGH RISK DETECTED
          </div>
        </motion.div>
      )}
    </div>
  );
}