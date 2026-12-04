"""Dosya içi bilgi arama — Türkçeye uyarlanmış BM25.

Neden BM25 (embedding değil): Türkçe kurum belgeleri üzerinde yerel modellerle yapılan değerlendirmede
(arXiv:2609.28007, Eylül 2026) BM25 kanıt erişimi %65, E5-base embedding %59 bulunmuş; farklar istatistiksel
olarak anlamlı değil. BM25 ek model, GPU ve bellek gerektirmez.

Kök bulma: Türkçe bilgi erişiminde kelimenin ilk 5 karakterini almak (F5) basit ve etkili bir yöntemdir
(Can vd., 2008, JASIST "Information retrieval on Turkish texts").
"""
from __future__ import annotations

import math
import re
from collections import Counter

TR_LOWER = str.maketrans({"I": "ı", "İ": "i"})
TOKEN_RE = re.compile(r"[a-zçğıöşüâîû0-9]+")
STOPWORDS = set("""
ve veya ile de da ki bu şu o bir için gibi daha çok en ne mi mı mu mü ama fakat ancak her hem ise olan olarak
olduğu olur oldu kadar sonra önce göre ya yani diye değil var yok ben sen biz siz onlar bunu şunu onu bunun
the a an and or of to in on for is are was be with as by at from that this it
""".split())


def tokenize(text: str) -> list[str]:
    words = TOKEN_RE.findall(text.translate(TR_LOWER).lower())
    return [w[:5] for w in words if w not in STOPWORDS and (len(w) > 1 or w.isdigit())]


def chunk(text: str, size: int = 1200, overlap: int = 200) -> list[str]:
    """Paragraf sınırlarını gözeterek yaklaşık `size` karakterlik parçalar."""
    paras = [p.strip() for p in re.split(r"\n\s*\n|(?=\[Sayfa \d+\])", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        while len(p) > size:  # çok uzun paragrafı böl
            chunks.append((cur + "\n" + p[:size]).strip() if cur else p[:size])
            cur, p = "", p[size - overlap:]
        if len(cur) + len(p) + 1 > size and cur:
            chunks.append(cur)
            cur = cur[-overlap:] + "\n" + p
        else:
            cur = f"{cur}\n{p}" if cur else p
    if cur:
        chunks.append(cur)
    return chunks


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.docs, self.k1, self.b = docs, k1, b
        self.avgdl = sum(map(len, docs)) / max(len(docs), 1)
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tfs = [Counter(d) for d in docs]

    def score(self, query: list[str], i: int) -> float:
        tf, dl = self.tfs[i], len(self.docs[i])
        s = 0.0
        for t in query:
            if t in tf:
                f = tf[t]
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return s


def select_relevant(text: str, query: str, budget: int = 12_000) -> tuple[str, dict]:
    """Bütçeye sığmayan metinden soruyla en ilgili parçaları, belgedeki sırasıyla döndürür."""
    if len(text) <= budget:
        return text, {"retrieval": "full"}
    parts = chunk(text)
    q = tokenize(query)
    if not q:
        return text[:budget], {"retrieval": "head", "note": "Soru anahtar kelime içermiyor; belgenin başı kullanıldı."}
    bm = BM25([tokenize(p) for p in parts])
    ranked = sorted(range(len(parts)), key=lambda i: bm.score(q, i), reverse=True)
    chosen, used = [], 0
    for i in ranked:
        if bm.score(q, i) <= 0 and chosen:
            break
        if used + len(parts[i]) > budget:
            continue
        chosen.append(i)
        used += len(parts[i])
    chosen.sort()
    body = "\n[…]\n".join(parts[i] for i in chosen)
    return body, {"retrieval": "bm25", "chunks_total": len(parts), "chunks_used": len(chosen)}
