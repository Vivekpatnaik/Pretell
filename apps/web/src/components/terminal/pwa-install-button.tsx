"use client";

import { useEffect, useState } from "react";
import { Check, Download, X } from "lucide-react";

import { Button } from "@/components/ui/button";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
}

export function PwaInstallButton() {
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [isInstalled, setIsInstalled] = useState(false);
  const [showHelp, setShowHelp] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;

    const standalone =
      window.matchMedia?.("(display-mode: standalone)").matches ||
      (window.navigator as unknown as { standalone?: boolean }).standalone === true;
    if (standalone) {
      setIsInstalled(true);
    }

    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {
        // ignore SW registration failure on insecure HTTP LAN origins
      });
    }

    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
    };
    const onInstalled = () => {
      setIsInstalled(true);
      setDeferredPrompt(null);
      setShowHelp(false);
    };

    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  if (isInstalled) {
    return (
      <span className="hidden items-center gap-1 rounded border border-emerald-600/30 bg-emerald-500/10 px-2 py-1 text-[10px] font-semibold text-emerald-700 dark:text-emerald-300 sm:inline-flex">
        <Check className="h-3 w-3" />
        App Installed
      </span>
    );
  }

  const handleInstallClick = async () => {
    if (deferredPrompt) {
      await deferredPrompt.prompt();
      const choice = await deferredPrompt.userChoice;
      if (choice.outcome === "accepted") {
        setIsInstalled(true);
      }
      setDeferredPrompt(null);
      return;
    }
    setShowHelp((prev) => !prev);
  };

  return (
    <div className="relative">
      <Button
        size="sm"
        variant={deferredPrompt ? "default" : "outline"}
        onClick={() => void handleInstallClick()}
        className="gap-1.5 border-emerald-600/40"
        title="Install Pretell App directly from Chrome / Edge"
      >
        <Download className="h-3.5 w-3.5" />
        <span>{deferredPrompt ? "Install App" : "Install App"}</span>
      </Button>

      {showHelp && (
        <div className="absolute right-0 z-50 mt-2 w-80 rounded-xl border border-[var(--border)] bg-[var(--card)] p-3 text-xs shadow-xl">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="font-bold text-[var(--foreground)]">Chrome se 1-Click Install Kaise Karein</span>
            <button
              type="button"
              onClick={() => setShowHelp(false)}
              className="rounded p-0.5 text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="space-y-1.5 text-[11px] text-[var(--muted-foreground)]">
            <p>
              <strong className="text-[var(--foreground)]">1. Desktop Chrome / Edge:</strong>{" "}
              Address bar me right side <strong className="text-[var(--foreground)]">Install icon</strong> par click karein, ya{" "}
              <strong className="text-[var(--foreground)]">⋮ Menu → Cast, save, and share → Install page as app</strong> chunein (HTTP LAN &amp; localhost dono par kaam karta hai).
            </p>
            <p>
              <strong className="text-[var(--foreground)]">2. Mobile Android / iOS:</strong>{" "}
              Chrome/Safari me <strong className="text-[var(--foreground)]">⋮ Menu / Share → Add to Home screen</strong> tap karein — ya <code className="rounded bg-[var(--surface-alt)] px-1">https://</code> / <code className="rounded bg-[var(--surface-alt)] px-1">localhost:3000</code> par direct 1-click popup aata hai.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

