"use client";
import { useState } from "react";
import { CheckCircle2, Circle, Loader2, Search, XCircle } from "lucide-react";
import { stream } from "@/lib/api";
import { useProviders } from "@/lib/hooks";
import { Markdown, PageHeader, ProviderGate } from "@/components/ui";

type Source = { n: number; url: string; title: string; domain: string; published?: string; status: string; error?: string; engines: string[] };
const STEPS = [
  ["plan", "Sorgular hazırlanıyor"],
  ["search", "Arama motorları"],
  ["fetch", "Sayfalar okunuyor"],
  ["synthesize", "Karşılaştırma ve sentez"],
  ["done", "Tamamlandı"],
];

export default function Research() {
  const { get, loading } = useProviders();
  const [question, setQuestion] = useState("");
  const [topic, setTopic] = useState("");
  const [step, setStep] = useState("");
  const [queries, setQueries] = useState<string[]>([]);
  const [engines, setEngines] = useState<string[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [answer, setAnswer] = useState("");
  const [thinking, setThinking] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  async function run() {
    if (!question.trim()) return;
    setBusy(true); setTopic(question); setStep("plan"); setQueries([]); setEngines([]); setSources([]); setAnswer(""); setThinking(""); setErrors([]);
    try {
      await stream("/api/research", { question }, (ev) => {
        if (ev.type === "status") setStep(ev.step);
        else if (ev.type === "queries") setQueries(ev.queries);
        else if (ev.type === "search_results") setEngines(ev.engines);
        else if (ev.type === "sources") setSources(ev.sources);
        else if (ev.type === "token") setAnswer((a) => a + ev.text);
        else if (ev.type === "thinking") setThinking((t) => t + ev.text);
        else if (ev.type === "error" || ev.type === "warning") setErrors((e) => [...e, ev.text]);
      });
    } catch (e: any) {
      setErrors((x) => [...x, e.message]);
    } finally {
      setBusy(false);
    }
  }

  const idx = STEPS.findIndex(([k]) => k === step);

  return (
    <div className="mx-auto max-w-4xl p-6">
      <PageHeader title="Web Araştırması" subtitle="SearXNG ile çoklu motor araması, sayfa okuma, tarih kontrolü ve kaynaklı Türkçe sentez." />
      <ProviderGate provider={get("searxng")} loading={loading}>
        <div className="flex gap-2">
          <input className="input" placeholder="Araştırma konusu…" value={question} onChange={(e) => setQuestion(e.target.value)} onKeyDown={(e) => e.key === "Enter" && run()} />
          <button className="btn-primary" onClick={run} disabled={busy || !question.trim()}>{busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />} Araştır</button>
        </div>

        {topic && (
          <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_300px]">
            <div className="min-w-0">
              <p className="label">Araştırma konusu</p>
              <p className="mb-4 font-medium">{topic}</p>
              {errors.map((e, i) => <p key={i} className="mb-2 rounded-lg border border-err/30 bg-err/5 px-3 py-2 text-sm text-err">{e}</p>)}
              {thinking && (
                <details className="mb-3 rounded-lg border border-line px-3 py-2 text-sm" open={!answer}>
                  <summary className="cursor-pointer text-xs text-muted">Düşünce süreci</summary>
                  <p className="mt-2 max-h-64 overflow-y-auto whitespace-pre-wrap text-xs text-muted">{thinking}</p>
                </details>
              )}
              {answer ? <Markdown>{answer}</Markdown> : busy && <p className="text-sm text-muted">Yanıt hazırlanıyor…</p>}
            </div>
            <aside className="space-y-4">
              <div className="card space-y-2 text-sm">
                <p className="label">Durum</p>
                {STEPS.map(([k, label], i) => (
                  <div key={k} className="flex items-center gap-2">
                    {i < idx || step === "done" ? <CheckCircle2 className="h-4 w-4 text-ok" /> : i === idx && busy ? <Loader2 className="h-4 w-4 animate-spin text-accent" /> : <Circle className="h-4 w-4 text-muted" />}
                    <span className={i <= idx ? "" : "text-muted"}>{label}</span>
                  </div>
                ))}
              </div>
              {queries.length > 0 && (
                <div className="card text-sm"><p className="label">Sorgular</p>{queries.map((q) => <p key={q}>• {q}</p>)}
                  {engines.length > 0 && <p className="mt-2 text-xs text-muted">Motorlar: {engines.join(", ")}</p>}</div>
              )}
              {sources.length > 0 && (
                <div className="card space-y-2 text-xs">
                  <p className="label">Erişilen siteler</p>
                  {sources.map((s) => (
                    <div key={s.n} className="flex gap-2">
                      {s.status === "ok" ? <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ok" /> : <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-err" />}
                      <div className="min-w-0">
                        <a href={s.url} target="_blank" rel="noopener noreferrer" className="block truncate text-accent hover:underline">[{s.n}] {s.title || s.domain}</a>
                        <p className="text-muted">{s.domain} · {s.published ? s.published.slice(0, 10) : "yayın tarihi bulunamadı"}</p>
                        {s.status !== "ok" && <p className="text-warn">{s.error}</p>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </aside>
          </div>
        )}
      </ProviderGate>
    </div>
  );
}
