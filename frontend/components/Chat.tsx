"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp, BookmarkPlus, Copy, Globe, Image as ImageIcon, Loader2, Mic, Paperclip, Sparkles, Square, Video, X,
} from "lucide-react";
import { api, post, stream } from "@/lib/api";
import { useProviders } from "@/lib/hooks";
import { JobView, Markdown, type Job } from "./ui";

type Source = { n: number; url: string; title: string; domain: string; published?: string; status: string; error?: string };
type Msg = {
  id?: string;
  role: "user" | "assistant";
  content: string;
  meta?: { thinking?: string; sources?: Source[]; queries?: string[]; job?: Job; files?: { filename: string }[]; error?: string; model?: string };
  status?: string;
};
type Mode = "auto" | "chat" | "research" | "image";

const MODES: { id: Mode; label: string; icon: any }[] = [
  { id: "auto", label: "Otomatik", icon: Sparkles },
  { id: "research", label: "Web araştırması", icon: Globe },
  { id: "image", label: "Görsel oluştur", icon: ImageIcon },
];

export default function Chat() {
  const params = useSearchParams();
  const router = useRouter();
  const chatId = params.get("c");
  const { get } = useProviders();
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [mode, setMode] = useState<Mode>("auto");
  const [think, setThink] = useState<"" | "on" | "off">("");
  const [models, setModels] = useState<string[]>([]);
  const [cloudModels, setCloudModels] = useState<string[]>([]);
  const [model, setModel] = useState("");
  const [files, setFiles] = useState<{ id: string; filename: string }[]>([]);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState(false);
  const [notice, setNotice] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const recRef = useRef<MediaRecorder | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const skipLoadRef = useRef<string | null>(null);
  const streamingRef = useRef(false);

  useEffect(() => {
    api<{ models: { name: string }[]; cloud: { name: string }[]; default: string }>("/api/models")
      .then((d) => {
        setModels(d.models.map((m) => m.name));
        setCloudModels((d.cloud ?? []).map((m) => m.name));
        setModel((cur) => cur || d.default || d.models[0]?.name || d.cloud?.[0]?.name || "");
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!chatId) return setMessages([]);
    if (skipLoadRef.current === chatId) return;
    api(`/api/chats/${chatId}`).then((c) => {
      if (streamingRef.current) return; // gönderim başladıysa sunucu kopyası akışın üzerine yazılmaz
      setMessages(c.messages);
      if (c.model) setModel(c.model);
      const pending = sessionStorage.getItem(`attach:${chatId}`);
      if (pending) {
        sessionStorage.removeItem(`attach:${chatId}`);
        setFiles(JSON.parse(pending));
      }
    }).catch(() => router.replace("/"));
  }, [chatId, router]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function upload(list: FileList | null) {
    if (!list?.length) return;
    setUploading(true);
    try {
      for (const f of Array.from(list)) {
        const fd = new FormData();
        fd.append("file", f);
        const rec = await post("/api/files", fd);
        setFiles((x) => [...x, { id: rec.id, filename: rec.filename }]);
      }
    } catch (e: any) {
      setNotice(e.message);
    } finally {
      setUploading(false);
    }
  }

  async function toggleRecord() {
    if (recording) return recRef.current?.stop();
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(s);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = async () => {
        s.getTracks().forEach((t) => t.stop());
        setRecording(false);
        const fd = new FormData();
        const ext = rec.mimeType.includes("mp4") ? "m4a" : rec.mimeType.includes("ogg") ? "ogg" : "webm";
        fd.append("file", new Blob(chunks, { type: rec.mimeType }), `kayit.${ext}`);
        try {
          const r = await post("/api/speech/transcribe", fd);
          setInput((v) => (v ? v + " " : "") + r.text);
        } catch (e: any) {
          setNotice(`Ses çevrilemedi: ${e.message}`);
        }
      };
      rec.start();
      recRef.current = rec;
      setRecording(true);
    } catch {
      setNotice("Mikrofona erişilemedi (tarayıcı izni ve HTTPS gerekir).");
    }
  }

  // Akış sırasında yalnızca son asistan mesajı güncellenir; liste yeniden yüklendiyse güvenle yok sayılır.
  function patchLast(fn: (m: Msg) => Msg) {
    setMessages((ms) => {
      const last = ms[ms.length - 1];
      if (!last || last.role !== "assistant") return ms;
      return [...ms.slice(0, -1), fn(last)];
    });
  }

  async function send() {
    const content = input.trim();
    if (!content || busy) return;
    setBusy(true);
    streamingRef.current = true;
    setNotice("");
    let id = chatId;
    try {
      if (!id) {
        id = (await post("/api/chats", { model })).id as string;
        skipLoadRef.current = id;
        router.replace(`/?c=${id}`);
      }
      setMessages((ms) => [...ms, { role: "user", content, meta: { files } }, { role: "assistant", content: "", meta: {}, status: "Bağlanıyor…" }]);
      setInput("");
      const fileIds = files.map((f) => f.id);
      setFiles([]);
      abortRef.current = new AbortController();
      await stream(`/api/chats/${id}/messages`, { content, model: model || null, mode, file_ids: fileIds, think: think === "" ? null : think === "on" }, (ev) => {
        if (ev.type === "token") patchLast((m) => ({ ...m, content: m.content + ev.text, status: undefined }));
        else if (ev.type === "thinking") patchLast((m) => ({ ...m, status: "Düşünüyor…", meta: { ...m.meta, thinking: (m.meta?.thinking ?? "") + ev.text } }));
        else if (ev.type === "status") patchLast((m) => ({ ...m, status: ev.text }));
        else if (ev.type === "queries") patchLast((m) => ({ ...m, meta: { ...m.meta, queries: ev.queries } }));
        else if (ev.type === "sources") patchLast((m) => ({ ...m, meta: { ...m.meta, sources: ev.sources } }));
        else if (ev.type === "job") patchLast((m) => ({ ...m, status: undefined, meta: { ...m.meta, job: ev.job } }));
        else if (ev.type === "meta") patchLast((m) => ({ ...m, meta: { ...m.meta, model: ev.model } }));
        else if (ev.type === "error") patchLast((m) => ({ ...m, status: undefined, meta: { ...m.meta, error: ev.text } }));
        else if (ev.type === "warning") setNotice(ev.text);
      }, abortRef.current.signal);
    } catch (e: any) {
      if (e.name !== "AbortError") setNotice(e.message);
    } finally {
      patchLast((m) => ({ ...m, status: undefined }));
      streamingRef.current = false;
      setBusy(false);
      abortRef.current = null;
    }
  }

  async function remember(text: string) {
    try {
      await post("/api/memory", { content: text.slice(0, 2000) });
      setNotice("Hafızaya eklendi (Ayarlar → Hafıza'dan yönetebilirsin).");
    } catch (e: any) {
      setNotice(e.message);
    }
  }

  const speechOk = !!get("whisper")?.available;

  return (
    <div className="mx-auto flex h-full max-w-3xl flex-col px-4">
      <div className="flex-1 space-y-6 py-6">
        {messages.length === 0 && (
          <div className="pt-[18vh] text-center">
            <h1 className="text-3xl font-semibold tracking-tight">Selçuk AI</h1>
            <p className="mt-2 text-muted">Sohbet et, araştır, görsel üret, dosya analiz et.</p>
            {models.length + cloudModels.length === 0 && <p className="mt-4 text-sm text-warn">Kullanılabilir model yok. Model Kütüphanesi'nden yerel model indir veya Ayarlar'dan ücretsiz bulut anahtarı ekle.</p>}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={m.id ?? i} className={m.role === "user" ? "flex justify-end" : ""}>
            <div className={m.role === "user" ? "max-w-[85%] rounded-2xl bg-panel-2 px-4 py-2.5" : "group w-full"}>
              {m.meta?.files && m.meta.files.length > 0 && (
                <div className="mb-1 flex flex-wrap gap-1">{m.meta.files.map((f, j) => <span key={j} className="rounded bg-panel px-2 py-0.5 text-xs text-muted">📎 {f.filename}</span>)}</div>
              )}
              {m.meta?.queries && <p className="mb-2 text-xs text-muted">Aranan: {m.meta.queries.join(" · ")}</p>}
              {m.meta?.thinking && (
                <details className="mb-2 rounded-lg border border-line px-3 py-2 text-sm" open={!m.content}>
                  <summary className="cursor-pointer text-xs text-muted">Düşünce süreci</summary>
                  <p className="mt-2 max-h-64 overflow-y-auto whitespace-pre-wrap text-xs text-muted">{m.meta.thinking}</p>
                </details>
              )}
              {m.status && <div className="flex items-center gap-2 text-sm text-muted"><Loader2 className="h-4 w-4 animate-spin" /> {m.status}</div>}
              {m.role === "user" ? <p className="whitespace-pre-wrap">{m.content}</p> : m.content && <Markdown>{m.content}</Markdown>}
              {m.meta?.job && <div className="mt-2"><JobView job={m.meta.job} onCancel={() => post(`/api/jobs/${m.meta!.job!.id}/cancel`)} /></div>}
              {m.meta?.error && <p className="mt-2 rounded-lg border border-err/30 bg-err/5 px-3 py-2 text-sm text-err">{m.meta.error}</p>}
              {m.meta?.sources && (
                <div className="mt-3 space-y-1 rounded-lg border border-line p-3 text-xs">
                  <p className="font-medium text-muted">Kaynaklar</p>
                  {m.meta.sources.map((s) => (
                    <div key={s.n} className="flex gap-2">
                      <span className="text-muted">[{s.n}]</span>
                      <div className="min-w-0">
                        <a href={s.url} target="_blank" rel="noopener noreferrer" className="block truncate text-accent hover:underline">{s.title || s.url}</a>
                        <span className="text-muted">{s.domain}{s.published ? ` · ${s.published.slice(0, 10)}` : " · tarih yok"}</span>
                        {s.status !== "ok" && <span className="text-warn"> · erişilemedi: {s.error}</span>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {m.role === "assistant" && m.content && !busy && (
                <div className="mt-1 flex gap-1 opacity-60 transition group-hover:opacity-100">
                  <button className="btn-ghost px-2 py-1" title="Kopyala" onClick={() => navigator.clipboard.writeText(m.content)}><Copy className="h-3.5 w-3.5" /></button>
                  {m.meta?.model && <span className="self-center text-[11px] text-muted">{m.meta.model}</span>}
                </div>
              )}
              {m.role === "user" && !busy && (
                <button className="mt-1 flex items-center gap-1 text-[11px] text-muted hover:text-text" onClick={() => remember(m.content)}><BookmarkPlus className="h-3 w-3" /> Hafızaya ekle</button>
              )}
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <div className="sticky bottom-0 bg-bg pb-4 pt-2">
        {notice && <p className="mb-2 text-xs text-warn">{notice}</p>}
        <div className="rounded-2xl border border-line bg-panel p-2 focus-within:border-accent">
          {files.length > 0 && (
            <div className="flex flex-wrap gap-1 px-2 pb-2">
              {files.map((f) => (
                <span key={f.id} className="flex items-center gap-1 rounded bg-panel-2 px-2 py-1 text-xs">
                  {f.filename}<button onClick={() => setFiles((x) => x.filter((y) => y.id !== f.id))} aria-label="Kaldır"><X className="h-3 w-3" /></button>
                </span>
              ))}
            </div>
          )}
          <textarea
            className="max-h-48 min-h-[44px] w-full resize-none bg-transparent px-2 py-1 outline-none placeholder:text-muted"
            placeholder={mode === "image" ? "Oluşturmak istediğin görseli anlat…" : "Selçuk AI'a bir şey sor…"}
            value={input}
            rows={1}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
          />
          <div className="flex flex-wrap items-center gap-1">
            <label className="btn-ghost cursor-pointer px-2" title="Dosya ekle">
              {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Paperclip className="h-4 w-4" />}
              <input type="file" multiple hidden onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
            </label>
            {MODES.map(({ id, label, icon: Icon }) => (
              <button key={id} className={`btn px-2 py-1 text-xs ${mode === id ? "bg-accent/15 text-accent" : "text-muted hover:bg-panel-2"}`} onClick={() => setMode(id)} title={label}>
                <Icon className="h-3.5 w-3.5" /> <span className="hidden sm:inline">{label}</span>
              </button>
            ))}
            <button className="btn px-2 py-1 text-xs text-muted hover:bg-panel-2" title="Video oluştur" onClick={() => router.push(`/video?prompt=${encodeURIComponent(input)}`)}>
              <Video className="h-3.5 w-3.5" /> <span className="hidden sm:inline">Video</span>
            </button>
            <div className="ml-auto flex items-center gap-1">
              <select className="rounded-lg border border-line bg-panel-2 px-2 py-1 text-xs" value={think} onChange={(e) => setThink(e.target.value as any)} title="Düşünme modu (destekleyen modellerde)">
                <option value="">Düşünme: varsayılan</option>
                <option value="on">Düşünme: açık</option>
                <option value="off">Düşünme: kapalı</option>
              </select>
              <select className="max-w-[160px] rounded-lg border border-line bg-panel-2 px-2 py-1 text-xs" value={model} onChange={(e) => setModel(e.target.value)} title="Model">
                {models.length + cloudModels.length === 0 && <option value="">Model yok</option>}
                {models.length > 0 && <optgroup label="Yerel (filtresiz, veri sunucuda kalır)">{models.map((m) => <option key={m} value={m}>{m}</option>)}</optgroup>}
                {cloudModels.length > 0 && <optgroup label="Ücretsiz bulut (kota sınırlı)">{cloudModels.map((m) => <option key={m} value={m}>{m.split(":").slice(1).join(" · ")}</option>)}</optgroup>}
              </select>
              <button className={`btn-ghost px-2 ${recording ? "text-err" : ""}`} disabled={!speechOk} title={speechOk ? "Sesli giriş" : "Ses modülü kurulu değil"} onClick={toggleRecord}>
                <Mic className="h-4 w-4" />
              </button>
              {busy ? (
                <button className="btn-primary px-2" onClick={() => abortRef.current?.abort()} title="Durdur"><Square className="h-4 w-4" /></button>
              ) : (
                <button className="btn-primary px-2" disabled={!input.trim()} onClick={send} title="Gönder"><ArrowUp className="h-4 w-4" /></button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
