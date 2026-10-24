# Proje durumu — 24 Ekim 2026

İki repo, tek sistem:

| Repo | Ne | Nerede çalışır |
|---|---|---|
| `bootcamp-planner` | 54 haftalık planın **kaynağı** (Python). Artifact sayfası, PDF, Mac hafta klasörleri ve studyhub verisi buradan üretilir. | Mac (ya da herhangi bir Python 3.11+ ortamı) |
| `studyhub` | Canlı çalışma paneli: plan + ders programı + LMS + Outlook + özetler + hoca dosyalarından konu anlatımı PDF'leri. | Windows Server VDS (Docker'sız) |

Veri akışı: `bootcamp-planner/export.py` → `studyhub/data/weeks.json` + `university.json` → VDS'te `python -m app.seed` → veritabanı.

---

## 1. Bootcamp planı (bootcamp-planner)

**Kapsam:** AI-free, 40 içerik haftası + 14 üniversite kamp haftası = 54 takvim haftası. **23 Ekim 2026 (Cuma 21:47) → 31 Ekim 2027** (23 Ekim 2026, Kaan: "matematik L1, L2 8.3'e kadar geldim, gerisini yapamadım; şu an baştan başlat": kamp yeniden sıfırdan, yalnızca Matematik I'de hocanın Ders 1'i ve Ders 2'nin 8.2'ye kadarı bitti sayılır. Matematik I kampı artık hocanın ders notu sırasıyla ve Türkçe konu anlatımı PDF'leriyle ilerler (`uni_sync.MATH_LECTURES`: Ders 2'nin kalanı → Ders 3–7 → zincir kuralı/kapalı türev); ders sonu deneme = örnek vize MIDTERM_2. Şablon CAMP_CLASS_START artık Cuma başlar; plan_version `2026-10-23-vize-kampi` eski bitti/notlu görevleri siler (reset_progress). Önceki başlangıç: 21 Ekim 2026, Kaan: "hiçbir telafi yapmadım, sistemi tamamen sıfırla; 21 Ekim 18:30 vize kampı başlıyor, CS 1011 dahil sıfırdan; ders ders ilerle, bir ders bitmeden diğerine geçme; Outlook'ta vize konusu duyurusu varsa ona göre". Telafi kuyruğu ve DONE_BEFORE_START kalktı. Plan güz vize kampıyla başlar (takvim haftası 4, şablon CAMP_CLASS_START: Pzt–Sal plan dışı, Çarşamba 18:30'dan itibaren). Kamp kuyruğu (uni_sync.camp_queue_days): ders ders, her dersin vize konuları W1/W2–W7 (CS 1001 Lists'e kadar) sıfırdan öğren → çözümlü örnek → soru/kod, ders sonunda kapalı kitap deneme; 91 görev, ardından 8 Kasım'a kadar sınav öncesi tekrar turları. Sıra uni_sync.vize_order: VIZE_DATES (OBS vize programı) girilince sınavı önce olan ders önce; şimdilik Matematik I → Fizik I → Fizik II → CS 1011 → CS 1001 → İngilizce. Her görev 60 dk + 15 dk mola, günün boş saatlerine (day_clock.free_slots; ilk gün 18:30'dan, yemek molasız). Bitmeyen kamp görevi (role "camp") ertesi günün başına gelir, böylece ders sırası kaymaz. Bootcamp başlamadan kamp 'koruma' blokları üretilmez. Bootcamp Hafta 1 = 9 Kasım. studyhub worker exam_scope_pending: sınav kelimesi geçen mailleri modele bir kez sorar, ders/tarih/konuları maile yazar ve sabit not açar; kamp görevinde 'Hocanın sınav duyurusu' kutusu ve o dersin o haftasına ait LMS dosyaları görünür. camp_thu şablonu düzeltildi: Perşembe 09–11 Matematik dersi var. Her görevin saati var; Kaan Bugün ekranından değiştirebilir (Block.clock_user). Ödev takibi studyhub'dan kaldırıldı (Kaan, 21 Ekim 2026: ödevleri buradan takip etmeyecek; Ödevler sekmesi, Bugün'deki ödev listesi ve ödev üreten worker adımları yok, eski kayıtlar tabloda duruyor). İki lab dönüşümlü, ikisi de iki haftada bir: Fizik I Lab (Pzt) 5, 19 Ekim, 2 Kasım …; Fizik II Lab (Per) 1, 15, 29 Ekim …; Hafta sekmesinden ayrı ayrı düzeltilebilir. Resmi tatilde ders/lab gösterilmez.) CS 1001 dersi syllabus'tan bir hafta önde; konular uni_sync.CS1001'de, ders kartından haftalık konu düzeltilebilir (topic_override).
Toplam ≈ 788 saat deep work · 606 egzersiz · 129 problem · 22 assignment · Web App 1 + Capstone · 10 checkpoint.

| Ay | Konu | İçerik haftaları |
|---|---|---|
| 1–2 | Python ve programlama temelleri (MIT 6.100L) | W1–8 |
| 3 | C ve bilgisayarın alt katmanı (CS50) | W9–12 |
| 4 | Veri yapıları ve algoritmalar | W13–16 |
| 5 | Ayrık matematik (6.042J) + Nand2Tetris | W17–20 |
| 6 | Shell, Git, process, debugger, araçlar | W21–24 |
| 7 | Ağ, HTTP, PostgreSQL | W25–28 |
| 8 | HTML/CSS/JS, DOM, fetch | W29–32 |
| 9 | Yazılım mühendisliği (test, tasarım, API, doküman) | W33–36 |
| 10 | Bağımsız capstone | W37–40 |

**Kamp kuralı (3.70 GPA hedefi):** vize/finalden 2 hafta önce bootcamp tamamen durur, sınav dönemi bitene kadar yalnızca üniversite. Kamplar: 19 Eki–8 Kas · 21 Ara–17 Oca · 29 Mar–18 Nis · 24 May–20 Haz. Kampta günde 3–4×90 dk üniversite + 20 dk bootcamp retrieval (kod yok). Fazlar: konu özeti → soru çözümü → deneme/sınav → son tekrar.

**Üniversite katmanı:** LMS'ten çekilen syllabus'lar (`university/`), üni haftası ↔ takvim eşlemesi, not ağırlıkları, akademik takvim/tatiller. Her üniversite çalışma bloğunda o haftanın **Türkçe videosu** linkli (`tr_videos.py`):
MATH1001 → BUders Calculus-1 · PHYS1001 → Rehber Mühendis Genel Fizik I (+ Mekanik Şeyler) · PHYS1002 → Rehber Mühendis Genel Fizik II · CS1011 → Abdullah Erhan Akkaya · ENEN1001 → Hüseyin Demirtaş · CS1001 → bootcamp'in kendisi.

**Üretilen çıktılar:**
- Artifact (claude.ai, v8): `https://claude.ai/artifact/QQ7UwPMkA6fzi3DSDY3US9` — "Bu haftaya git", lab haftası anahtarı, tarayıcıda tutulan işaretler.
- PDF v2 (574 sayfa) — Mac'te `~/bootcamp/PROGRAM_v2_kamp.pdf`.
- Mac `~/bootcamp/`: `week01–40/` ve `kampNN/` klasörleri (PLAN.md, notes.md, review.md, exercises/, problems/), VS Code AI-kapalı ayarları, `_setup/make_weeks.py`.

**Bilinen eksikler / kararlar:**
- [ ] **Yaz sıkıştırması kararı:** evet → program ~19 Eylül 2027'de biter, yaz haftaları ~27 saat; hayır (şu an) → 31 Ekim 2027, yaz ~22 saat.
- [ ] **Bahar dönemi (Şubat 2027):** OBS programı ve bahar syllabus'ları gelince `uni_sync.py` + studyhub `university.json` güncellenir; bahar kamplarında ders isimleri şu an genel.
- [ ] PHYS1002'nin LMS'te syllabus'u yok → haftalık konular Serway sırasına göre **tahmini**.
- [ ] Rehber Mühendis Fizik I playlist'inin 101–141. video id'leri alınamadı (ilk 100 var; dönme konusu için Mekanik Şeyler kullanılıyor).
- Kaan'ın isteği: plan dönem sonuna kadar **dondurulmuş**; yalnızca hata düzeltmesi.

## 2. studyhub

**Yapılanlar (kod hazır, test edildi):**
- **24 Ekim 2026 (Kaan: "notları ve maile bağlanmayı da kaldır, LMS ve maile bağlantı tamamen kalksın; sadece ders programı ve kaçta yapacağım olsun"):** panel yalnızca Bugün + Hafta. LMS taraması, mail (Outlook/IMAP), model çağrıları (özet, konu anlatımı, sorular, sınav kapsamı) ve Notlar/Sorular sekmeleri kaldırıldı; worker servisi boşta bekler. Aşağıdaki LMS/mail/model maddeleri geçmiş kayıttır.
- Flask + SQLAlchemy 2 + vanilla JS; 2 sekme: Bugün / Hafta (Ödevler 21 Ekim, Sorular/Notlar 24 Ekim 2026'da kaldırıldı). Ders kartı: sınıf, o haftanın syllabus konusu, LMS'teki son materyal + özeti, katılım tiki. Bootcamp bloğu: adımlar, linkler, konu özeti, bitti kutusu.
- **Konu anlatımı v2 (8 Ekim 2026):** Kaan'ın isteğiyle anlatım komutu değişti: konu eksiksiz ve sıfırdan anlatılır (her sembol açıklanır, benzetme, "neden", ara adımları yazılı örnekler, sık karışanlar, sınavda nasıl sorulur, cevaplı "Sıra sende"). `explain.VERSION` değişince worker bütün anlatımları bir kez yeniden üretir (en yeni dosyadan başlayarak tur başına 4; eski PDF yenisi gelene kadar açılır, yenilenen için yeni not düşülmez).
- **Konu anlatımı v3 (9 Ekim 2026):** Kaan v2'yi "slayt çevirisi gibi" buldu, sohbetteki anlatımı anlıyor. Komut artık her kavramda somut durum (para, sayaç) → kural → hemen orada adım adım örnek → "Kontrol:" → neden çalışıyor → formül en son → "Dikkat:" sırasını istiyor ve sohbetteki anlatımdan kısa bir üslup örneği içeriyor; örnekleri başka bölüme ertelemek yasak. Ayrıca PDF hatası düzeltildi: VDS'teki Arial'de ⁻ ₙ ₋ ⁱ glifleri yok ve fpdf2 bunları sessizce atlıyordu ("2⁻¹" PDF'te "2¹" görünüyordu); fontta olmayan üs/alt indis dizileri artık 2^(-1), d_(n-1) diye yazılıyor (`explain.fit_scripts`).
- **Sorular sekmesi (8 Ekim 2026):** her hoca dosyası (PDF/slayt) için model 15 pekiştirme sorusu üretir (5 hatırla, 6 çoktan seçmeli, 4 uygula; cevap + kısa açıklama). Kaynak: dosya metni → yoksa konu anlatımı → yoksa slayt görselleri. Worker her turda en yeni 3 dosyayı işler (`quiz_pending`, konu anlatımından sonra); panelden "15 soruyu şimdi üret" ile beklemeden üretilir. Ödev/quiz/sınav adlı dosyalardan soru üretilmez (notlu iş). Çoktan seçmeli sunucuda puanlanır; diğerlerinde cevabı göster → Bildim/Bilemedim. "Baştan çöz" cevapları siler. Bootcamp haftalarının soruları **modelsiz**, plandan (konular + Mastery Gate); cevap haftanın resmi kaynağında. Tablo `questions`, `LmsItem.quiz_status`.
- **Model sağlayıcı Gemini (9 Ekim 2026):** Claude API kredi uyarısı verdi; Kaan ücretsiz Gemini katmanını seçti (gönderilen materyal/mail Google'ın ürün geliştirmesinde kullanılabilir, dakika/gün sınırı var; Kaan kabul etti). Bütün model çağrıları `worker/llm.py`'den geçer: `LLM_PROVIDER` (boşsa hangi anahtar varsa, ikisi de varsa gemini), güçlü model (anlatım, sorular) `GEMINI_MODEL`, hızlı model (özet, mail, ödev) `GEMINI_MODEL_SMALL`, istekler arası en az `GEMINI_MIN_INTERVAL_S` (7) sn. 429 gelince o model bekletilir (sunucunun önerdiği süre, en az 60 sn; günlük kota bitince 1 saat), işler sonraki turda kaldığı yerden devam eder. Sınır yüzünden sınıflandırılamayan mailler yine kaydedilir (`category` boş), `classify_pending` sonra sınıflandırır. Bağlantı testi: `.venv\Scripts\python.exe -m worker.llm`.
- Kamp haftaları (`Week.kind = camp`), Türkçe video linkleri, takvim sırasıyla ileri/geri gezinme.
- Worker (15 dk): LMS tarama (HTML scraping), dosya metni çıkarma, model özetleri (Gemini; `worker/llm.py`), Outlook (Graph, device code), **hoca dosyalarından Türkçe konu anlatımı PDF'i** (metin yoksa slayt görselleri → vision).
- Windows desteği: waitress (`serve.py`), python-dotenv, `install.ps1`, `services.ps1` (NSSM), `update.ps1` (güvenli güncelleme, hata olursa servisleri eski kodla açar), `doctor.ps1` (maskeli teşhis raporu), `/healthz`.
- Test edilenler (bulutta, SQLite ile): seed (54 hafta / 1159 blok), API uçları, auth, waitress, healthz, doctor, şifre maskeleme, PDF üretimi, 4 PowerShell scriptinin sözdizimi.

**Gerçek ortamda doğrulananlar (2 Ekim 2026, VDS):**
- PostgreSQL 16 (`initdb --locale=C`, `C:\pgdata16`), Python 3.12.10, NSSM; servisler `StudyhubWeb`, `StudyhubWorker`, `postgresql-x64-16` çalışıyor, `/healthz` 200.
- Seed: 54 hafta / 1159 blok. Saat dilimi "Turkey Standard Time" (+ `tzdata`).
- LMS sunucudan giriş çalışıyor (SSL için `truststore`). PostgreSQL'in reddettiği NUL bayt ve VARCHAR taşmaları `app/db.py`'de merkezi olarak temizleniyor. LMS saatte bir taranıyor (`LMS_INTERVAL_MIN=60`, gece 00–07 arası tarama yok, istekler arası 1.5 sn); durum `sync_log` tablosunda tutuluyor, canlı logla doğrulandı.
- Erişim: Tailscale → https://studyhub.tail815e76.ts.net (yalnızca tailnet; telefon ve Mac çalışıyor). Mac'te Tailscale yalnızca OpenVPN kapalıyken çalışıyor.
- Otomatik güncelleme: `StudyhubAutoUpdate` görevi (SYSTEM, 5 dk) `main`'i salt-okunur fine-grained token ile kontrol eder, yeni commit'te `update.ps1`'i çalıştırır; log `logs\autoupdate.log`. PR #3 ile uçtan uca denendi.

**Açık işler:**
- [ ] Mail: okul tenant'ı Graph'a "admin approval" istedi (3 Ekim 2026). Plan B: Outlook kuralı → ayrı Gmail → IMAP (`worker/imapmail.py`); yönlendirme denendi ve çalışıyor, `.env`'e `IMAP_USER`/`IMAP_PASS` girilince canlıya geçer.
- [x] `ANTHROPIC_API_KEY` canlı (3 Ekim 2026, workspace'e bağlı anahtar). 9 Ekim'de kredi uyarısı → Gemini'ye geçiş.
- [ ] `GEMINI_API_KEY` VDS `.env`'ine girilecek (dosyadan, konsola yapıştırmadan); `python -m worker.llm` ile doğrulanacak, ilk Gemini anlatımlarının kalitesine bakılacak.
- [ ] Tailscale'de VDS (`studyhub`) için key expiry kapatılmalı.
- [ ] Program tam çalışınca planlanan büyük düzenleme turu.

**Çalışma döngüsü:** Claude değişikliği yapar ve PostgreSQL 16 + Python 3.12 ile test eder → PR açar ve linkini thread'e atar → Kaan merge eder → VDS en geç 5 dk içinde kendini günceller. Sorun olursa `deploy\windows\doctor.ps1` çıktısı (şifreler maskeli). Token yenilerken: tokenı Notepad'le `Desktop\gh.txt`'ye kaydet → `autoupdate-setup.ps1 -TokenFile "$env:USERPROFILE\Desktop\gh.txt"` (konsola yapıştırma tokenı bozabiliyor).

## 3. Değişmez kurallar
- Bootcamp **AI-free**: hiçbir asistan bootcamp egzersizini/problemini çözmez; yalnızca yön gösterir. studyhub'daki model çağrıları yalnızca üniversite materyali ve mailler içindir.
- Şifreler (LMS, DB, API anahtarı) yalnızca VDS'teki `.env`'de; sohbete, loglara, repoya girmez.
- Kaan öğreniyor: her değişiklikten önce ne/neden/hangi kavram (kısa, Türkçe); sonunda "What you should understand". Hata ayıklama: belirti → hipotez → kanıt → kök neden → en küçük düzeltme → doğrulama.
- Yıkıcı komut (silme, DROP, reset --hard) önce sorulur.
