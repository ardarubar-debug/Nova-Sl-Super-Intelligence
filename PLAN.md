# SÜPERZEKA Proje Planı (2026-12-07)
Akış: Girdi → Router (JSON plan) → Kapı#1 → Paralel dağıt (en iyi nöron) → Havuz/birleştir → Montaj planı → Kapı#2 (risk sınıfı) → Linux motoru (Docker) → Doğrula → Teslim.
Katmanlar: Arayüz, Router, Nöron kaydı, Dağıt-topla, Motor, Etik kapısı.
Klasörler: api/ router/ neurons/ orchestra/ motor/ gate/ data/ ui/
Stack (öneri, onaysız): Python async, FastAPI, vLLM/llama.cpp, Qwen4-35B-A3B→LoRA, Docker, Redis, Postgres+pgvector, Playwright.
Fazlar: 1 MVP (1–2 ay, 4–5 nöron, Linux motor v1, gate v1, web UI) · 2 LoRA + 20 nöron + tarayıcı/görme + regresyon · 3 yüzlerce nöron, dağıtık motor, çok kullanıcı · 4 distilasyon, mobil, eklenti pazarı.
MVP ölçüt: plan doğruluğu ≥%95, aynı prompt=aynı plan, 10 görev <60 sn, onaysız yıkıcı komut 0.

## Motor: 5 platform (Arda'nın şartı, 2026-12-07: Android, iOS, Linux, macOS, Windows'ta çok stabil)
Tek çekirdek + ortak komut dili + platform adaptörleri + her cihazda motor ajanı (WebSocket/gRPC + mTLS).
iOS kısıtı: serbest kabuk yok; kendi uygulama (App Intents) + Mac üzerinden simctl/XCUITest.
Kararlılık: yetenek pazarlığı, tekil komut ID, timeout+2 tekrar, heartbeat, tek Sonuc yapısı, 5'li CI matris sözleşme testleri, etik kapısı merkezde.
Sıra: Linux → macOS → Windows → Android → iOS.
