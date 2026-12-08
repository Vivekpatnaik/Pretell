"use client";

import { useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Bot,
  CheckCircle2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  UserCheck,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  engineApi,
  type GuidedAdvisorRecommendation,
  type GuidedAdvisorResponse,
  type PortfolioResponse,
  type ScannerOpportunity,
} from "@/lib/api/engine";

interface GuidedAdvisorPanelProps {
  portfolio: PortfolioResponse | null;
  defaultMarket?: string;
  onSelectOpportunity: (opp: ScannerOpportunity) => void;
}

const CAPITAL_PRESETS = [10000, 25000, 50000, 100000, 250000];
const CURRENCIES = ["INR", "USD", "EUR", "GBP", "AED"];

const MARKET_OPTIONS = [
  { id: "IN", title: "India Stocks (NSE / BSE)", desc: "INR equities, banking, IT, ETFs" },
  { id: "US", title: "US Stocks (NASDAQ / NYSE)", desc: "Apple, Nvidia, Meta, Microsoft ($ USD)" },
  { id: "CRYPTO", title: "Crypto (24/7)", desc: "Bitcoin, Ethereum, Solana (always open)" },
  { id: "ALL", title: "All Markets Worldwide", desc: "Best setups across IN, US & Crypto" },
];

const HORIZON_OPTIONS: Array<{
  id: "intraday" | "swing" | "long_term";
  title: string;
  desc: string;
}> = [
  { id: "swing", title: "Swing (5–15 Days)", desc: "Sabse balanced — kuch din se 2 hafte hold" },
  { id: "intraday", title: "Intraday (Same Day)", desc: "Aaj buy karke market close se pehle exit" },
  { id: "long_term", title: "Long-Term (1–6 Months)", desc: "Bade trend aur strong compounding stocks" },
];

const RISK_OPTIONS: Array<{
  id: "low" | "balanced" | "high";
  title: string;
  desc: string;
}> = [
  { id: "low", title: "Low Risk · Safety First (1%)", desc: "Chhota risk, capital safety sabse upar" },
  { id: "balanced", title: "Balanced · Moderate (1.5%)", desc: "Safe Stop-Loss aur accha Risk:Reward" },
  { id: "high", title: "Aggressive · High (2.5%)", desc: "Fast momentum stocks, thoda zyada risk" },
];

const GOAL_OPTIONS: Array<{
  id: "capital_safety" | "steady_growth" | "quick_momentum";
  title: string;
  desc: string;
}> = [
  { id: "steady_growth", title: "Steady Profit Growth", desc: "Strong trend + high confluence setups" },
  { id: "capital_safety", title: "Capital Safety First", desc: "Sirf high ML-confirmed setups (low risk)" },
  { id: "quick_momentum", title: "Quick Momentum Moves", desc: "Fast breakout setups par focus" },
];

export function GuidedAdvisorPanel({
  portfolio,
  defaultMarket = "IN",
  onSelectOpportunity,
}: GuidedAdvisorPanelProps) {
  const [step, setStep] = useState<number>(1);
  const [capitalInput, setCapitalInput] = useState<string>("50000");
  const [capitalCurrency, setCapitalCurrency] = useState<string>(portfolio?.currency || "INR");
  const [usePaperBalance, setUsePaperBalance] = useState<boolean>(false);
  const [market, setMarket] = useState<string>(
    ["IN", "US", "CRYPTO", "ALL"].includes(defaultMarket) ? defaultMarket : "IN"
  );
  const [horizon, setHorizon] = useState<"intraday" | "swing" | "long_term">("swing");
  const [riskProfile, setRiskProfile] = useState<"low" | "balanced" | "high">("balanced");
  const [experience, setExperience] = useState<"beginner" | "active">("beginner");
  const [goal, setGoal] = useState<"capital_safety" | "steady_growth" | "quick_momentum">(
    "steady_growth"
  );

  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GuidedAdvisorResponse | null>(null);
  const [showQuestions, setShowQuestions] = useState<boolean>(true);

  const runTwoAgents = async () => {
    const parsedCap = Number(capitalInput);
    const effectiveCap = Number.isFinite(parsedCap) && parsedCap > 0 ? parsedCap : 50000;
    setLoading(true);
    setError(null);
    try {
      const res = await engineApi.runGuidedAdvisor({
        capital: effectiveCap,
        capital_currency: capitalCurrency,
        use_paper_balance: usePaperBalance,
        market,
        horizon,
        risk_profile: riskProfile,
        goal,
        experience,
      });
      setResult(res);
      setShowQuestions(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Guided advisor run failed");
    } finally {
      setLoading(false);
    }
  };

  const applyPickToTicket = (rec: GuidedAdvisorRecommendation) => {
    onSelectOpportunity(rec);
  };

  return (
    <div className="space-y-4">
      {/* Header Banner explaining the 2 Agents */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3">
        <div className="space-y-0.5">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-emerald-500" />
            <span className="text-sm font-semibold text-[var(--foreground)]">
              2-Agent Interactive AI Advisor (Q&amp;A Mode)
            </span>
            <Badge variant="default">LIVE MARKET + CAPITAL SIZING</Badge>
          </div>
          <p className="text-xs text-[var(--muted-foreground)]">
            <strong>Agent 1</strong> real-time market study karta hai ·{" "}
            <strong>Agent 2</strong> aapse questions puch kar aapke exact capital &amp; risk ke hisaab se easy trade plan deta hai.
          </p>
        </div>
        {result && (
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setShowQuestions((v) => !v);
              }}
            >
              {showQuestions ? "Hide Questions" : "Edit My Answers"}
            </Button>
            <Button size="sm" onClick={() => void runTwoAgents()} disabled={loading}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh Live Study
            </Button>
          </div>
        )}
      </div>

      {/* Interactive Step-by-Step Q&A Card */}
      {showQuestions && (
        <div className="space-y-4 rounded-xl border border-[var(--border)] bg-[var(--surface-alt)] p-4">
          {/* Step Progress Pills */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1.5">
              {[
                { id: 1, label: "1. Capital" },
                { id: 2, label: "2. Market" },
                { id: 3, label: "3. Horizon" },
                { id: 4, label: "4. Risk" },
                { id: 5, label: "5. Goal & Run" },
              ].map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setStep(s.id)}
                  className={`rounded-full px-2.5 py-1 text-[11px] font-medium transition ${
                    step === s.id
                      ? "bg-emerald-600 text-white"
                      : step > s.id
                        ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                        : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                  }`}
                >
                  {s.label}
                </button>
              ))}
            </div>
            <span className="text-[11px] text-[var(--muted-foreground)]">
              Question {step} of 5
            </span>
          </div>

          {/* Step 1: Capital Question */}
          {step === 1 && (
            <div className="space-y-3">
              <div className="flex items-start gap-2">
                <Bot className="mt-0.5 h-5 w-5 shrink-0 text-emerald-500" />
                <div>
                  <h4 className="text-sm font-semibold">
                    Aapke paas trade ya invest karne ke liye kitna capital hai?
                  </h4>
                  <p className="text-xs text-[var(--muted-foreground)]">
                    Preset chunein, apna exact custom amount likhein, ya Paper Portfolio balance use karein.
                  </p>
                </div>
              </div>

              <div className="grid gap-2 sm:grid-cols-3">
                <div className="sm:col-span-2 flex items-center gap-2">
                  <select
                    value={capitalCurrency}
                    onChange={(e) => {
                      setCapitalCurrency(e.target.value);
                      setUsePaperBalance(false);
                    }}
                    className="rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-2 text-xs font-semibold"
                  >
                    {CURRENCIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    min="100"
                    step="500"
                    value={capitalInput}
                    disabled={usePaperBalance}
                    onChange={(e) => {
                      setUsePaperBalance(false);
                      setCapitalInput(e.target.value);
                    }}
                    placeholder="Apna exact capital likhein (e.g. 35000)"
                    className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-3 py-2 font-mono text-sm disabled:opacity-50"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setUsePaperBalance((prev) => !prev);
                    if (portfolio) {
                      setCapitalCurrency(portfolio.currency);
                      setCapitalInput(String(Math.round(portfolio.cash_balance)));
                    }
                  }}
                  className={`rounded-md border px-3 py-2 text-xs font-medium transition ${
                    usePaperBalance
                      ? "border-emerald-500 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                      : "border-[var(--border)] bg-[var(--card)] hover:border-emerald-500/50"
                  }`}
                >
                  Use Paper Balance (
                  {portfolio
                    ? `${portfolio.currency} ${Math.round(portfolio.cash_balance).toLocaleString("en-IN")}`
                    : "₹10,00,000"}
                  )
                </button>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {CAPITAL_PRESETS.map((amt) => (
                  <button
                    key={amt}
                    type="button"
                    onClick={() => {
                      setUsePaperBalance(false);
                      setCapitalInput(String(amt));
                    }}
                    className={`rounded-md border px-3 py-1.5 font-mono text-xs transition ${
                      !usePaperBalance && Number(capitalInput) === amt
                        ? "border-emerald-500 bg-emerald-600 text-white"
                        : "border-[var(--border)] bg-[var(--card)] hover:border-emerald-500/50"
                    }`}
                  >
                    {capitalCurrency === "INR" ? `₹${amt.toLocaleString("en-IN")}` : `${capitalCurrency} ${amt.toLocaleString()}`}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Step 2: Market Question */}
          {step === 2 && (
            <div className="space-y-3">
              <div className="flex items-start gap-2">
                <Bot className="mt-0.5 h-5 w-5 shrink-0 text-emerald-500" />
                <div>
                  <h4 className="text-sm font-semibold">
                    Aap kis market me trade ya invest karna pasand karenge?
                  </h4>
                  <p className="text-xs text-[var(--muted-foreground)]">
                    Agent 1 is selected market ke live prices, mood aur indicators scan karega.
                  </p>
                </div>
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                {MARKET_OPTIONS.map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setMarket(opt.id)}
                    className={`rounded-lg border p-3 text-left transition ${
                      market === opt.id
                        ? "border-emerald-500 bg-emerald-500/10"
                        : "border-[var(--border)] bg-[var(--card)] hover:border-emerald-500/40"
                    }`}
                  >
                    <div className="text-xs font-semibold">{opt.title}</div>
                    <div className="mt-0.5 text-[11px] text-[var(--muted-foreground)]">{opt.desc}</div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Step 3: Horizon Question */}
          {step === 3 && (
            <div className="space-y-3">
              <div className="flex items-start gap-2">
                <Bot className="mt-0.5 h-5 w-5 shrink-0 text-emerald-500" />
                <div>
                  <h4 className="text-sm font-semibold">
                    Aap trade ko kitne time tak hold karna chahte hain?
                  </h4>
                  <p className="text-xs text-[var(--muted-foreground)]">
                    Iske hisaab se Intraday (15m), Swing (5–15D), ya Long-Term setups filter honge.
                  </p>
                </div>
              </div>
              <div className="grid gap-2 sm:grid-cols-3">
                {HORIZON_OPTIONS.map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setHorizon(opt.id)}
                    className={`rounded-lg border p-3 text-left transition ${
                      horizon === opt.id
                        ? "border-emerald-500 bg-emerald-500/10"
                        : "border-[var(--border)] bg-[var(--card)] hover:border-emerald-500/40"
                    }`}
                  >
                    <div className="text-xs font-semibold">{opt.title}</div>
                    <div className="mt-0.5 text-[11px] text-[var(--muted-foreground)]">{opt.desc}</div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Step 4: Risk Comfort Question */}
          {step === 4 && (
            <div className="space-y-3">
              <div className="flex items-start gap-2">
                <Bot className="mt-0.5 h-5 w-5 shrink-0 text-emerald-500" />
                <div>
                  <h4 className="text-sm font-semibold">
                    Ek trade me kitna maximum risk comfortable maante hain?
                  </h4>
                  <p className="text-xs text-[var(--muted-foreground)]">
                    Agent 2 isi limit ke andar exact shares aur Stop-Loss calculate karega taaki capital safe rahe.
                  </p>
                </div>
              </div>
              <div className="grid gap-2 sm:grid-cols-3">
                {RISK_OPTIONS.map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setRiskProfile(opt.id)}
                    className={`rounded-lg border p-3 text-left transition ${
                      riskProfile === opt.id
                        ? "border-emerald-500 bg-emerald-500/10"
                        : "border-[var(--border)] bg-[var(--card)] hover:border-emerald-500/40"
                    }`}
                  >
                    <div className="text-xs font-semibold">{opt.title}</div>
                    <div className="mt-0.5 text-[11px] text-[var(--muted-foreground)]">{opt.desc}</div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Step 5: Experience & Goal */}
          {step === 5 && (
            <div className="space-y-3">
              <div className="flex items-start gap-2">
                <UserCheck className="mt-0.5 h-5 w-5 shrink-0 text-emerald-500" />
                <div>
                  <h4 className="text-sm font-semibold">
                    Last question: Aapka experience level aur main goal kya hai?
                  </h4>
                  <p className="text-xs text-[var(--muted-foreground)]">
                    Beginners ko short-selling avoid karwayi jaati hai aur har point easy language me samjhaya jaata hai.
                  </p>
                </div>
              </div>

              <div className="grid gap-2 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() => setExperience("beginner")}
                  className={`rounded-lg border p-3 text-left transition ${
                    experience === "beginner"
                      ? "border-emerald-500 bg-emerald-500/10"
                      : "border-[var(--border)] bg-[var(--card)]"
                  }`}
                >
                  <div className="text-xs font-semibold">Beginner Mode (Simple &amp; Safe)</div>
                  <div className="mt-0.5 text-[11px] text-[var(--muted-foreground)]">
                    Sirf BUY opportunities, easy Hinglish steps, short-selling filtered out
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => setExperience("active")}
                  className={`rounded-lg border p-3 text-left transition ${
                    experience === "active"
                      ? "border-emerald-500 bg-emerald-500/10"
                      : "border-[var(--border)] bg-[var(--card)]"
                  }`}
                >
                  <div className="text-xs font-semibold">Active Trader (BUY + Short SELL)</div>
                  <div className="mt-0.5 text-[11px] text-[var(--muted-foreground)]">
                    Bullish BUY aur Bearish SELL breakdown dono setups dikhayein
                  </div>
                </button>
              </div>

              <div className="grid gap-2 sm:grid-cols-3">
                {GOAL_OPTIONS.map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => setGoal(g.id)}
                    className={`rounded-lg border p-2.5 text-left transition ${
                      goal === g.id
                        ? "border-emerald-500 bg-emerald-500/10"
                        : "border-[var(--border)] bg-[var(--card)]"
                    }`}
                  >
                    <div className="text-xs font-semibold">{g.title}</div>
                    <div className="mt-0.5 text-[10px] text-[var(--muted-foreground)]">{g.desc}</div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Wizard Navigation Footer */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-3">
            <Button
              size="sm"
              variant="outline"
              onClick={() => setStep((s) => Math.max(1, s - 1))}
              disabled={step === 1 || loading}
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back
            </Button>

            <div className="flex items-center gap-2">
              {step < 5 ? (
                <>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => void runTwoAgents()}
                    disabled={loading}
                  >
                    Analyze Now
                  </Button>
                  <Button size="sm" onClick={() => setStep((s) => Math.min(5, s + 1))}>
                    Next Question
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </>
              ) : (
                <Button size="sm" onClick={() => void runTwoAgents()} disabled={loading}>
                  <Sparkles className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
                  {loading
                    ? "Agent 1 & Agent 2 Studying Live Market..."
                    : "Run Agent 1 & Agent 2 Plan"}
                </Button>
              )}
            </div>
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-600 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Results View: Agent 1 + Agent 2 */}
      {result && (
        <div className="space-y-4">
          {/* Honest Disclaimer */}
          <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-900 dark:text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{result.honest_disclaimer}</span>
          </div>

          {/* Agent 1: Real-Time Market Study Card */}
          <div className="space-y-2 rounded-xl border border-[var(--border)] bg-[var(--card)] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Bot className="h-4 w-4 text-sky-500" />
                <span className="text-xs font-bold uppercase tracking-wide">
                  {result.agent_1_market_study.agent_name}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge
                  variant={
                    result.agent_1_market_study.mood === "RISK_ON"
                      ? "default"
                      : result.agent_1_market_study.mood === "RISK_OFF"
                        ? "danger"
                        : "neutral"
                  }
                >
                  {result.agent_1_market_study.mood_label}
                </Badge>
                <Badge variant={result.agent_1_market_study.is_open ? "default" : "neutral"}>
                  {result.agent_1_market_study.session_label}
                </Badge>
              </div>
            </div>

            <div className="text-sm font-semibold">{result.agent_1_market_study.headline}</div>
            <p className="text-xs leading-relaxed text-[var(--muted-foreground)]">
              {result.agent_1_market_study.simple_explanation}
            </p>
            {result.agent_1_market_study.global_context && (
              <p className="rounded bg-[var(--surface-alt)] px-2.5 py-1.5 text-[11px] text-[var(--muted-foreground)]">
                {result.agent_1_market_study.global_context}
              </p>
            )}
            <div className="flex flex-wrap gap-3 pt-1 text-[11px] text-[var(--muted-foreground)]">
              <span>
                Scanned: <strong>{result.agent_1_market_study.scanned_count}</strong> stocks
              </span>
              <span>
                Setups found: <strong>{result.agent_1_market_study.opportunities_found}</strong>
              </span>
              <span>
                Your Capital:{" "}
                <strong>
                  {result.user_profile.capital_currency_symbol}
                  {result.user_profile.capital.toLocaleString("en-IN")} ({result.user_profile.capital_currency})
                </strong>
              </span>
              <span>
                Profile: <strong>{result.user_profile.risk_label}</strong>
              </span>
            </div>
          </div>

          {/* Agent 2: Matched Stock Recommendations */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-emerald-500" />
                <h4 className="text-xs font-bold uppercase tracking-wide">
                  {result.agent_2_user_advisor.agent_name} — Best Picks For Your Capital
                </h4>
              </div>
              <span className="text-[11px] text-[var(--muted-foreground)]">
                {result.agent_2_user_advisor.matched_count} matched
              </span>
            </div>

            {result.agent_2_user_advisor.recommendations.length === 0 ? (
              <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-4 text-xs text-[var(--muted-foreground)]">
                Aapke current capital &amp; strict safety filters ke saath abhi koi clean setup fit nahi hua.
                &ldquo;Edit My Answers&rdquo; par click karke horizon ya market (`ALL`) try karein.
              </div>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {result.agent_2_user_advisor.recommendations.map((rec) => (
                  <div
                    key={`${rec.canonical_symbol}-${rec.strategy}`}
                    className="flex flex-col justify-between space-y-3 rounded-xl border border-[var(--border)] bg-[var(--card)] p-3.5"
                  >
                    <div className="space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-sm font-bold">{rec.canonical_symbol}</span>
                            <Badge variant={rec.action === "BUY" ? "default" : "danger"}>
                              {rec.action}
                            </Badge>
                          </div>
                          <div className="text-[11px] text-[var(--muted-foreground)]">{rec.name}</div>
                        </div>
                        <Badge
                          variant={
                            rec.confidence_label.includes("Dual") ? "default" : "neutral"
                          }
                        >
                          {rec.confidence_label}
                        </Badge>
                      </div>

                      <div className="grid grid-cols-3 gap-1.5 rounded-lg bg-[var(--surface-alt)] p-2 text-center">
                        <div>
                          <div className="text-[10px] text-[var(--muted-foreground)]">Qty To Trade</div>
                          <div className="font-mono text-xs font-bold">{rec.suggested_qty}</div>
                        </div>
                        <div>
                          <div className="text-[10px] text-[var(--muted-foreground)]">Capital Used</div>
                          <div className="font-mono text-xs font-bold">
                            {rec.user_currency_symbol}
                            {rec.capital_required_user.toLocaleString("en-IN")}
                          </div>
                        </div>
                        <div>
                          <div className="text-[10px] text-[var(--muted-foreground)]">Max Loss (SL)</div>
                          <div className="font-mono text-xs font-bold text-red-500">
                            -{rec.user_currency_symbol}
                            {rec.max_loss_user.toLocaleString("en-IN")}
                          </div>
                        </div>
                      </div>

                      <div className="grid grid-cols-3 gap-1.5 text-[11px]">
                        <div className="rounded border border-[var(--border)] px-2 py-1">
                          <span className="text-[var(--muted-foreground)]">Entry: </span>
                          <strong className="font-mono">
                            {rec.currency_symbol}
                            {rec.entry_price}
                          </strong>
                        </div>
                        <div className="rounded border border-[var(--border)] px-2 py-1">
                          <span className="text-[var(--muted-foreground)]">SL: </span>
                          <strong className="font-mono text-red-500">
                            {rec.currency_symbol}
                            {rec.stop_loss}
                          </strong>
                        </div>
                        <div className="rounded border border-[var(--border)] px-2 py-1">
                          <span className="text-[var(--muted-foreground)]">Target: </span>
                          <strong className="font-mono text-emerald-500">
                            {rec.currency_symbol}
                            {rec.target_price}
                          </strong>
                        </div>
                      </div>

                      <p className="text-xs text-[var(--foreground)]">{rec.easy_reason}</p>

                      <ul className="space-y-1 text-[11px] text-[var(--muted-foreground)]">
                        {rec.simple_steps.map((st, idx) => (
                          <li key={idx} className="flex items-start gap-1.5">
                            <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-emerald-500" />
                            <span>{st}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <Button size="sm" onClick={() => applyPickToTicket(rec)} className="w-full">
                      Fill Paper Order ({rec.suggested_qty} Qty) &amp; Open Chart
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Avoid Today Section */}
          {result.agent_2_user_advisor.avoid_list.length > 0 && (
            <div className="space-y-2 rounded-xl border border-[var(--border)] bg-[var(--surface-alt)] p-3.5">
              <div className="text-xs font-bold uppercase tracking-wide text-red-500">
                Avoid / Filtered Out Today (Aapke Capital &amp; Safety Ke Liye)
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                {result.agent_2_user_advisor.avoid_list.map((item) => (
                  <div
                    key={item.canonical_symbol}
                    className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between font-mono font-semibold">
                      <span>{item.canonical_symbol}</span>
                      <span>
                        {item.currency_symbol}
                        {item.entry_price}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-[var(--muted-foreground)]">{item.reason}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Golden Safety Rules */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
            <div className="font-semibold">Beginners Ke Liye Golden Rules:</div>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[11px] text-[var(--muted-foreground)]">
              {result.agent_2_user_advisor.beginner_rules.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
