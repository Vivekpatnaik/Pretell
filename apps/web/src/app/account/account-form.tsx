"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, LogOut, Save, UserCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { createClient } from "@/lib/supabase/client";

type BaseCurrency = "INR" | "USD" | "EUR" | "GBP";

interface AccountFormProps {
  userId: string;
  email: string;
  initialDisplayName: string;
  initialBaseCurrency: BaseCurrency;
}

export function AccountForm({
  userId,
  email,
  initialDisplayName,
  initialBaseCurrency,
}: AccountFormProps) {
  const [displayName, setDisplayName] = useState(initialDisplayName);
  const [baseCurrency, setBaseCurrency] = useState<BaseCurrency>(initialBaseCurrency);
  const [saving, setSaving] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  useEffect(() => {
    setDisplayName(initialDisplayName);
    setBaseCurrency(initialBaseCurrency);
  }, [initialDisplayName, initialBaseCurrency]);

  const handleSave = useCallback(
    async (e: React.FormEvent) => {
      e.preventDefault();
      setSaving(true);
      setStatusMessage(null);

      try {
        const supabase = createClient();
        const { error } = await supabase.from("profiles").upsert({
          id: userId,
          display_name: displayName.trim() || null,
          base_currency: baseCurrency,
          updated_at: new Date().toISOString(),
        });

        if (error) {
          throw error;
        }

        setStatusMessage({ type: "success", text: "Profile updated." });
      } catch (err) {
        setStatusMessage({
          type: "error",
          text: err instanceof Error ? err.message : "Failed to update profile.",
        });
      } finally {
        setSaving(false);
      }
    },
    [userId, displayName, baseCurrency]
  );

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--background)] px-4 py-12">
      <div className="w-full max-w-lg space-y-4">
        <div className="flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Terminal
          </Link>

          <form action="/auth/signout" method="post">
            <Button type="submit" size="sm" variant="outline" className="gap-1.5">
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </Button>
          </form>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-emerald-600" />
              Account &amp; Profile
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {statusMessage && (
              <div
                className={
                  statusMessage.type === "success"
                    ? "rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-900"
                    : "rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800"
                }
              >
                {statusMessage.text}
              </div>
            )}

            <form onSubmit={handleSave} className="space-y-3">
              <div className="space-y-1">
                <label
                  htmlFor="account-email"
                  className="block text-xs font-medium text-[var(--muted-foreground)]"
                >
                  Email
                </label>
                <input
                  id="account-email"
                  type="email"
                  value={email}
                  disabled
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--muted)] px-3 py-2 text-sm text-[var(--muted-foreground)]"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="display-name"
                  className="block text-xs font-medium text-[var(--foreground)]"
                >
                  Display Name
                </label>
                <input
                  id="display-name"
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Desk Trader"
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-3 py-2 text-sm text-[var(--foreground)] outline-none focus:border-emerald-600 focus:ring-1 focus:ring-emerald-600"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="base-currency"
                  className="block text-xs font-medium text-[var(--foreground)]"
                >
                  Base Currency
                </label>
                <select
                  id="base-currency"
                  value={baseCurrency}
                  onChange={(e) => setBaseCurrency(e.target.value as BaseCurrency)}
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-3 py-2 text-sm text-[var(--foreground)] outline-none focus:border-emerald-600 focus:ring-1 focus:ring-emerald-600"
                >
                  <option value="INR">INR (Indian Rupee)</option>
                  <option value="USD">USD (US Dollar)</option>
                  <option value="EUR">EUR (Euro)</option>
                  <option value="GBP">GBP (British Pound)</option>
                </select>
              </div>

              <Button type="submit" disabled={saving} className="w-full gap-1.5">
                <Save className="h-3.5 w-3.5" />
                {saving ? "Saving..." : "Save Profile"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </main>
  );
}
