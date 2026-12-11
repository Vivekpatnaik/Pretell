"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getSupabaseEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

function getSafeRedirectPath(nextValue: FormDataEntryValue | null): string {
  if (typeof nextValue !== "string") return "/";
  if (!nextValue.startsWith("/") || nextValue.startsWith("//")) return "/";
  return nextValue;
}

export async function login(formData: FormData) {
  if (!getSupabaseEnv()) {
    redirect("/login?error=missing_config");
  }

  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const next = getSafeRedirectPath(formData.get("next"));

  if (!email || !password) {
    redirect(`/login?error=${encodeURIComponent("Email and password are required.")}`);
  }

  const supabase = await createClient();
  const { error } = await supabase.auth.signInWithPassword({ email, password });

  if (error) {
    redirect(`/login?error=${encodeURIComponent(error.message)}`);
  }

  revalidatePath("/", "layout");
  redirect(next);
}

export async function signup(formData: FormData) {
  if (!getSupabaseEnv()) {
    redirect("/login?error=missing_config");
  }

  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const displayName = String(formData.get("display_name") ?? "").trim();
  const next = getSafeRedirectPath(formData.get("next"));

  if (!email || password.length < 6) {
    redirect(
      `/login?error=${encodeURIComponent("Provide a valid email and a password of at least 6 characters.")}`
    );
  }

  const supabase = await createClient();
  const { data, error } = await supabase.auth.signUp({
    email,
    password,
    options: displayName
      ? {
          data: {
            display_name: displayName,
          },
        }
      : undefined,
  });

  if (error) {
    redirect(`/login?error=${encodeURIComponent(error.message)}`);
  }

  if (!data.session) {
    redirect("/login?message=check_email");
  }

  revalidatePath("/", "layout");
  redirect(next);
}
