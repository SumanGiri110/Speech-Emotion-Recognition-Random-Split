import { useQuery } from "@tanstack/react-query";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;

export interface FrontendConfig {
  app_name: string;
  logo_url: string;
  theme_colors: {
    primary: string;
    secondary: string;
  };
  taglines: string[];
  feature_flags: {
    enable_dark_mode: boolean;
    enable_supervisor_dashboard: boolean;
  };
  dashboard_text: {
    welcome_admin: string;
    welcome_supervisor: string;
    welcome_employee: string;
  };
  branding_settings: {
    font_family: string;
    button_style: string;
  };
  analysis_settings?: {
    detection_interval_ms: number;
    low_confidence_neutral_threshold: number;
    min_display_confidence?: number;
  };
}

async function fetchFrontendConfig(): Promise<FrontendConfig> {
  const response = await fetch(`${BACKEND_URL}/api/config/frontend`);
  if (!response.ok) {
    throw new Error("Failed to fetch frontend configuration");
  }
  return response.json();
}

export function useFrontendConfig() {
  return useQuery<FrontendConfig>({
    queryKey: ["frontendConfig"],
    queryFn: fetchFrontendConfig,
    staleTime: Infinity, // Configuration is unlikely to change during session
  });
}