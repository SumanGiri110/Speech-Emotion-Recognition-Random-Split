import { useEffect, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useLocation } from "wouter";
import { User, AuthResponse } from "../types/auth"; // Import new types

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;

async function fetchUser(): Promise<User | null> {
  const token = localStorage.getItem("jwt_token");
  if (!token) {
    return null;
  }

  const response = await fetch(`${BACKEND_URL}/api/user/me`, { // Assuming a /api/user/me endpoint
    headers: {
      "Authorization": `Bearer ${token}`,
    },
  });

  if (response.status === 401) {
    localStorage.removeItem("jwt_token");
    return null;
  }

  if (!response.ok) {
    throw new Error(`${response.status}: ${response.statusText}`);
  }

  return response.json();
}

async function exchangeCodeForToken(code: string, role: string, companyId?: string | null): Promise<AuthResponse> {
  const response = await fetch(`${BACKEND_URL}/api/auth/google/exchange`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ code, role, companyId: companyId ?? undefined }),
  });

  if (!response.ok) {
    const errorData = await response.json();
    console.error("Full error from backend:", errorData);
    throw new Error(errorData.detail || "Failed to exchange code for token");
  }

  const data: AuthResponse = await response.json();
  localStorage.setItem("jwt_token", data.token);
  return data;
}

async function logout(): Promise<void> {
  localStorage.removeItem("jwt_token");
  // Optionally, call a backend logout endpoint if needed for server-side session invalidation
  // await fetch(`${BACKEND_URL}/api/auth/logout`, { method: "POST" });
}

export function useAuth() {
  const queryClient = useQueryClient();
  const [location, setLocation] = useLocation();
  const hasTriggeredOAuthExchangeRef = useRef(false);

  const { data: user, isLoading, isError, error } = useQuery<User | null>({
    queryKey: ["current_user"],
    queryFn: fetchUser,
    retry: false,
    staleTime: 1000 * 60 * 5, // 5 minutes
  });

  const exchangeCodeMutation = useMutation({
    mutationFn: ({
      code,
      role,
      companyId,
    }: {
      code: string;
      role: string;
      companyId?: string | null;
    }) => exchangeCodeForToken(code, role, companyId),
    onSuccess: (data) => {
      queryClient.setQueryData(["current_user"], data.user);
      setLocation("/dashboard", { replace: true }); // Redirect to dashboard after successful login
    },
    onError: (err) => {
      console.error("OAuth exchange error:", err);
      // Handle error, e.g., redirect to login page with an error message
      setLocation("/login?error=oauth_failed", { replace: true });
    },
  });

  useEffect(() => {
    // NOTE: URLSearchParams decodes '+' as a space (application/x-www-form-urlencoded
    // semantics), which corrupts Google's OAuth `code` if it contains a literal '+'
    // that wasn't percent-encoded as %2B. Extract raw query params via regex + plain
    // percent-decoding instead, since an OAuth redirect's query string isn't a form body.
    const getRawQueryParam = (name: string): string | null => {
      const match = window.location.search.match(new RegExp(`[?&]${name}=([^&]*)`));
      return match ? decodeURIComponent(match[1]) : null;
    };
    const code = getRawQueryParam("code");
    const state = getRawQueryParam("state"); // state might contain role, e.g., "employee,some_other_state"

    // If we landed on the OAuth callback with a `code/state`, we must exchange it
    // even if a previous `jwt_token` is still present. Otherwise the app shows stale
    // profile data from the old token.
    if (code && state && !isLoading && !exchangeCodeMutation.isPending && !hasTriggeredOAuthExchangeRef.current) {
      const parts = state.split(',');
      const role = parts[0]; // role is first component
      const companyId = parts[1] || undefined; // optional second component
      if (role) {
        hasTriggeredOAuthExchangeRef.current = true;

        // Clear any previous auth/cache so the new token/profile is applied atomically.
        localStorage.removeItem("jwt_token");
        queryClient.clear();

        exchangeCodeMutation.mutate({ code, role, companyId });
        // Clear code and state from URL
        const newUrl = new URL(window.location.href);
        newUrl.searchParams.delete("code");
        newUrl.searchParams.delete("state");
        window.history.replaceState({}, document.title, newUrl.pathname);
      } else {
        console.error("Role not found in state parameter.");
        setLocation("/login?error=invalid_state", { replace: true });
      }
    }
  }, [location, isLoading, exchangeCodeMutation, setLocation, queryClient]);

  const logoutMutation = useMutation({
    mutationFn: logout,
    onSuccess: () => {
      // Drop cached data immediately so the next login never sees stale user info.
      queryClient.clear();
      queryClient.setQueryData(["current_user"], null);
      setLocation("/login", { replace: true });
    },
  });

  return {
    user,
    isLoading: isLoading || exchangeCodeMutation.isPending,
    isAuthenticated: !!user,
    logout: logoutMutation.mutate,
    isLoggingOut: logoutMutation.isPending,
    authError: isError ? error : null,
  };
}
