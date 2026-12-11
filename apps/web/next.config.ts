import type { NextConfig } from "next";

const isDesktop = process.env.PRETELL_DESKTOP === "1";
const engineOrigin = process.env.NEXT_PUBLIC_ENGINE_API_URL || "http://127.0.0.1:8000";
const engineWsOrigin = engineOrigin.replace(/^http/i, "ws");
const supabaseOrigin = process.env.NEXT_PUBLIC_SUPABASE_URL || "";
const supabaseWsOrigin = supabaseOrigin ? supabaseOrigin.replace(/^http/i, "ws") : "";

const contentSecurityPolicy = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline' 'unsafe-eval'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  `connect-src 'self' ${engineOrigin} ${engineWsOrigin} ${supabaseOrigin} ${supabaseWsOrigin} https://*.supabase.co wss://*.supabase.co http://127.0.0.1:8000 http://localhost:8000 ws://127.0.0.1:8000 ws://localhost:8000 ws:`,
  "frame-ancestors 'none'",
  "object-src 'none'",
  "worker-src 'self'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  ...(isDesktop
    ? {
        output: "export" as const,
        images: { unoptimized: true },
      }
    : {
        async rewrites() {
          return [
            {
              source: "/engine-api/:path*",
              destination: `${engineOrigin}/:path*`,
            },
          ];
        },
        async headers() {
          return [
            {
              source: "/(.*)",
              headers: [
                { key: "Content-Security-Policy", value: contentSecurityPolicy },
                { key: "X-Frame-Options", value: "DENY" },
                { key: "X-Content-Type-Options", value: "nosniff" },
                { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
                {
                  key: "Permissions-Policy",
                  value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
                },
                { key: "X-XSS-Protection", value: "1; mode=block" },
                { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
              ],
            },
          ];
        },
      }),
};

export default nextConfig;
