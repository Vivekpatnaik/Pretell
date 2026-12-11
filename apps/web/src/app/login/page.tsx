import { Lock, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getSupabaseEnv } from "@/lib/supabase/env";
import { login, signup } from "./actions";

const ERROR_MESSAGES: Record<string, string> = {
  missing_config:
    "Supabase environment variables are not configured yet. Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY (or NEXT_PUBLIC_SUPABASE_ANON_KEY) in apps/web/.env.local.",
  invalid_or_expired_link:
    "That confirmation link is invalid or has expired. Please sign in or request a new link.",
  oauth_callback_failed:
    "Could not complete authentication callback. Please try signing in again.",
};

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; message?: string; next?: string }>;
}) {
  const params = await searchParams;
  const isConfigured = Boolean(getSupabaseEnv());
  const nextPath =
    params.next && params.next.startsWith("/") && !params.next.startsWith("//")
      ? params.next
      : "/";

  const errorText = params.error
    ? ERROR_MESSAGES[params.error] ?? params.error
    : null;

  const infoText =
    params.message === "check_email"
      ? "Account created. Check your email for the confirmation link before signing in."
      : null;

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--background)] px-4 py-12">
      <div className="w-full max-w-md space-y-4">
        <div className="flex flex-col items-center space-y-2 text-center">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-emerald-600" />
            <h1 className="text-xl font-bold tracking-tight text-[var(--foreground)]">
              Pretell Terminal
            </h1>
          </div>
          <p className="text-xs text-[var(--muted-foreground)]">
            Sign in to access your protected trading workspace and risk controls.
          </p>
          <div className="flex items-center gap-2">
            <Badge variant="default">PAPER MODE DEFAULT</Badge>
            <Badge variant="warning" className="gap-1">
              <Lock className="h-3 w-3" />
              PROTECTED
            </Badge>
          </div>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Authentication</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {!isConfigured && !errorText && (
              <div className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                {ERROR_MESSAGES.missing_config}
              </div>
            )}

            {errorText && (
              <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800">
                {errorText}
              </div>
            )}

            {infoText && (
              <div className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
                {infoText}
              </div>
            )}

            <form className="space-y-3">
              <input type="hidden" name="next" value={nextPath} />

              <div className="space-y-1">
                <label
                  htmlFor="email"
                  className="block text-xs font-medium text-[var(--foreground)]"
                >
                  Email
                </label>
                <input
                  id="email"
                  name="email"
                  type="email"
                  required
                  autoComplete="email"
                  placeholder="trader@example.com"
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-3 py-2 text-sm text-[var(--foreground)] outline-none focus:border-emerald-600 focus:ring-1 focus:ring-emerald-600"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="password"
                  className="block text-xs font-medium text-[var(--foreground)]"
                >
                  Password
                </label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  required
                  minLength={6}
                  autoComplete="current-password"
                  placeholder="••••••••"
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-3 py-2 text-sm text-[var(--foreground)] outline-none focus:border-emerald-600 focus:ring-1 focus:ring-emerald-600"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="display_name"
                  className="block text-xs font-medium text-[var(--muted-foreground)]"
                >
                  Display Name (optional, for new accounts)
                </label>
                <input
                  id="display_name"
                  name="display_name"
                  type="text"
                  autoComplete="name"
                  placeholder="Desk Trader"
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-3 py-2 text-sm text-[var(--foreground)] outline-none focus:border-emerald-600 focus:ring-1 focus:ring-emerald-600"
                />
              </div>

              <div className="flex gap-2 pt-2">
                <Button formAction={login} type="submit" className="flex-1">
                  Sign in
                </Button>
                <Button
                  formAction={signup}
                  type="submit"
                  variant="outline"
                  className="flex-1"
                >
                  Create account
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      </div>
    </main>
  );
}
