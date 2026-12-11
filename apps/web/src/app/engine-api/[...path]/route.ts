
import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";

const ENGINE_BASE_URL = "https://pretell-engine.onrender.com";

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
