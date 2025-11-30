import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { ApiError } from "@/api/client";
import { AuthProvider } from "@/auth/AuthContext";
import { App } from "@/App";
import { initTheme } from "@/ui/theme";
import { ToastProvider, useToast } from "@/ui/Toast";

import "reactflow/dist/style.css";
import "@/styles/tokens.css";
import "@/styles.css";

// apply the persisted theme before first paint to avoid a flash of the wrong one
initTheme();

// A single QueryClient whose cache-level error handler turns any unhandled API
// error envelope into a toast (401s stay quiet; the router handles them).
function Root() {
  const toast = useToast();
  const client = new QueryClient({
    queryCache: new QueryCache({
      onError: (err) => {
        if (err instanceof ApiError && err.status === 401) return;
        toast.push(err instanceof Error ? err.message : "Something went wrong");
      },
    }),
    defaultOptions: {
      queries: { retry: 1, staleTime: 5_000, refetchOnWindowFocus: false },
    },
  });
  return (
    <QueryClientProvider client={client}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </QueryClientProvider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <Root />
      </ToastProvider>
    </BrowserRouter>
  </StrictMode>,
);
