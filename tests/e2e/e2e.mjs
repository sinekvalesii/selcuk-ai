// Selçuk AI uçtan uca tarayıcı testi (Playwright). Önkoşul: fake_services + backend + frontend çalışıyor.
// Kullanım: E2E_PASSWORD=... node tests/e2e/e2e.mjs [http://localhost:3000] [ekran-görüntüsü-klasörü]
import { chromium } from "playwright-core";
import { mkdirSync } from "node:fs";

const BASE = process.argv[2] || "http://localhost:3000";
const OUT = process.argv[3] || "e2e-shots";
const PW = process.env.E2E_PASSWORD;
mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ executablePath: process.env.CHROME || "/usr/bin/google-chrome", args: ["--no-sandbox"] });
const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const results = [];
async function step(name, fn) {
  try { await fn(); results.push(["✓", name]); }
  catch (e) { results.push(["✗", name, e.message.split("\n")[0]]); await page.screenshot({ path: `${OUT}/HATA-${name}.png` }); }
}

await step("giriş: yanlış parola reddedilir", async () => {
  await page.goto(BASE);
  await page.waitForURL(/login/);
  await page.fill("#pw", "yanlis-parola");
  await page.click("button");
  await page.getByText("Parola hatalı").waitFor({ timeout: 5000 });
});

await step("giriş: doğru parola", async () => {
  await page.fill("#pw", PW);
  await page.click("button");
  await page.waitForURL(`${BASE}/`);
});

await step("sohbet: akışlı yanıt + düşünce süreci + başlık", async () => {
  await page.getByPlaceholder("Selçuk AI'a bir şey sor…").fill("Selam");
  await page.keyboard.press("Enter");
  await page.getByText("Size nasıl yardımcı olabilirim?").waitFor({ timeout: 15000 });
  await page.getByText("Düşünce süreci").waitFor();
  await page.screenshot({ path: `${OUT}/1-sohbet.png` });
  await page.goto(`${BASE}/history`);
  await page.getByText("Test sohbeti").first().waitFor({ timeout: 5000 });
});

await step("dosya: CSV yükle ve istatistik gör", async () => {
  await page.goto(`${BASE}/files`);
  await page.setInputFiles('input[type=file]', { name: "satis.csv", mimeType: "text/csv", buffer: Buffer.from("ad;tutar\nA;10\nB;20,5\n") });
  await page.getByText("satis.csv").first().click();
  await page.getByRole("cell", { name: "30.5" }).waitFor({ timeout: 8000 });
  await page.screenshot({ path: `${OUT}/2-dosya.png` });
});

await step("dosya: sohbette dosya hakkında soru", async () => {
  await page.getByTitle("Bu dosya hakkında sor").first().click();
  await page.waitForURL(/\?c=/);
  await page.getByText("satis.csv").first().waitFor();
  await page.getByPlaceholder("Selçuk AI'a bir şey sor…").fill("Toplam tutar nedir?");
  await page.keyboard.press("Enter");
  await page.getByText("30,5 olarak görünüyor").waitFor({ timeout: 15000 });
});

await step("araştırma: kaynak, tarih, SSRF engeli", async () => {
  await page.goto(`${BASE}/research`);
  await page.getByPlaceholder("Araştırma konusu…").fill("Selçuk AI nedir?");
  await page.getByRole("button", { name: "Araştır" }).click();
  await page.getByText("açık kaynaklı bir platformdur").waitFor({ timeout: 20000 });
  await page.getByText("SSRF koruması").waitFor();
  await page.getByText("2026-12-01").first().waitFor();
  await page.screenshot({ path: `${OUT}/3-arastirma.png`, fullPage: true });
});

await step("görsel: üretim, ilerleme, galeri", async () => {
  await page.goto(`${BASE}/images`);
  await page.getByPlaceholder(/Ne üretmek istiyorsun/).fill("İstanbul'da yağmurlu gece, sinematik");
  await page.getByRole("button", { name: "Oluştur" }).click();
  await page.getByText("Tamamlandı").waitFor({ timeout: 20000 });
  await page.screenshot({ path: `${OUT}/4-gorsel.png` });
});

await step("sohbette görsel modu", async () => {
  await page.goto(BASE);
  await page.getByTitle("Görsel oluştur").click();
  await page.getByPlaceholder(/görseli anlat/).fill("kırmızı bir araba");
  await page.keyboard.press("Enter");
  await page.getByText("Görsel oluşturuldu.").waitFor({ timeout: 20000 });
});

await step("hafıza: ekle ve sil", async () => {
  await page.goto(`${BASE}/settings`);
  await page.getByPlaceholder(/Hatırlanacak bilgi/).fill("Yanıtları kısa ver");
  await page.getByRole("button", { name: "Ekle" }).click();
  await page.getByText("Yanıtları kısa ver").waitFor();
  await page.screenshot({ path: `${OUT}/5-ayarlar.png`, fullPage: true });
  await page.getByLabel("Sil").first().click();
  await page.getByText("Hafıza boş.").waitFor();
});

await step("yönetim paneli", async () => {
  await page.goto(`${BASE}/admin`);
  await page.getByText("Servis bağlantıları").waitFor({ timeout: 10000 });
  await page.screenshot({ path: `${OUT}/6-yonetim.png`, fullPage: true });
});

await step("mobil görünüm", async () => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(BASE);
  await page.getByLabel("Menü", { exact: true }).click();
  await page.getByRole("link", { name: "Model Kütüphanesi" }).waitFor();
  await page.screenshot({ path: `${OUT}/7-mobil.png` });
});

await browser.close();
for (const r of results) console.log(r.join("  "));
if (errors.length) console.log("Tarayıcı hataları:", errors);
const failed = results.filter((r) => r[0] === "✗").length;
console.log(`\n${results.length - failed}/${results.length} adım başarılı`);
process.exit(failed || errors.length ? 1 : 0);
