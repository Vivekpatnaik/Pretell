import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { TradingTerminal } from "@/components/terminal/trading-terminal";
import { getSupabaseEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

export default async function HomePage() {
  if (process.env.PRETELL_DESKTOP !== "1") {
    await cookies();
    if (!getSupabaseEnv()) {
      redirect("/login?error=missing_config");
    }

    const supabase = await createClient();
    const { data } = await supabase.auth.getClaims();
    if (!data?.claims) {
      redirect("/login");
    }
  }

  return <TradingTerminal />;
}
