import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { getSupabaseEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";
import { AccountForm } from "./account-form";

export default async function AccountPage() {
  await cookies();
  if (!getSupabaseEnv()) {
    redirect("/login?error=missing_config");
  }

  const supabase = await createClient();
  const { data: claimsData } = await supabase.auth.getClaims();
  const claims = claimsData?.claims;

  if (!claims?.sub) {
    redirect("/login?next=/account");
  }

  const { data: profile } = await supabase
    .from("profiles")
    .select("display_name, base_currency")
    .eq("id", claims.sub)
    .maybeSingle();

  const baseCurrency =
    profile?.base_currency === "USD" ||
    profile?.base_currency === "EUR" ||
    profile?.base_currency === "GBP" ||
    profile?.base_currency === "INR"
      ? profile.base_currency
      : "INR";

  return (
    <AccountForm
      userId={claims.sub}
      email={typeof claims.email === "string" ? claims.email : ""}
      initialDisplayName={profile?.display_name ?? ""}
      initialBaseCurrency={baseCurrency}
    />
  );
}
