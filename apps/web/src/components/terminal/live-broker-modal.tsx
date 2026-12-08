"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, KeyRound, Lock, ShieldCheck, Unlock, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  type BrokerStatus,
  engineApi,
  type TradingControls,
} from "@/lib/api/engine";

interface LiveBrokerModalProps {
  open: boolean;
  onClose: () => void;
  brokerStatus: BrokerStatus | null;
  controls: TradingControls | null;
  onUpdated: (autoEnableLive?: boolean) => Promise<void> | void;
}

export function LiveBrokerModal({
  open,
  onClose,
  brokerStatus,
  controls,
  onUpdated,
}: LiveBrokerModalProps) {
  const [provider, setProvider] = useState<"dhan" | "upstox" | "alpaca">("dhan");
  const [dhanClientId, setDhanClientId] = useState("");
  const [dhanAccessToken, setDhanAccessToken] = useState("");
  const [upstoxAccessToken, setUpstoxAccessToken] = useState("");
  const [alpacaApiKey, setAlpacaApiKey] = useState("");
  const [alpacaApiSecret, setAlpacaApiSecret] = useState("");
  const [alpacaBaseUrl, setAlpacaBaseUrl] = useState("https://paper-api.alpaca.markets");

  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  if (!open) return null;

  const serverLiveEnabled = Boolean(brokerStatus?.live_trading_enabled);
  const brokerConnected = Boolean(brokerStatus?.connected);
  const accountUnlocked = Boolean(
    controls?.live_trading_unlocked && !controls?.paper_mode_only
  );
  const readyForLive = serverLiveEnabled && brokerConnected && accountUnlocked;

  const handleConnect = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const payload: {
        provider: "dhan" | "upstox" | "alpaca";
        dhan_client_id?: string;
        dhan_access_token?: string;
        upstox_access_token?: string;
        alpaca_api_key?: string;
        alpaca_api_secret?: string;
        alpaca_base_url?: string;
      } = { provider };

      if (provider === "dhan") {
        payload.dhan_client_id = dhanClientId.trim();
        payload.dhan_access_token = dhanAccessToken.trim();
      } else if (provider === "upstox") {
        payload.upstox_access_token = upstoxAccessToken.trim();
      } else {
        payload.alpaca_api_key = alpacaApiKey.trim();
        payload.alpaca_api_secret = alpacaApiSecret.trim();
        payload.alpaca_base_url = alpacaBaseUrl;
      }

      const status = await engineApi.connectBroker(payload);
      setSuccessMsg(
        `${status.provider.toUpperCase()} verified! Available Balance: ${
          status.available_balance !== null
            ? `${status.currency} ${status.available_balance.toLocaleString()}`
            : "Connected"
        }`
      );
      setDhanAccessToken("");
      setUpstoxAccessToken("");
      setAlpacaApiSecret("");
      await onUpdated(false);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to verify broker credentials");
    } finally {
      setBusy(false);
    }
  };

  const handleDisconnect = async () => {
    setBusy(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await engineApi.disconnectBroker();
      setSuccessMsg("Broker disconnected and account safely locked back to Paper Mode.");
      await onUpdated(false);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to disconnect broker");
    } finally {
      setBusy(false);
    }
  };

  const handleToggleUnlock = async (unlock: boolean) => {
    setBusy(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await engineApi.unlockLiveMode(unlock);
      setSuccessMsg(
        unlock
          ? "Live Order Execution unlocked! Order Ticket switched to Real Broker (Live)."
          : "Account locked back to Paper Simulation Mode."
      );
      await onUpdated(unlock);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to toggle live mode");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="live-broker-modal-title"
    >
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--card)] p-5 shadow-2xl">
        <div className="flex items-center justify-between border-b border-[var(--border)] pb-3">
          <div className="flex items-center gap-2">
            <KeyRound className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
            <div>
              <h2 id="live-broker-modal-title" className="text-base font-bold">
                Real Broker Gateway &amp; Live Order Setup
              </h2>
              <p className="text-[11px] text-[var(--muted-foreground)]">
                Connect DhanHQ, Upstox, or Alpaca to review &amp; execute real BUY/SELL orders with Risk Engine &amp; HMAC approval.
              </p>
            </div>
          </div>
          <Button size="sm" variant="outline" onClick={onClose}>
            <X className="h-3.5 w-3.5" /> Close
          </Button>
        </div>

        <div className="mt-4 space-y-4 text-xs">
          {/* Overall Status Banner */}
          <div
            className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3 ${
              readyForLive
                ? "border-red-500/40 bg-red-500/10"
                : "border-[var(--border)] bg-[var(--surface-alt)]"
            }`}
          >
            <div className="flex items-center gap-2">
              {readyForLive ? (
                <AlertTriangle className="h-4 w-4 text-red-600 dark:text-red-400" />
              ) : (
                <ShieldCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              )}
              <div>
                <div className="font-semibold">
                  {readyForLive
                    ? "REAL MONEY LIVE EXECUTION ARMED"
                    : "Paper Simulation Safe Mode Active"}
                </div>
                <div className="text-[11px] text-[var(--muted-foreground)]">
                  {brokerConnected
                    ? `Connected: ${brokerStatus?.provider.toUpperCase()} (${brokerStatus?.masked_account || "verified"}) · Live Balance: ${
                        brokerStatus?.available_balance !== null &&
                        brokerStatus?.available_balance !== undefined
                          ? `${brokerStatus.currency} ${brokerStatus.available_balance.toLocaleString()}`
                          : "—"
                      }`
                    : "No real broker connected yet in this session."}
                </div>
              </div>
            </div>
            <Badge variant={readyForLive ? "danger" : brokerConnected ? "warning" : "neutral"}>
              {readyForLive ? "LIVE READY" : brokerConnected ? "CONNECTED (LOCKED)" : "PAPER ONLY"}
            </Badge>
          </div>

          {errorMsg && (
            <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-red-700 dark:text-red-300">
              {errorMsg}
            </div>
          )}
          {successMsg && (
            <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-emerald-800 dark:text-emerald-300">
              {successMsg}
            </div>
          )}

          {/* Step 1: Server Safety Env Lock */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold">Step 1 · Server Safety Lock (.env)</span>
              <Badge variant={serverLiveEnabled ? "default" : "warning"}>
                {serverLiveEnabled ? "LIVE_TRADING_ENABLED=true" : "LOCKED (false)"}
              </Badge>
            </div>
            {!serverLiveEnabled ? (
              <p className="mt-1.5 text-[11px] leading-relaxed text-[var(--muted-foreground)]">
                Safety ke liye real trading server-side default locked hoti hai. Live orders bhejne se pehle{" "}
                <code className="rounded bg-[var(--muted)] px-1 py-0.5 font-mono">services/engine/.env</code> me{" "}
                <code className="rounded bg-[var(--muted)] px-1 py-0.5 font-mono">LIVE_TRADING_ENABLED=true</code> add karein aur engine restart karein.{" "}
                <em>(Tip: Aap abhi Step 2 me apna broker connect karke live balance test kar sakte hain!)</em>
              </p>
            ) : (
              <p className="mt-1 text-[11px] text-emerald-700 dark:text-emerald-400">
                Server live-trading flag enabled hai. Ab broker connect aur unlock karke order bhej sakte hain.
              </p>
            )}
          </div>

          {/* Step 2: Broker Credentials Form */}
          <form
            onSubmit={handleConnect}
            className="space-y-3 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold">Step 2 · Connect Real Broker Account</span>
              {brokerConnected && (
                <Button
                  type="button"
                  size="sm"
                  variant="destructive"
                  disabled={busy}
                  onClick={handleDisconnect}
                >
                  Disconnect Broker
                </Button>
              )}
            </div>

            <div className="grid grid-cols-3 gap-2">
              {[
                { id: "dhan" as const, label: "DhanHQ v2 (India)" },
                { id: "upstox" as const, label: "Upstox v2 (India)" },
                { id: "alpaca" as const, label: "Alpaca v2 (US)" },
              ].map((b) => (
                <button
                  key={b.id}
                  type="button"
                  onClick={() => setProvider(b.id)}
                  className={`rounded-md border px-2.5 py-2 text-[11px] font-semibold transition ${
                    provider === b.id
                      ? "border-emerald-600 bg-emerald-600 text-white"
                      : "border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] hover:border-emerald-600/60"
                  }`}
                >
                  {b.label}
                </button>
              ))}
            </div>

            {provider === "dhan" && (
              <div className="grid gap-2 sm:grid-cols-2">
                <div className="space-y-1">
                  <label className="text-[11px] text-[var(--muted-foreground)]">Dhan Client ID</label>
                  <input
                    type="text"
                    required
                    value={dhanClientId}
                    onChange={(e) => setDhanClientId(e.target.value)}
                    placeholder="e.g. 1100123456"
                    className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 font-mono text-xs"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[11px] text-[var(--muted-foreground)]">Dhan Access Token (JWT)</label>
                  <input
                    type="password"
                    required
                    value={dhanAccessToken}
                    onChange={(e) => setDhanAccessToken(e.target.value)}
                    placeholder="Paste Dhan v2 access token"
                    className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 font-mono text-xs"
                  />
                </div>
              </div>
            )}

            {provider === "upstox" && (
              <div className="space-y-1">
                <label className="text-[11px] text-[var(--muted-foreground)]">Upstox v2 Access Token (Bearer)</label>
                <input
                  type="password"
                  required
                  value={upstoxAccessToken}
                  onChange={(e) => setUpstoxAccessToken(e.target.value)}
                  placeholder="Paste Upstox OAuth access token"
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 font-mono text-xs"
                />
              </div>
            )}

            {provider === "alpaca" && (
              <div className="space-y-2">
                <div className="grid gap-2 sm:grid-cols-2">
                  <div className="space-y-1">
                    <label className="text-[11px] text-[var(--muted-foreground)]">Alpaca API Key ID</label>
                    <input
                      type="text"
                      required
                      value={alpacaApiKey}
                      onChange={(e) => setAlpacaApiKey(e.target.value)}
                      placeholder="PK... or AK..."
                      className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 font-mono text-xs"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[11px] text-[var(--muted-foreground)]">Alpaca API Secret</label>
                    <input
                      type="password"
                      required
                      value={alpacaApiSecret}
                      onChange={(e) => setAlpacaApiSecret(e.target.value)}
                      placeholder="Paste Alpaca secret key"
                      className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 font-mono text-xs"
                    />
                  </div>
                </div>
                <div className="space-y-1">
                  <label className="text-[11px] text-[var(--muted-foreground)]">Alpaca Endpoint</label>
                  <select
                    value={alpacaBaseUrl}
                    onChange={(e) => setAlpacaBaseUrl(e.target.value)}
                    className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 text-xs"
                  >
                    <option value="https://paper-api.alpaca.markets">
                      Alpaca Paper API (https://paper-api.alpaca.markets) — Safe Test
                    </option>
                    <option value="https://api.alpaca.markets">
                      Alpaca Live Real-Money API (https://api.alpaca.markets)
                    </option>
                  </select>
                </div>
              </div>
            )}

            <div className="flex items-center justify-between gap-2 pt-1">
              <span className="text-[10px] text-[var(--muted-foreground)]">
                Credentials stay only in engine runtime memory (never saved to disk or logged).
              </span>
              <Button type="submit" size="sm" disabled={busy}>
                {busy ? "Verifying..." : "Verify & Connect Broker"}
              </Button>
            </div>
          </form>

          {/* Step 3: Unlock Live Execution Gate */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="font-semibold">Step 3 · Unlock Live Order Ticket Gate</div>
                <p className="mt-0.5 text-[11px] text-[var(--muted-foreground)]">
                  Every real BUY/SELL order still passes Risk Engine checks + fresh HMAC per-order approval before reaching your broker.
                </p>
              </div>
              {accountUnlocked ? (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => handleToggleUnlock(false)}
                >
                  <Lock className="h-3.5 w-3.5" /> Lock Back to Paper
                </Button>
              ) : (
                <Button
                  size="sm"
                  variant="destructive"
                  disabled={busy || !serverLiveEnabled || !brokerConnected}
                  onClick={() => handleToggleUnlock(true)}
                >
                  <Unlock className="h-3.5 w-3.5" /> Unlock Live Mode
                </Button>
              )}
            </div>
            {(!serverLiveEnabled || !brokerConnected) && !accountUnlocked && (
              <p className="mt-2 flex items-center gap-1 text-[10px] text-amber-700 dark:text-amber-300">
                <CheckCircle2 className="h-3 w-3 shrink-0" />
                Complete Step 1 (.env LIVE_TRADING_ENABLED=true) and Step 2 (Connect Broker) to enable Unlock.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
