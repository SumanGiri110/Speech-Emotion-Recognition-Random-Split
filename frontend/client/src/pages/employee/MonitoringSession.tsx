import { useState, useEffect, useRef, useCallback } from "react";
import { useLocation } from "wouter";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { AudioWaveform } from "@/components/media/AudioWaveform";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCreateSession, useUpdateSession, useSessions } from "@/hooks/use-sessions";
import { useMyProfile, useUpdateProfile } from "@/hooks/use-profiles";
import { useWebSocket } from "@/hooks/use-websocket";
import { useFrontendConfig } from "@/hooks/use-frontend-config";
import { queryClient } from "@/lib/queryClient";
import { StopCircle, AlertTriangle, Info, Lightbulb, CheckCircle2, Angry } from "lucide-react";
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";

const DEFAULT_DETECTION_INTERVAL_MS = 5000;
const DEFAULT_LOW_CONFIDENCE_NEUTRAL_THRESHOLD = 0.4;
const CALM_CONFIDENCE_THRESHOLD = 0.7;

const EMOTION_TABS = ["Happy", "Sad", "Angry", "Fearful", "Disgust", "Surprised", "Neutral", "Calm"] as const;

const EMOTION_RECOMMENDATIONS: Record<(typeof EMOTION_TABS)[number], string[]> = {
  Happy: [
    "Match their positive energy and keep the tone upbeat.",
    "Confirm the resolution and ask if anything else is needed.",
    "Log the interaction as a positive touchpoint for follow-up.",
  ],
  Sad: [
    "Lead with empathy — acknowledge the disappointment before offering a fix.",
    "Slow your pace and use a calm, reassuring tone.",
    "Give a clear, concrete next step or timeline to rebuild confidence.",
  ],
  Angry: [
    "Stay calm and let them finish speaking without interrupting.",
    "Apologize for the inconvenience and validate the concern directly.",
    "Offer a concrete resolution or escalation path immediately.",
    "If intensity stays high, loop in a supervisor per the alert protocol.",
  ],
  Fearful: [
    "Reassure them the issue is being taken seriously and is solvable.",
    "Explain each step in plain language to reduce uncertainty.",
    "Check in frequently to confirm they're following along.",
  ],
  Disgust: [
    "Acknowledge the issue directly — don't minimize it.",
    "Apologize sincerely and outline concrete corrective action.",
    "Follow up in writing so the resolution is documented.",
  ],
  Surprised: [
    "Pause and clarify exactly what caught them off guard.",
    "Correct any miscommunication calmly before moving forward.",
    "Reset expectations clearly to avoid repeat surprises.",
  ],
  Neutral: [
    "Keep a professional, friendly tone to build rapport.",
    "Proactively ask if there's anything else they need help with.",
    "Use the steady baseline to gather more context on their needs.",
  ],
  Calm: [
    "Match their relaxed pace — no need to rush the conversation.",
    "Confirm satisfaction and close the loop cleanly.",
    "Good moment to ask for feedback or a rating.",
  ],
};

const AUDIO_LABEL_TO_TAB: Record<string, (typeof EMOTION_TABS)[number]> = {
  Happy: "Happy",
  Sad: "Sad",
  Angry: "Angry",
  Fear: "Fearful",
  Disgust: "Disgust",
  Surprise: "Surprised",
  Neutral: "Neutral",
};

interface EmotionData {
  time: string;
  stress: number;
  dominantEmotion: string;
  confidence: number;
}

export function MonitoringSession() {
  const [, setLocation] = useLocation();
  const { data: profile } = useMyProfile();
  const { data: sessions } = useSessions(
    profile?.id ? { employeeId: profile.id, status: "active" } : undefined
  );
  const createSession = useCreateSession();
  const updateSession = useUpdateSession();
  const updateProfile = useUpdateProfile();
  const { data: frontendConfig } = useFrontendConfig();
  const { isConnected, sendJsonMessage, onMessage, offMessage, disconnect } = useWebSocket();

  const [isRecording, setIsRecording] = useState(false);
  const isEndingRef = useRef(false);
  const [emotionData, setEmotionData] = useState<EmotionData[]>([]);
  const [audioEmotion, setAudioEmotion] = useState("Neutral");
  const [audioConfidence, setAudioConfidence] = useState(0);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [mediaStream, setMediaStream] = useState<MediaStream | null>(null);
  const [analyserNode, setAnalyserNode] = useState<AnalyserNode | null>(null);
  const [selectedEmotionTab, setSelectedEmotionTab] = useState<(typeof EMOTION_TABS)[number]>("Neutral");

  const audioContextRef = useRef<AudioContext | null>(null);
  const audioProcessorRef = useRef<ScriptProcessorNode | null>(null);
  const frameIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const hasCreatedSession = useRef(false);
  const sendJsonRef = useRef(sendJsonMessage);
  // Accumulates raw audio chunks between detection-interval ticks so a full
  // continuous window is sent each time, instead of just whatever ~93ms
  // snippet happened to be captured most recently.
  const audioChunksRef = useRef<Float32Array[]>([]);
  const detectionIntervalMs =
    (frontendConfig as any)?.analysis_settings?.detection_interval_ms || DEFAULT_DETECTION_INTERVAL_MS;
  const lowConfidenceNeutralThreshold =
    (frontendConfig as any)?.analysis_settings?.min_display_confidence ||
    (frontendConfig as any)?.analysis_settings?.low_confidence_neutral_threshold ||
    DEFAULT_LOW_CONFIDENCE_NEUTRAL_THRESHOLD;


  // Keep sendJsonRef current without triggering re-renders
  useEffect(() => {
    sendJsonRef.current = sendJsonMessage;
  }, [sendJsonMessage]);

  const activeSession = sessions?.[0];

  // ── Session bootstrap ────────────────────────────────────────────────────
  useEffect(() => {
    if (!profile) return;
    if (isEndingRef.current) return;

    if (activeSession) {
      setIsRecording(true);
      hasCreatedSession.current = true;
      return;
    }

    if (hasCreatedSession.current || createSession.isPending) return;

    hasCreatedSession.current = true;
    createSession.mutate(
      { employeeId: profile.id, status: "active" },
      {
        onSuccess: () => {
          setIsRecording(true);
          if (profile?.id) {
            updateProfile.mutate({
              id: profile.id,
              isOnline: true,
              cameraEnabled: false,
              micEnabled: true,
            });
          }
        },
        onError: () => {
          hasCreatedSession.current = false;
        },
      }
    );
  }, [profile, activeSession]);

  // ── Media setup ──────────────────────────────────────────────────────────
  // NOTE: setupMedia does NOT depend on isConnected or sendJsonMessage
  // to avoid cascade re-renders. It uses sendJsonRef instead.
  const setupMedia = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, sampleRate: 44100 },
      });

      setMediaStream(stream);

      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      audioContextRef.current = new AudioCtx();
      const source = audioContextRef.current.createMediaStreamSource(stream);
      audioProcessorRef.current = audioContextRef.current.createScriptProcessor(4096, 1, 1);

      // Live waveform visualization — separate tap off the same source, doesn't
      // affect the chunk-accumulation/send pipeline below.
      const analyser = audioContextRef.current.createAnalyser();
      analyser.fftSize = 2048;
      source.connect(analyser);
      setAnalyserNode(analyser);

      audioProcessorRef.current.onaudioprocess = (event) => {
        try {
          // Copy out of inputBuffer's backing data — the browser may reuse/recycle
          // it after this callback returns, so a raw reference isn't safe to keep.
          const audioData = new Float32Array(event.inputBuffer.getChannelData(0));
          audioChunksRef.current.push(audioData);
        } catch (err) {
          // silently drop failed audio frames
        }
      };

      source.connect(audioProcessorRef.current);
      audioProcessorRef.current.connect(audioContextRef.current.destination);
    } catch (err: any) {
      console.error("Media setup failed:", err);
      setIsRecording(false);
    }
  }, []); // stable — no external deps

  useEffect(() => {
    if (!isRecording) {
      mediaStream?.getTracks().forEach((t) => t.stop());
      setMediaStream(null);
      setAnalyserNode(null);
      if (audioContextRef.current?.state !== "closed") {
        audioContextRef.current?.close();
        audioContextRef.current = null;
      }
      return;
    }
    setupMedia();
    return () => {
      mediaStream?.getTracks().forEach((t) => t.stop());
      setAnalyserNode(null);
      if (audioContextRef.current?.state !== "closed") {
        audioContextRef.current?.close();
      }
      if (frameIntervalRef.current) clearInterval(frameIntervalRef.current);
    };
  }, [isRecording]); // only depends on isRecording

  // ── Audio streaming ──────────────────────────────────────────────────────
  useEffect(() => {
    if (!isRecording || !isConnected || !profile) {
      if (frameIntervalRef.current) {
        clearInterval(frameIntervalRef.current);
        frameIntervalRef.current = null;
      }
      return;
    }

    frameIntervalRef.current = setInterval(() => {
      try {
        // Merge every audio chunk captured since the last tick into one
        // continuous buffer, then reset the accumulator for the next window.
        const chunks = audioChunksRef.current;
        audioChunksRef.current = [];
        if (chunks.length === 0) return;

        setIsAnalyzing(true);

        const totalLength = chunks.reduce((sum, c) => sum + c.length, 0);
        const merged = new Float32Array(totalLength);
        let offset = 0;
        for (const c of chunks) {
          merged.set(c, offset);
          offset += c.length;
        }
        const bytes = new Uint8Array(merged.buffer);
        // Encode in slices — String.fromCharCode.apply on the full array
        // can blow the call stack once this is several seconds of audio.
        let binary = "";
        const SLICE_SIZE = 0x8000;
        for (let i = 0; i < bytes.length; i += SLICE_SIZE) {
          binary += String.fromCharCode.apply(null, bytes.subarray(i, i + SLICE_SIZE) as any);
        }
        const base64Audio = btoa(binary);

        sendJsonRef.current({
          type: "emotion_data",
          audio: base64Audio,
        });
      } catch (err) {
        // silently drop failed frames
      }
    }, detectionIntervalMs);

    return () => {
      if (frameIntervalRef.current) {
        clearInterval(frameIntervalRef.current);
        frameIntervalRef.current = null;
      }
    };
  }, [isRecording, isConnected, profile, detectionIntervalMs]);

  // ── WebSocket messages ───────────────────────────────────────────────────
  useEffect(() => {
    if (!isConnected) return;

    onMessage((data: any) => {
      try {
        if (data.type === "emotion_result" && data.data) {
          // No video is captured, so the audio-derived reading is the
          // customer emotion signal (backend fuses to audio-only when
          // no video frame is present).
          const audio = data.data.audio || data.data.fused || {};

          const pickDominant = (emotions: Record<string, number>) => {
            if (!Object.keys(emotions).length) return { label: "Neutral", confidence: 0, rawConfidence: 0 };
            const d = Object.keys(emotions).reduce((a, b) =>
              emotions[a] > emotions[b] ? a : b
            );
            return {
              label: d[0].toUpperCase() + d.slice(1),
              confidence: Math.round((emotions[d] || 0) * 100),
              rawConfidence: emotions[d] || 0,
            };
          };

          const a = pickDominant(audio);
          const label = a.rawConfidence < lowConfidenceNeutralThreshold ? "Neutral" : a.label;

          setAudioEmotion(label);
          setAudioConfidence(a.confidence);
          setIsAnalyzing(false);

          const now = new Date();
          const timeStr = `${now.getHours()}:${now.getMinutes()}:${now.getSeconds()}`;
          const stress =
            (audio.angry || 0) * 100 +
            (audio.sad || 0) * 50 +
            (audio.fear || 0) * 75 +
            (audio.disgust || 0) * 25;

          setEmotionData((prev) => {
            const next = [
              ...prev,
              {
                time: timeStr,
                stress: Math.min(stress, 100),
                dominantEmotion: label,
                confidence: a.rawConfidence,
              },
            ];
            if (next.length > 20) next.shift();
            return next;
          });
        }
      } catch (err) {
        console.error("WS message handling error:", err);
      }
    });

    return () => offMessage();
  }, [isConnected, onMessage, offMessage]);

  // ── Recommendation tab follows the detected customer emotion ────────────
  useEffect(() => {
    const mapped = AUDIO_LABEL_TO_TAB[audioEmotion] || "Neutral";
    const tab = mapped === "Neutral" && audioConfidence / 100 >= CALM_CONFIDENCE_THRESHOLD ? "Calm" : mapped;
    setSelectedEmotionTab(tab);
  }, [audioEmotion, audioConfidence]);

  // ── End session ──────────────────────────────────────────────────────────
  const handleEndSession = async () => {
    if (isEndingRef.current) return;
    isEndingRef.current = true;

    // Stop everything first
    setIsRecording(false);
    disconnect(); // intentionally close WS — no reconnect

    try {
      if (activeSession) {
        try {
          await updateSession.mutateAsync({
            id: activeSession.id as string,
            status: "completed",
            endTime: new Date(),
          });
        } catch (err) {
          console.error("Failed to update session:", err);
        }
      }

      if (profile?.id) {
        try {
          await updateProfile.mutateAsync({
            id: profile.id,
            isOnline: false,
            cameraEnabled: false,
            micEnabled: false,
          });
        } catch (err) {
          console.error("Failed to update profile:", err);
        }
      }
    } finally {
      // Ensure both active and unfiltered session lists are refreshed before dashboard paint.
      await queryClient.invalidateQueries({ queryKey: ["/api/sessions"], refetchType: "all" });
      // Navigate away regardless of whether update calls failed.
      setLocation("/employee/dashboard");
    }
  };

  // ── Render ───────────────────────────────────────────────────────────────
  return (
    <DashboardLayout>
      <div className="w-full max-w-3xl mx-auto space-y-6">
        <div className="flex items-center justify-between bg-card p-4 rounded-2xl border border-border shadow-sm">
          <div className="flex items-center gap-3">
            <div className={`w-3 h-3 rounded-full ${isConnected ? 'bg-emerald-500 animate-pulse shadow-[0_0_8px_rgba(16,185,129,0.6)]' : 'bg-yellow-500'}`} />
            <h2 className="font-semibold text-lg">
              {isConnected ? "Live Analysis Active" : "Connecting..."}
            </h2>
          </div>
          <Button variant="destructive" onClick={handleEndSession}>
            <StopCircle className="w-4 h-4 mr-2" />
            End Session
          </Button>
        </div>

        {audioEmotion === "Angry" && (
          <div className="bg-destructive/10 border border-destructive/30 rounded-2xl p-4 flex items-center gap-3 text-destructive animate-pulse">
            <Angry className="w-6 h-6 flex-shrink-0" />
            <div>
              <p className="font-semibold text-sm">Customer appears angry</p>
              <p className="text-xs text-destructive/80">
                See the Recommended Response section below for suggested next steps.
              </p>
            </div>
          </div>
        )}

        <AudioWaveform isRecording={isRecording} analyser={analyserNode} />

        <Card className="glass-panel border-0">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-muted-foreground flex items-center gap-2">
              <Info className="w-4 h-4" />
              Current Status
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              <p className="text-sm"><strong>Customer emotion:</strong> {audioEmotion} ({audioConfidence}%)</p>
              <p className="text-xs text-muted-foreground">
                {isAnalyzing ? "Analyzing..." : "Latest analysis complete"}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card className="glass-panel border-0">
          <CardHeader>
            <CardTitle className="text-sm text-muted-foreground">Stress Level Timeline</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="h-48 w-full -ml-4">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={emotionData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.1)" vertical={false} />
                  <XAxis dataKey="time" hide />
                  <YAxis domain={[0, 100]} hide />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "hsl(var(--card))",
                      borderColor: "hsl(var(--border))",
                      borderRadius: "8px",
                    }}
                    itemStyle={{ color: "hsl(var(--primary))" }}
                  />
                  <Line
                    type="monotone"
                    dataKey="stress"
                    stroke="hsl(var(--primary))"
                    strokeWidth={3}
                    dot={false}
                    activeDot={{ r: 6, fill: "hsl(var(--primary))" }}
                    animationDuration={300}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card className="glass-panel border-0">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-muted-foreground flex items-center gap-2">
              <Lightbulb className="w-4 h-4" />
              Recommended Response
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Tabs value={selectedEmotionTab} onValueChange={(v) => setSelectedEmotionTab(v as (typeof EMOTION_TABS)[number])}>
              <TabsList className="flex flex-wrap h-auto gap-1 bg-transparent p-0 justify-start">
                {EMOTION_TABS.map((emotion) => (
                  <TabsTrigger key={emotion} value={emotion} className="text-xs">
                    {emotion}
                  </TabsTrigger>
                ))}
              </TabsList>
              {EMOTION_TABS.map((emotion) => (
                <TabsContent key={emotion} value={emotion}>
                  <ul className="space-y-2 mt-1">
                    {EMOTION_RECOMMENDATIONS[emotion].map((step, i) => (
                      <li key={i} className="flex items-start gap-2 text-sm">
                        <CheckCircle2 className="w-4 h-4 text-primary flex-shrink-0 mt-0.5" />
                        <span>{step}</span>
                      </li>
                    ))}
                  </ul>
                </TabsContent>
              ))}
            </Tabs>
            <p className="text-xs text-muted-foreground mt-3 flex items-center gap-1">
              <Info className="w-3 h-3" />
              {selectedEmotionTab === (AUDIO_LABEL_TO_TAB[audioEmotion] || "Neutral") ||
              (selectedEmotionTab === "Calm" && audioEmotion === "Neutral")
                ? "Auto-selected from the customer's currently detected emotion."
                : "Browsing manually — select another tab to preview its steps."}
            </p>
          </CardContent>
        </Card>

        <div className="bg-primary/10 border border-primary/20 rounded-xl p-4 flex gap-3 text-sm text-primary">
          <AlertTriangle className="w-5 h-5 flex-shrink-0" />
          <p>Data is encrypted end-to-end. Your supervisor will only receive generalized wellness alerts, not raw audio recordings.</p>
        </div>
      </div>
    </DashboardLayout>
  );
}