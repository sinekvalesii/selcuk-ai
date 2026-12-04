"use client";
import { useState } from "react";
import { Download, Loader2 } from "lucide-react";
import { api, post } from "@/lib/api";
import { useProviders } from "@/lib/hooks";
import { PageHeader, ProviderGate } from "@/components/ui";

export default function Audio() {
  const { get, loading } = useProviders();
  const [tr, setTr] = useState<{ text: string; language: string; duration: number; srt: string } | null>(null);
  const [trBusy, setTrBusy] = useState(false);
  const [text, setText] = useState("");
  const [voice, setVoice] = useState("");
  const [audioUrl, setAudioUrl] = useState("");
  const [ttsBusy, setTtsBusy] = useState(false);
  const [error, setError] = useState("");
  const voices: string[] = get("piper")?.extra?.voices ?? [];

  async function transcribe(f?: File) {
    if (!f) return;
    setTrBusy(true); setError(""); setTr(null);
    const fd = new FormData();
    fd.append("file", f);
    try { setTr(await post("/api/speech/transcribe", fd)); } catch (e: any) { setError(e.message); } finally { setTrBusy(false); }
  }

  async function speak() {
    setTtsBusy(true); setError("");
    try {
      const blob = await api<Blob>("/api/speech/tts", { method: "POST", body: JSON.stringify({ text, voice: voice || null }) });
      setAudioUrl(URL.createObjectURL(blob));
    } catch (e: any) { setError(e.message); } finally { setTtsBusy(false); }
  }

  const download = (content: string, name: string) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([content], { type: "text/plain" }));
    a.download = name;
    a.click();
  };

  return (
    <div className="mx-auto max-w-4xl space-y-8 p-6">
      <PageHeader title="Ses Stüdyosu" subtitle="Konuşmayı yazıya çevirme, altyazı (SRT) ve metinden Türkçe ses üretimi — tamamı yerel." />
      {error && <p className="rounded-lg border border-err/30 bg-err/5 px-3 py-2 text-sm text-err">{error}</p>}
      <section>
        <h2 className="mb-3 font-semibold">Konuşma → Metin · Altyazı</h2>
        <ProviderGate provider={get("whisper")} loading={loading}>
          <label className="btn-ghost cursor-pointer border border-dashed border-line px-4 py-6 w-full">
            {trBusy ? <><Loader2 className="h-4 w-4 animate-spin" /> Çevriliyor (uzun dosyalarda dakikalar sürebilir)…</> : "Ses veya video dosyası seç (mp3, wav, m4a, webm, mp4)"}
            <input type="file" accept="audio/*,video/mp4" hidden onChange={(e) => transcribe(e.target.files?.[0])} />
          </label>
          {tr && (
            <div className="card mt-4 space-y-3">
              <p className="text-xs text-muted">Dil: {tr.language} · Süre: {tr.duration} sn</p>
              <p className="whitespace-pre-wrap text-sm">{tr.text}</p>
              <div className="flex gap-2">
                <button className="btn-ghost" onClick={() => download(tr.text, "transkript.txt")}><Download className="h-4 w-4" /> TXT</button>
                <button className="btn-ghost" onClick={() => download(tr.srt, "altyazi.srt")}><Download className="h-4 w-4" /> SRT altyazı</button>
              </div>
            </div>
          )}
        </ProviderGate>
      </section>
      <section>
        <h2 className="mb-3 font-semibold">Metin → Ses</h2>
        <ProviderGate provider={get("piper")} loading={loading}>
          <textarea className="input min-h-28" maxLength={5000} placeholder="Seslendirilecek metin…" value={text} onChange={(e) => setText(e.target.value)} />
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <select className="input w-auto" value={voice} onChange={(e) => setVoice(e.target.value)}>
              {voices.map((v) => <option key={v}>{v}</option>)}
            </select>
            <button className="btn-primary" onClick={speak} disabled={!text.trim() || ttsBusy}>{ttsBusy && <Loader2 className="h-4 w-4 animate-spin" />} Seslendir</button>
          </div>
          {audioUrl && <div className="mt-3 flex items-center gap-2"><audio src={audioUrl} controls className="w-full" /><a className="btn-ghost" href={audioUrl} download="ses.wav"><Download className="h-4 w-4" /></a></div>}
        </ProviderGate>
      </section>
    </div>
  );
}
