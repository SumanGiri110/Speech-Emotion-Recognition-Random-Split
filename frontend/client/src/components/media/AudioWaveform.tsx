import { useEffect, useRef } from "react";
import { motion } from "framer-motion";
import { Mic, MicOff } from "lucide-react";

interface AudioWaveformProps {
  isRecording?: boolean;
  analyser?: AnalyserNode | null;
}

export function AudioWaveform({ isRecording = false, analyser = null }: AudioWaveformProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !analyser) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const resize = () => {
      const { width, height } = canvas.getBoundingClientRect();
      canvas.width = width * dpr;
      canvas.height = height * dpr;
    };
    resize();
    window.addEventListener("resize", resize);

    const dataArray = new Uint8Array(analyser.fftSize);
    const primaryColor = getComputedStyle(document.documentElement).getPropertyValue("--primary").trim();

    const draw = () => {
      rafRef.current = requestAnimationFrame(draw);
      analyser.getByteTimeDomainData(dataArray);

      const { width, height } = canvas;
      ctx.clearRect(0, 0, width, height);

      ctx.lineWidth = 2 * dpr;
      ctx.strokeStyle = primaryColor ? `hsl(${primaryColor})` : "#6366f1";
      ctx.beginPath();

      const sliceWidth = width / dataArray.length;
      let x = 0;
      for (let i = 0; i < dataArray.length; i++) {
        const v = dataArray[i] / 128.0; // 0..2, centered at 1
        const y = (v * height) / 2;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
        x += sliceWidth;
      }
      ctx.lineTo(width, height / 2);
      ctx.stroke();
    };
    draw();

    return () => {
      window.removeEventListener("resize", resize);
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [analyser]);

  const isActive = isRecording && !!analyser;

  return (
    <div className="relative rounded-2xl overflow-hidden bg-black/90 h-28 w-full shadow-xl border border-white/10">
      <canvas ref={canvasRef} className="w-full h-full" />

      <div className="absolute top-3 left-4 flex items-center gap-2">
        {isActive ? (
          <motion.div
            animate={{ opacity: [1, 0.5, 1] }}
            transition={{ repeat: Infinity, duration: 2 }}
            className="flex items-center gap-2 bg-black/50 backdrop-blur-md px-3 py-1 rounded-full border border-white/10"
          >
            <Mic className="w-3 h-3 text-primary" />
            <span className="text-xs font-semibold text-white tracking-widest uppercase">Audio</span>
          </motion.div>
        ) : (
          <div className="flex items-center gap-2 bg-black/50 backdrop-blur-md px-3 py-1 rounded-full border border-white/10 text-muted-foreground">
            <MicOff className="w-3 h-3" />
            <span className="text-xs font-semibold tracking-widest uppercase">No Signal</span>
          </div>
        )}
      </div>

      {!isActive && (
        <div className="absolute inset-0 flex items-center justify-center text-muted-foreground text-sm">
          {isRecording ? "Waiting for microphone..." : "Audio waveform will appear here"}
        </div>
      )}
    </div>
  );
}
