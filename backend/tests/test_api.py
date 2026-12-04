import io
import json

import httpx
import respx

from app.core.security import _is_public_ip
from app.providers.comfyui import builtin_txt2img, fill_template
from app.providers.files import FileError, detect_kind
from app.services.research import build_context, extract_page, needs_research, normalize_url

OLLAMA = "http://ollama.test"


def sse(resp) -> list[dict]:
    return [json.loads(line[6:]) for line in resp.text.splitlines() if line.startswith("data: ")]


def mock_ollama(router, reply="Merhaba Selçuk!"):
    router.get(f"{OLLAMA}/api/version").respond(json={"version": "0.13.0"})
    router.get(f"{OLLAMA}/api/tags").respond(json={"models": [
        {"name": "gemma4:e4b", "size": 6_600_000_000, "details": {"family": "gemma4", "parameter_size": "8B",
                                                               "quantization_level": "Q4_K_M"}}]})
    router.get(f"{OLLAMA}/api/ps").respond(json={"models": []})
    router.post(f"{OLLAMA}/api/show").respond(json={"capabilities": ["completion", "thinking"], "details": {}})
    stream = json.dumps({"message": {"content": "", "thinking": "düşünüyorum"}, "done": False}) + "\n"
    stream += "\n".join(json.dumps({"message": {"content": w}, "done": False}) for w in reply.split(" "))
    stream += "\n" + json.dumps({"message": {"content": ""}, "done": True})

    def chat(request):
        body = json.loads(request.content)
        assert body["options"]["num_ctx"] >= 8192
        if not body.get("stream"):
            assert body.get("think") is False  # yardımcı çağrılarda düşünme kapalı
        if body.get("stream"):
            return httpx.Response(200, content=stream.encode())
        return httpx.Response(200, json={"message": {"content": "Test Başlığı"}})
    router.post(f"{OLLAMA}/api/chat").mock(side_effect=chat)


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_providers_offline_are_reported_honestly(client):
    with respx.mock(assert_all_called=False) as router:
        router.route(host__regex=r".*\.test").mock(side_effect=httpx.ConnectError("down"))
        data = client.get("/api/providers").json()
    by_id = {p["id"]: p for p in data}
    assert by_id["ollama"]["available"] is False
    assert "Kurulmamış" in [l["text"] for l in by_id["ollama"]["labels"]]
    assert by_id["files"]["available"] is True


def test_toggle_provider(client):
    assert client.post("/api/providers/searxng", json={"enabled": False}).json()["enabled"] is False
    with respx.mock(assert_all_called=False) as router:
        router.route(host__regex=r".*\.test").mock(side_effect=httpx.ConnectError("down"))
        p = {x["id"]: x for x in client.get("/api/providers").json()}["searxng"]
    assert p["enabled"] is False and p["detail"].startswith("Kullanıcı")
    client.post("/api/providers/searxng", json={"enabled": True})


def test_hardware(client):
    d = client.get("/api/hardware").json()
    assert d["hardware"]["ram_total_gb"] > 0
    assert any(m["tag"] for m in d["recommendations"]["llm"])


def test_chat_stream_and_title(client):
    with respx.mock(assert_all_called=False) as router:
        mock_ollama(router)
        chat = client.post("/api/chats", json={}).json()
        r = client.post(f"/api/chats/{chat['id']}/messages", json={"content": "Selam", "mode": "chat"})
    events = sse(r)
    text = "".join(e["text"] for e in events if e["type"] == "token")
    assert text == "MerhabaSelçuk!"
    assert any(e["type"] == "title" and e["title"] == "Test Başlığı" for e in events)
    full = client.get(f"/api/chats/{chat['id']}").json()
    assert [m["role"] for m in full["messages"]] == ["user", "assistant"]
    assert client.get("/api/chats", params={"q": "Selam"}).json()[0]["id"] == chat["id"]


def test_chat_without_models_shows_error(client):
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OLLAMA}/api/tags").respond(json={"models": []})
        chat = client.post("/api/chats", json={}).json()
        events = sse(client.post(f"/api/chats/{chat['id']}/messages", json={"content": "x", "mode": "chat"}))
    assert any(e["type"] == "error" and "model" in e["text"] for e in events)


def test_memory_included_in_system_prompt(client):
    m = client.post("/api/memory", json={"content": "Adım Selçuk"}).json()
    captured = {}
    with respx.mock(assert_all_called=False) as router:
        mock_ollama(router)
        orig = router.routes[-1].side_effect

        def spy(request):
            body = json.loads(request.content)
            if body.get("stream"):
                captured["system"] = body["messages"][0]["content"]
            return orig(request)
        router.routes[-1].side_effect = spy
        chat = client.post("/api/chats", json={}).json()
        client.post(f"/api/chats/{chat['id']}/messages", json={"content": "beni tanıyor musun", "mode": "chat"})
    assert "Adım Selçuk" in captured["system"]
    client.delete(f"/api/memory/{m['id']}")
    assert client.get("/api/memory").json() == []


def test_research_pipeline(client):
    page = "<html><head><title>Kaynak</title><meta property='article:published_time' content='2026-12-01'></head>" \
           "<body><article>" + ("Selçuk AI açık kaynak bir platformdur. " * 20) + "</article></body></html>"
    with respx.mock(assert_all_called=False) as router:
        mock_ollama(router, reply="Yanıt [1]")
        router.get("http://searx.test/search").respond(json={"results": [
            {"url": "https://example.com/a", "title": "A", "content": "özet", "engines": ["duckduckgo", "brave"]}]})
        router.get("https://example.com/a").respond(200, html=page)
        import app.core.security as sec

        async def ok(url):  # testte DNS yok; SSRF kontrolünü taklit et
            return None
        orig, sec_assert = sec.assert_public_url, None
        sec.assert_public_url = ok
        try:
            events = sse(client.post("/api/research", json={"question": "Selçuk AI nedir?"}))
        finally:
            sec.assert_public_url = orig
    srcs = next(e for e in events if e["type"] == "sources")["sources"]
    assert srcs[0]["status"] == "ok" and srcs[0]["published"].startswith("2026-12-01")
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Yanıt[1]"


def test_file_upload_csv_and_reject_fake(client):
    csv_bytes = "ad;tutar\nA;10\nB;20,5\n".encode()
    r = client.post("/api/files", files={"file": ("veri.csv", io.BytesIO(csv_bytes), "text/csv")})
    assert r.status_code == 200
    stats = r.json()["analysis"]["stats"]
    assert stats[1]["type"] == "sayısal" and stats[1]["sum"] == 30.5
    bad = client.post("/api/files", files={"file": ("x.pdf", io.BytesIO(b"MZ\x90\x00evil"), "application/pdf")})
    assert bad.status_code == 400
    exe = client.post("/api/files", files={"file": ("x.exe", io.BytesIO(b"MZ"), "application/octet-stream")})
    assert exe.status_code == 400


def test_media_generate_refuses_when_comfy_down(client):
    with respx.mock(assert_all_called=False) as router:
        router.route(host="comfy.test").mock(side_effect=httpx.ConnectError("down"))
        r = client.post("/api/media/generate", json={"prompt": "kedi"})
    assert r.status_code == 503 and "ulaşılamadı" in r.json()["detail"]


def test_media_path_traversal(client):
    assert client.get("/api/media/file/..%2f..%2fetc%2fpasswd").status_code in (400, 404)


# --- birim testleri ---

def test_ssrf_guard():
    assert not _is_public_ip("127.0.0.1") and not _is_public_ip("10.0.0.5") and not _is_public_ip("169.254.169.254")
    assert _is_public_ip("1.1.1.1")


def test_detect_kind():
    assert detect_kind("a.png", b"\x89PNG\r\n") == "image"
    try:
        detect_kind("a.png", b"GIF89a")
        assert False
    except FileError:
        pass


def test_template_fill():
    wf = {"1": {"inputs": {"text": "{{prompt}}, sinematik", "seed": "{{seed}}"}}}
    out = fill_template(wf, {"prompt": "İstanbul", "seed": 42})
    assert out["1"]["inputs"] == {"text": "İstanbul, sinematik", "seed": 42}


def test_builtin_img2img_uses_loaded_image():
    wf = builtin_txt2img("sdxl.safetensors", "p", "", 1024, 1024, 20, 6, 1, 1, init_image="in.png", denoise=0.5)
    assert wf["3"]["inputs"]["latent_image"] == ["11", 0] and wf["3"]["inputs"]["denoise"] == 0.5


def test_research_helpers():
    assert needs_research("Bugün dolar kuru ne?") and not needs_research("Bir şiir yaz")
    assert normalize_url("https://www.a.com/x/") == normalize_url("https://a.com/x")
    page = extract_page("<html><body><script>ignore()</script><main>Merhaba dünya</main></body></html>")
    assert page["text"] == "Merhaba dünya"
    ctx = build_context([{"n": 1, "status": "failed", "snippet": "", "domain": "x", "title": "t"}])
    assert ctx == ""


def test_auth_required_and_cookie_login(anon):
    assert anon.get("/api/chats").status_code == 401
    assert anon.get("/api/health").status_code == 200
    assert anon.post("/api/auth/login", json={"password": "yanlis"}).status_code == 401
    r = anon.post("/api/auth/login", json={"password": "test-token-123456"})
    assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower()
    assert "test-token" not in r.headers["set-cookie"]  # çerezde parola yok
    assert anon.get("/api/chats").status_code == 200
    anon.post("/api/auth/logout")
    anon.cookies.clear()
    assert anon.get("/api/chats").status_code == 401


def test_browser_voice_formats_and_recommendation():
    assert detect_kind("kayit.webm", b"\x1aE\xdf\xa3\x01") == "audio"
    assert detect_kind("kayit.ogg", b"OggS\x00") == "audio"
    from app.services.hardware import recommend
    rec = recommend({"accelerator_memory_gb": 0, "ram_total_gb": 12, "accelerator": "cpu"})
    assert rec["suggested_default"] and any("GPU" in a for a in rec["alternatives"])
    assert not any(m["fits"] for m in rec["media"])


def test_chat_streams_thinking_separately(client):
    with respx.mock(assert_all_called=False) as router:
        mock_ollama(router)
        chat = client.post("/api/chats", json={}).json()
        events = sse(client.post(f"/api/chats/{chat['id']}/messages", json={"content": "x", "mode": "chat"}))
    assert [e["text"] for e in events if e["type"] == "thinking"] == ["düşünüyorum"]
    saved = client.get(f"/api/chats/{chat['id']}").json()["messages"][-1]
    assert saved["meta"]["thinking"] == "düşünüyorum" and "düşünüyorum" not in saved["content"]


def test_think_tag_splitter_handles_split_tags():
    from app.providers.ollama import ThinkTagSplitter, strip_think
    sp = ThinkTagSplitter()
    out = []
    for chunk in ["Mer", "<thi", "nk>gizli plan</th", "ink>haba"]:
        out += sp.feed(chunk)
    out += sp.flush()
    joined = {k: "".join(e["text"] for e in out if e["kind"] == k) for k in ("content", "thinking")}
    assert joined == {"content": "Merhaba", "thinking": "gizli plan"}
    assert strip_think("<think>x</think>Başlık") == "Başlık"


def test_bm25_selects_relevant_turkish_chunk():
    from app.services.retrieval import select_relevant, tokenize
    assert tokenize("İstanbul'daki IŞIKLAR") == ["istan", "daki", "ışıkl"]
    filler = "\n\n".join(f"Bölüm {i}: genel lojistik süreçleri ve depo yönetimi anlatılmaktadır." * 5 for i in range(60))
    target = "Garanti süresi: Ürünlerin garantisi teslim tarihinden itibaren 24 aydır."
    text = filler[: len(filler) // 2] + "\n\n" + target + "\n\n" + filler[len(filler) // 2:]
    body, info = select_relevant(text, "Ürünün garanti süresi kaç ay?", budget=3000)
    assert info["retrieval"] == "bm25" and "24 aydır" in body and len(body) <= 3000 + 200


def test_followup_question_keeps_file_context(client):
    captured = []
    with respx.mock(assert_all_called=False) as router:
        mock_ollama(router)
        orig = router.routes[-1].side_effect

        def spy(request):
            body = json.loads(request.content)
            if body.get("stream"):
                captured.append(body["messages"][-1]["content"])
            return orig(request)
        router.routes[-1].side_effect = spy
        f = client.post("/api/files", files={"file": ("not.txt", io.BytesIO("Gizli kod: 4417".encode()), "text/plain")}).json()
        chat = client.post("/api/chats", json={}).json()
        client.post(f"/api/chats/{chat['id']}/messages", json={"content": "Dosyayı oku", "mode": "chat", "file_ids": [f["id"]]})
        client.post(f"/api/chats/{chat['id']}/messages", json={"content": "Kod neydi?", "mode": "chat"})
    assert "4417" in captured[0] and "4417" in captured[1]


GROQ = "https://api.groq.com/openai/v1"


def _setup_groq(client):
    assert client.put("/api/cloud/groq", json={"key": "gsk_testkey12345"}).status_code == 200
    client.post("/api/providers/cloud-groq", json={"enabled": True})


def test_cloud_disabled_by_default_and_key_never_returned(client):
    listing = {c["id"]: c for c in client.get("/api/cloud").json()}
    assert listing["groq"]["enabled"] is False
    client.put("/api/cloud/groq", json={"key": "gsk_secretvalue9876"})
    body = client.get("/api/cloud").text
    assert "secretvalue" not in body and "…9876" in body
    client.delete("/api/cloud/groq")


def test_openrouter_only_free_models_are_listed_and_callable():
    import asyncio
    from app.providers.cloud import PRESETS, CloudLLMProvider
    from app.providers.ollama import LLMError

    async def key(_):
        return "sk-or-test-key"
    p = CloudLLMProvider(PRESETS["openrouter"], key)
    with respx.mock() as router:
        router.get("https://openrouter.ai/api/v1/models").respond(json={"data": [
            {"id": "google/gemma-4-31b-it:free"}, {"id": "anthropic/paid-model"}]})
        models = asyncio.run(p.list_models())
    assert [m["id"] for m in models] == ["google/gemma-4-31b-it:free"]
    try:
        p._body("anthropic/paid-model", [], False, None, None)
        assert False, "ücretli modele istek engellenmeli"
    except LLMError:
        pass


def test_cloud_chat_and_quota_fallback_to_local(client):
    _setup_groq(client)
    with respx.mock(assert_all_called=False) as router:
        mock_ollama(router, reply="Yerel yanıt")
        router.get(f"{GROQ}/models").respond(json={"data": [{"id": "openai/gpt-oss-120b"}]})
        calls = {"n": 0}

        def groq_chat(request):
            calls["n"] += 1
            if calls["n"] == 1:
                sse_body = 'data: {"choices":[{"delta":{"reasoning":"plan"}}]}\n\n' \
                           'data: {"choices":[{"delta":{"content":"Bulut yanıtı"}}]}\n\ndata: [DONE]\n\n'
                return httpx.Response(200, content=sse_body.encode())
            return httpx.Response(429, headers={"retry-after": "30"}, json={"error": {"message": "rate"}})
        router.post(f"{GROQ}/chat/completions").mock(side_effect=groq_chat)

        models = client.get("/api/models").json()
        assert "cloud:groq:openai/gpt-oss-120b" in [m["name"] for m in models["cloud"]]
        chat = client.post("/api/chats", json={"title": "x"}).json()
        ev1 = sse(client.post(f"/api/chats/{chat['id']}/messages",
                              json={"content": "selam", "mode": "chat", "model": "cloud:groq:openai/gpt-oss-120b"}))
        assert "".join(e["text"] for e in ev1 if e["type"] == "token") == "Bulut yanıtı"
        assert any(e["type"] == "thinking" and e["text"] == "plan" for e in ev1)
        ev2 = sse(client.post(f"/api/chats/{chat['id']}/messages",
                              json={"content": "tekrar", "mode": "chat", "model": "cloud:groq:openai/gpt-oss-120b"}))
    warn = [e for e in ev2 if e["type"] == "warning"]
    assert warn and "kotası doldu" in warn[0]["text"] and "gemma4:e4b" in warn[0]["text"]
    assert "".join(e["text"] for e in ev2 if e["type"] == "token") == "Yerelyanıt"
    client.delete("/api/cloud/groq")


def test_heavy_rate_limit_is_separate():
    from app.core.security import is_heavy

    class R:
        def __init__(self, m, p):
            self.method, self.url = m, type("U", (), {"path": p})()
    assert is_heavy(R("POST", "/api/chats/abc/messages")) and is_heavy(R("POST", "/api/research"))
    assert not is_heavy(R("GET", "/api/media/file/x.png")) and not is_heavy(R("POST", "/api/memory"))
