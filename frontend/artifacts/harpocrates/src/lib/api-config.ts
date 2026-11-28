import { setBaseUrl } from "@workspace/api-client-react";

/**
 * Returns the backend API base URL from Vite environment variables.
 * When deployed (e.g. frontend on Vercel and backend on Render), set
 * VITE_API_BASE_URL (or VITE_API_URL) to your Render backend URL,
 * e.g. "https://harpocrates-backend.onrender.com".
 *
 * In local development or when using a same-domain reverse proxy, leave it
 * empty to let requests hit relative paths (e.g. "/api/..."), which Vite proxies
 * to http://localhost:8000.
 */
export function getApiBaseUrl(): string {
  const envUrl = (
    import.meta.env.VITE_API_BASE_URL ??
    import.meta.env.VITE_API_URL ??
    ""
  ).trim();
  return envUrl.replace(/\/+$/, "");
}

/**
 * Prepend the configured API base URL to a relative endpoint.
 *
 * Example:
 *   apiUrl("/api/stego/analyze")
 *   -> "https://harpocrates-backend.onrender.com/api/stego/analyze" (if base is set)
 *   -> "/api/stego/analyze" (if base is empty)
 */
export function apiUrl(path: string): string {
  const base = getApiBaseUrl();
  if (!base) return path;
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${base}${normalizedPath}`;
}

/**
 * Initialize API clients with the base URL.
 * Automatically configures the Orval-generated `@workspace/api-client-react` client.
 */
export function initApiClient(): void {
  const base = getApiBaseUrl();
  if (base) {
    setBaseUrl(base);
  }
}
