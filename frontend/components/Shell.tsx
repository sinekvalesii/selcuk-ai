"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  AudioLines, Boxes, FileText, FolderKanban, Gauge, History, Image as ImageIcon, Menu, MessageSquarePlus,
  Settings, Video, Globe, X,
} from "lucide-react";
import { api } from "@/lib/api";

const NAV = [
  { href: "/", label: "Yeni Sohbet", icon: MessageSquarePlus },
  { href: "/history", label: "Sohbet Geçmişi", icon: History },
  { href: "/research", label: "Web Araştırması", icon: Globe },
  { href: "/images", label: "Görsel Oluştur", icon: ImageIcon },
  { href: "/video", label: "Video Oluştur", icon: Video },
  { href: "/audio", label: "Ses Stüdyosu", icon: AudioLines },
  { href: "/files", label: "Dosyalarım", icon: FileText },
  { href: "/projects", label: "Projelerim", icon: FolderKanban },
  { href: "/models", label: "Model Kütüphanesi", icon: Boxes },
  { href: "/settings", label: "Ayarlar", icon: Settings },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [ready, setReady] = useState(path.startsWith("/login"));

  useEffect(() => {
    if (path.startsWith("/login")) return setReady(true);
    api<{ authenticated: boolean }>("/api/auth/status")
      .then((s) => (s.authenticated ? setReady(true) : router.replace("/login")))
      .catch(() => setReady(true));
  }, [path, router]);

  useEffect(() => {
    setOpen(false);
  }, [path]);

  if (path.startsWith("/login")) return <>{children}</>;
  if (!ready) return <div className="flex h-dvh items-center justify-center text-muted">Yükleniyor…</div>;

  return (
    <div className="flex h-dvh overflow-hidden">
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-line bg-panel transition-transform md:static md:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="flex items-center justify-between px-4 py-4">
          <Link href="/" className="flex items-center gap-2 font-semibold">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-accent text-sm text-white">S</span>
            Selçuk AI
          </Link>
          <button className="btn-ghost md:hidden" onClick={() => setOpen(false)} aria-label="Menüyü kapat"><X className="h-4 w-4" /></button>
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <Link key={href} href={href} className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${active ? "bg-panel-2 text-text" : "text-muted hover:bg-panel-2 hover:text-text"}`}>
                <Icon className="h-4 w-4" /> {label}
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-line p-2">
          <Link href="/admin" className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm ${path.startsWith("/admin") ? "bg-panel-2" : "text-muted hover:bg-panel-2 hover:text-text"}`}>
            <Gauge className="h-4 w-4" /> Yönetim Paneli
          </Link>
          <p className="px-3 pt-2 text-[11px] text-muted">selcukyus · M. Selçuk</p>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/50 md:hidden" onClick={() => setOpen(false)} />}
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2 border-b border-line px-3 py-2 md:hidden">
          <button className="btn-ghost" onClick={() => setOpen(true)} aria-label="Menü"><Menu className="h-5 w-5" /></button>
          <span className="font-semibold">Selçuk AI</span>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
      </main>
    </div>
  );
}
