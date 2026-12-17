
import { NextRequest, NextResponse } from "next/server";
import { getSupabaseEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

export const runtime = "nodejs";
export const maxDuration = 60;

const ENGINE_BASE_URL = (
  process.env.ENGINE_API_URL ||
  process.env.NEXT_PUBLIC_ENGINE_API_URL ||
  (process.env.VERCEL ? "https://pretell-engine.onrender.com" : "http://127.0.0.1:8000")
).replace(/\/+$/, "");

type Context = {
  params: Promise<{ path: string[] }>;
};

async function proxy(request: NextRequest, context: Context) {
  try {
    const { path } = await context.params;

    const target =
      `${ENGINE_BASE_URL}/${path.join("/")}${request.nextUrl.search}`;

    const headers = new Headers(request.headers);
    headers.delete("host");
    headers.delete("connection");
    headers.delete("content-length");

    // Verify Supabase session (when configured) and attach server-side ENGINE_API_KEY
    const serverKey = (process.env.ENGINE_API_KEY || "").trim();
    if (serverKey && !headers.has("x-pretell-key") && !headers.has("authorization")) {
      if (getSupabaseEnv()) {
        const supabase = await createClient();
        const { data } = await supabase.auth.getClaims();
        if (!data?.claims) {
          return NextResponse.json(
            { detail: "Unauthorized: please sign in to access trading endpoints." },
            { status: 401 }
          );
        }
      }
      headers.set("x-pretell-key", serverKey);
    }

    const body =
      request.method === "GET" || request.method === "HEAD"
        ? undefined
        : await request.arrayBuffer();

    const response = await fetch(target, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
    });

    const responseHeaders = new Headers(response.headers);
    responseHeaders.delete("content-encoding");
    responseHeaders.delete("content-length");
    responseHeaders.delete("transfer-encoding");

    return new NextResponse(
      request.method === "HEAD" ? null : response.body,
      {
        status: response.status,
        headers: responseHeaders,
      }
    );
  } catch (error) {
    console.error("Pretell engine proxy error:", error);

    return NextResponse.json(
      { detail: "Engine backend connection failed." },
      { status: 502 }
    );
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
