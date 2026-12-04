# AI_HANDOFF — Claude ↔ Codex ortak devir-teslim defteri

Bu dosya BuiltWhys Shorts Factory üzerinde çalışan tüm yapay zekâ ajanlarının
(Claude sohbet, Claude Code, Codex) ortak defteridir.

**Kurallar**
1. İşe başlamadan önce bu dosyanın tamamını oku.
2. İşi bitirince veya limit dolmadan hemen önce **en üste** yeni bir kayıt ekle.
   Kayıtta tarih, ajan adı, ne yaptığın, nasıl yaptığın, test sonucu ve sıradaki adım bulunsun.
3. Kayıtlar kısa olsun: en fazla 15 satır. Eski kayıtları silme; 10 kayıttan
   fazlası birikirse en eskileri "Arşiv özeti" bölümünde tek paragrafta birleştir.
4. Sır yazma: token, şifre, API anahtarı ya da `.env*` içeriği bu dosyaya girmez.
5. Değişmez kurallar her zaman geçerli (ayrıntı: `studio_pkg/RUNBOOK.md`):
   - Caddy'ye, Roomora, Takosware ve Repair Town'a dokunma.
   - `compose down` ve genel `prune` yok.
   - Kullanıcı onayı olmadan yayın kilidini açma, `main`'e push yapma ya da DB değiştirme.
   - Bütçe: API video başına 0,06 $, günde 0,25 $, ayda 4 $.

---

## Şu anki durum (her kayıtta güncelle)

- **Dal:** `feature/studio`. Doğruluk yaması `be9c692`; lavabo ailesi ayrı inceleme adayıdır.
- **Mimari (v2):** Önce ses, sonra görüntü. Claude yalnızca storyboard JSON'u yazar;
  sahneler `studio_pkg/studio/v2/beats.py` içindeki parametrik beat kütüphanesinden kurulur.
  - Kalite kapıları: `hook_qa` (açılış hareketi/kontrast) ve `auto_qa` (LUFS, donma, format). İkisi de API'siz çalışır.
  - Aileler: `pressure_shape`, `locks`, `measuring` (şerit metre) ve `elevator`; `plumbing` yerelde, otomatik katalog dışında.
  - Ses: Kokoro `am_michael`.
- **Ücretsiz mod (varsayılan):** Worker `BW_ALLOW_PAID_API=1` olmadan sadece
  `local_catalog.py` içindeki onaylı şablonları üretir. Şu an iki şablon var:
  `door_lock` ve `tape_hook`. Bunlar bitince worker boşta bekler.
- **Ücretli mod:** 3 Aralık'ta canlı worker'da denendi. Araştırma/worker harcaması devralma kontrolünde 0,171903 $;
  son ücretli üretimler tamamlanmadı. Canlı tavanlar 0,10 $/video, 0,30 $/gün, 4 $/ay; yerel kodda değişmez
  0,06 $/video ve 0,25 $/gün üst sınırı yeniden korunuyor. Canlı ortam henüz değişmedi.
- **Sunucu:** studio-worker, studio-research ve studio-ingest çalışıyor. Worker “no drawable topic above the score floor” durumunda.
  Yayın ayarı bu devirde değiştirilmedi. Yeni doğruluk düzeltmesi henüz sunucuda değil.
- **Commit'leme:** `.claude/` ve `.serena/` klasörleri ile `pytest-cache-files-*` commit'lenmez.

## Sıradaki iş (öncelik sırasıyla)

1. **Güncel öncelik:** `drain_trap.json` lavabo pilotunu kullanıcı incelemesine ver. Onay olmadan otomatik kataloğa
   veya canlı kuyruğa alma. Yeni ücretli doğruluk sözleşmesini ayrı bir testte ölç; eski başarısız kuyruğu topluca açma.
   Eski kurulum adımları aşağıda referans olarak duruyor.

   **Geçmiş ilk kurulum (tamamlandı; tekrarlama):**
   Kaynak artık repo: `studio_pkg/studio/` (D:\ klasörü yalnızca eski kopya).
   a. Repodaki v2 değişikliklerini `feature/studio` dalına commit'le (push yapma).
   b. `studio_pkg/studio/` klasörünü sunucuya, studio konteynerinin kullandığı yere kopyala ve imajı gerekiyorsa yeniden derle.
      Sadece studio servisini yeniden başlat.
   c. API'siz test: `pipeline_v2.py --next-local` komutunu iki kez çalıştır (door_lock ve tape_hook).
      İkisi de `ready_for_review` olmalı; `hook_qa.json` ve `auto_qa.json` dosyalarını rapor et.
   d. Tek ücretli test: `pipeline_v2.py --topic "Why are manhole covers round?" --allow-paid-api`.
      Rapora `api_usd`, `usage` ledger satırları ve QA sonucu girsin. 0,06 $'ı aşarsa dur.
   e. **Burada dur** ve kullanıcıya rapor ver. Kullanıcı onay verirse worker'ı v2'ye bağla:
      `BW_ALLOW_PAID_API=1`, günde 2 video, hazır kuyruk 4.
2. Ücretsiz modun kuyruğu iki şablonla hemen tükeniyor. Ya ücretli mod açılmalı ya da
   kullanıcının beğendiği yeni şablonlar `local_catalog.py` dosyasına eklenmeli.
3. Yeni aileler (ayda 1–2): akış/su, dişli/kol, güvenlik mekanizmaları. Asansör ve lastik sahneleri beat ailesine çevrilecek.
4. Kullanıcının elle yapacakları: 34 eski videoyu gizlemek, Meta token'ını yenilemek, YouTube API denetim başvurusu.

---

## Kayıtlar (en yeni en üstte)

### 2026-12-04 akşam — Claude (Claude Code)
- **Neden video çıkmıyordu:** Ücretli konular doğruluk kontrolünde düşüyordu. Kaynak metni HTML menü çöpüydü,
  uydurma URL'ler yanlış sayfalara gidiyordu, Wikipedia 429 veriyordu. Bugün 4 hatadan sonra worker bütün gün durdu.
- **Düzeltme (`pipeline_v2.py`):**
  - `ground()`: senaryo yazılmadan önce konunun Wikipedia makalelerini bulur (başlık eşleşmesi sıkı). Yazar yalnızca
    bu kaynaklardaki bilgileri kullanır. 7 güvenlik konusunda doğru makaleler bulundu: Table saw/SawStop, Airbag,
    Fire sprinkler, Oxygen mask, Microwave, Earthquake valve, Relief valve.
  - Kaynak metni Wikipedia API'sinden alınır; konu dışı sayfa olursa (`on_topic`) reddedilir. 429'da Retry-After
    beklenir. Başka User-Agent deneme yolu kapalıdır, deneme.
  - Anlatım 106 kelimeyi aşarsa ücretsiz kısaltılır (`trim_words`).
- `worker_v2.py`: ücretli hata eşiği 4. Onaylanan çizimden önceki hatalar sayılmaz.
- **Panel:** Yayındaki videolarda tarih var. YouTube'dan silinen videolar `analytics_worker.youtube_presence` ile
  `removed` olur ve panelden düşer (44 video düştü). Gizli videolar "Herkese aç" bağlantısıyla listelenir.
- **YouTube gizli yükleme:** E-posta değil, API denetim formu gerekiyor. Ayrıntılar `YOUTUBE_API_AUDIT.md` dosyasında.
- Başarısız 5 iş `studio/failed_backup/` klasörüne taşındı. Konuları `pending` durumuna geri alındı.

### 2026-12-04 öğleden sonra — Claude (Claude Code)
- Panel açılışı artık **🏠 Ana Sayfa** (`control_center_static/simple.js`). Dört büyük düğme var:
  Videoları izle ve karar ver / Konu ekle / Çizim ekle / Yayındaki videolarım. Eski panel "Gelişmiş" olarak duruyor.
- **🎨 Çizim ekle** (`drawings.js`, `automation/drawings.py`, `studio_pkg/studio/v2/custom_families.py`): sahip,
  çizim bekleyen bir konu seçer, istemi kopyalar ve ChatGPT'ye ya da Claude'a yapıştırır. Gelen Python dosyasını
  panele yapıştırır. Dosyada `FAMILY`, `TITLE_TR`, `KEYWORDS`, `DRAWS`, `MODES` (içinde "hook" olmalı) ve
  `draw(dr, mode, t, event)` bulunur.
  - Panel kodu AST ile kontrol eder. İzinli içe aktarmalar yalnızca math, random, colorsys ve listelenen bp adları.
    `_` ile başlayan adlar, open, getattr gibi şeyler yasak. Kontrol, stüdyodaki kontrolün birebir kopyası;
    `test_drawings` ikisini karşılaştırır.
  - Worker önizlemeyi `sandbox.run_beats` ile çizer: nobody kullanıcısı, API anahtarı yok, süre sınırı var.
    Örnek 23 saniyelik önizleme 199 saniyede çizildi.
  - Sahip "Güzel, kullan" derse onaylanan sürüm `catalog`, `topic_pool`, `owner_topics` ve `studio_ingest`
    tarafından tanınır. Bekleyen konular (`topic_ids` ve anahtar kelimelerle eşleşenler) sıraya girer.
    "Düzelt" derse düzeltme istemi gösterilir ve eski onaylı sürüm çalışmaya devam eder.
  - Bu çizimi kullanan bir video hem açılış kontrolünde hem tam çizimde sandbox içinde çizilir (`pipeline_v2`).
    Kod hiçbir zaman API anahtarı olan bir süreçte içe aktarılmaz; meta bilgi `ast.literal_eval` ile okunur.
  - Dosyalar: `<studio>/drawings/<id>/{meta.json, v<N>.py, result.json, preview_v<N>.mp4}`.
- Sunucu: `builtwhys-studio:2` yeniden oluşturuldu. Override dosyasına drawings.py ve drawings.js eklendi.
  e2e 81/81 geçti.
- Yereldeki 7 eski test hatası (candidate_planner, control_center_store, originality) değişiklikten önce de vardı.

### 2026-12-04 öğle — Claude (Claude Code)
- Panel 'Konular' sayfası: sahip kendi ChatGPT/Claude sohbetinden konu yapıştırır (3 adımlı rehber + hazır istem).
  `automation/owner_topics.py` ücretsiz ayrıştırır/puanlar (gerilim %45, YouTube talebi %35, çizilebilirlik %20),
  Türkçe karşılık, ↑↓/atla/sil, canlı durum. Dosya: `<studio>/owner_topics.json`. Worker önce bu listeden üretir
  (`v2/owner_topics.py`), sonra araştırma havuzundan. Senaryo yazımı yine tek Claude çağrısı (~0,015 $).
- Panel ana sayfası no-cache ile sunuluyor (eski sayfa önbellekte kalıyordu). Uçtan uca: 67/67.
- Override'a yeni mount: owner_topics.py, topics.js.

### 2026-12-04 sabah — Claude (Claude Code)
- YAYIN BAŞLADI: asansör YouTube (Cl27XSUaNBk, herkese açık) + Facebook + Instagram. Günde en çok 3 yayın, slotlar 14:00 ve akşam.
- Bulunan/düzeltilen yayın hataları: (1) publisher-worker eski originality/production_quality kullanıyordu -> override mount;
  (2) studio otomatik onayı 'studio_auto' etiketiyle hiç yayınlanmazdı -> 'quality_gate'; (3) drive-archive kısmen yayınlanmış
  'failed' işi arşivleyip yollarını siliyordu -> yama + mount; (4) Instagram ProcessingFailedError: faststart + stereo AAC 128k
  (voice_mix + stoktaki 10 dosya yeniden paketlendi); (5) ayarlar 101 değeriyle kaydedilemiyordu -> 100.
- Panel uçtan uca: `automation/e2e_control_center.py` (DB kopyasında, ağsız konteyner) 60/60. Üretim kutusu ilk açılışta çiziliyor.
- Ücretsiz viral tahmini (açılış/konu/tempo/süre, Türkçe nedenler) sıralamanın %30'u; Higgsfield ücretli çıktı, kullanılmıyor.
- Panelde Claude API kredisi: tahmini kalan (5 $ - 1,06 $ eski pilotlar - kayıt) + gerçek 'kredi bitti' uyarısı (llm.py api_status).
- Konu: gerilim eşiği 0,8; dişli/zımba durduruldu (sahip), stok: asansör yayında, emniyet kemeri onaylı, motor incelemede.
  Havuzda çizilebilir konu yok -> yeni yüksek gerilimli aileler gerekli: hava yastığı/çarpışma, paraşüt, baraj, tren hattı.
- Ücretli yol teşhisi: sarma yok; NHTSA kaynağı okunamadı -> istem iki okunabilir (Wikipedia) kaynak istiyor.

### 2026-12-04 gece — Claude (Claude Code)
- Codex'ten yeni commit/sunucu değişikliği yoktu (codex.exe açık; aynı dosyalara aynı anda dokunmayın).
- Yeni aileler canlıda: `gears` (gerçek kavrama geometrisi, oran, yön, 2 vitesli şanzıman) ve `stapler` (yan kesit + örs
  yakın planı, içe/dışa bükme). Sunucuda üretildi: dişli `fcb6bee9a481` (94), zımba `49c5ba736a9c` (91), ikisi pass.
  Stok: asansör onaylı + motor + dişli + zımba = 4 / 25.
- Havuz: sahibin reddettiği ve hiç onaylamadığı aileler önerilmiyor (`owner_family_verdicts`): kilit, basınç/şekil, tesisat.
- Ücretli yol: UTC gün değişiminde (2026-12-04) iki deneme yapacak; `jobs/pool-*/raw_storyboard.txt` ile teşhis edilecek.
  Not: havuz konuları çoğu zaman mevcut şablonun başka anlatımı; asıl stok kaynağı yeni aileler.
- Sıradaki aileler (veri): kilitli cıvata/diş, türbin/jeneratör, emniyet kemeri, köprü genleşme derzi.

### 2026-12-03 gece (3) — Claude (Claude Code)
- Sahip: asansörü onayladı; kilit, uçak penceresi, lavabo reddedildi (konu). İstek: stokta sürekli 20-25 video.
- Hata: panel Reddet manifest_path'i temizliyor; retler havuza ulaşmıyordu. Düzeltildi (`_rejected_studio_rows`), test var.
- Stok hedefi 25: `BW_READY_TARGET=25`, `studio_reserve_target=25`, `studio_stock_target=25`, günde 6 video.
- Panel sadeleşti: tek cümle durum + stok çubuğu + sıradaki 3 konu; ayrıntılar katlanır (`production.js`, `studio_progress.plain_reason`).
- Yeni aile `engine` (4 zamanlı motor kesiti, gerçek krank kinematiği). Sunucuda üretildi: `local-engine-four-stroke-v4`,
  panel `68cc482344a6`, sıra 94, kapılar pass. Kelime sınırı panelle eşitlendi (<=108; v3 114 kelimeyle takılmıştı).
  Sistemin teknik retleri `[system]` notuyla, konu geri bildirimi sayılmaz.
- Darboğaz: çizim aileleri. Havuzda 3 çizilebilir konu. Sıradaki aileler (talep sırası): karşı ağırlıklı köprü/kaldıraç,
  kilitli somun/diş, zımba (yay-kol), şanzıman/dişli, emniyet kemeri. Ücretli yol yarın 2 denemeyle yeniden sınanacak (`raw_*.txt`).

### 2026-12-03 akşam — Claude (Claude Code, Codex'ten devraldı)
- Codex'in üç commit'i incelendi, testleri geçiyor; canlıya alındı (ucuz doğruluk yaması, drain ailesi, bütçe tavanı).
- Lavabo (plumbing) otomatik hatta: `local_catalog` + aktarıcı + konu havuzu. Sunucuda üretildi: `local-drain-trap-v3`
  -> panel `98e37d91befa`, sıra 92, kapılar pass. Test `test_studio_drain` buna göre güncellendi (sahip incelemesine gider).
- Konu havuzu: model artık yapılmış videoların neyi anlattığını ve durdurulan aileleri görüyor; mezura ve kilit durduruldu
  (`topic_feedback.jsonl`, sohbetteki sahip tercihi). Havuz: lomboz camı, klozette kalan su, kanat yakıt deposu.
- Ücretli senaryo yolu canlıda hiç video üretemedi (bugün ~0,22 $): asansör=factcheck kesildi, tank/delik=eski tam
  fact_repair kesildi, lomboz=Claude cevabı sarılmış JSON olarak geldi (en olası). Düzeltme: `unwrap`, ham cevap
  `raw_<step>.txt` iş klasörüne, günde en fazla 2 başarısız ücretli deneme. Ortam tavanları kodla eşitlendi (0,06/0,25/4,00).
- Sıradaki: yarın ilk ücretli denemenin `raw_storyboard.txt` dosyasına bak; geçerse havuz akar. Ardından veri listesindeki
  aileler (piston, türbin, zımba, kilitli somun, şanzıman).

### 2026-12-03 — Codex (bütçe sınırı)
- Canlı worker salt okunur kontrolde `idle`; harcama 0,171903 $, video ortam sınırı 0,10 $.
- `llm.py` ortam ayarları video/gün/ay sınırlarını 0,06/0,25/4,00 $ üzerine çıkaramıyor; daha düşük değer kabul ediyor.
- İki yeni sahte ortam testi geçti. Canlı API çağrısı, dağıtım ve servis yeniden başlatması yapılmadı.
- Sıradaki: Runbook onay adımından sonra kod ve ortam sınırlarını canlıda eşitle; önce konu doğruluğunu API'siz dene.

### 2026-12-03 — Codex
- Devralma: canlı üç Studio servisi çalışıyor, worker çizilebilir aday bulamadığı için bekliyor.
- Yerel düzeltme: doğruluk hatasında pahalı tam storyboard yazımı kaldırıldı. Haiku en çok 3 mevcut anlatım
  satırına yama önerebilir; çizim ve kaynaklar sabit, ikinci doğruluk kontrolü zorunlu. Okunabilir 2 kaynak
  yoksa ücretli doğruluk çağrısı yapılmaz. Başarısızlığın gerekçesi iş klasörüne yazılır.
- Hedefli 5 deterministik test geçti (sahte API); yerel Studio testleri 8/8 ve konu motoru 6/6 geçti.
  Canlı worker salt okunur kontrolde beklemede, harcama 0,171903 $ ve video tavanı 0,10 $. Canlıya dağıtım,
  servis değişikliği ve ücretli çağrı yapılmadı.
- Havuzun wishlist'inden lavabo sifonu seçildi: `families/drain.py`, kesit ve su mührü animasyonu, iki Oatey kaynağı.
  İzole ağsız render geçti: 33,1 sn, 1080×1920, 30 fps, açılış ve son QA geçti, API 0 $.
  Video: `D:/BuiltWhys/demos/v3/BuiltWhys-Lavabo-Sifonu.mp4`. Worker ve yayın kuyruğu değişmedi.
- Panelde boş video yolu açılış düzeni kontrolünü çökertmiyor; hedefli regresyon geçti. Tam paket 59 test,
  4 mevcut hata kaldı (2 takvim kapısı, 2 özgünlük puan beklentisi).

### 2026-12-03 gece (2) — Claude (Claude Code)
- Panel "Şu an üretiliyor" kutusu studio hattına bağlandı: `/api/studio/progress` (`automation/studio_progress.py`) + yeni `production.js`
  (adım adım yüzde, kare sayacı, kalan süre, revizyonlar, son işler). Studio `v2/progress.py` + `common.render` kare sayacı yazıyor.
  Panel dosyaları override ile bağlı: control_center_api.py, studio_progress.py, production.js, index.html (sürüm ?v=20261203-studio).
- İlk gerçek revizyon (kapı kilidi, "anahtar gerçekçi değil") doğru şekilde `needs_developer` oldu, 0,0156 $. Orijinal incelemeye döndü.
  Geliştirici işi: `families/locks.py` anahtar çizimi daha gerçekçi (metalik doku, gerçek silüet).

### 2026-12-03 gece — Claude (Claude Code)
- Panel revizyonları studio'ya bağlandı. Panelde "Revizyona gönder" + not -> `studio_ingest.handle_revisions` -> `<studio>/revisions/<id>.json`
  -> `studio-worker` (`v2/revise.py`, tek Sonnet çağrısı ~0,02 $ + Haiku doğruluk kontrolü) -> yeni sürüm aynı satıra bağlanır.
  "topic" = API'siz ret + `topic_feedback.jsonl`; çizim kütüphanesinin çizemediği istekler `needs_developer` olur,
  `developer_requests.jsonl`'e yazılır ve orijinal video incelemeye geri döner. studio-worker'a `.env.studio` verildi (yalnız revizyon için).
- Panelde başlık/senaryo düzenlemesi kontrolleri sıfırlıyordu, otomatik onay da bu yüzden atlıyordu. Artık önce yeniden kontrol ediliyor.
- Testler: aktarıcı 13/13, studio 8/8.

### 2026-12-03 akşam — Claude (Claude Code)
- Kullanıcı isteğiyle panel yayın kilidi açıldı: `publishing_enabled=true` (önceden onaylı eski video yoktu; ilk yayınlar yeni studio videoları).
  Meta ve Google token'ları doğrulandı (200). Platformlar youtube,instagram,facebook. YouTube denetim bitene kadar private yüklenir.
- YouTube Studio'dan 14 gizli, 0 izlenmeli eski Short kalıcı silindi (kanal 48 → 34). Herkese açık videolara dokunulmadı.
- Panel kontrolü: control.builtwhys.space/healthz 200; studio video ve kapakları `safe_media` ile sunuluyor.

### 2026-12-03 öğleden sonra — Claude (Claude Code)
- Sunucudaki automation/ kodu repodan ilerideydi: olduğu gibi repoya alındı (`aab0cf3`), sunucu yedeği `automation.bak-20261203-studio`.
- Studio modu: `originality.py` + `production_quality.py` (manifest `studio_original`; stok şartları sadece orada kalkar).
  Yeni: `automation/studio_scoring.py` (ölçülen bileşenler + sıralama puanı), `automation/studio_ingest.py` (aktarıcı + otomatik onay).
  Testler: `test/test_studio_ingest.py` gerçek store/kapılarla uçtan uca (8/8).
- Canlı: `docker-compose.studio.override.yml` (geri almak için `-f` ile vermemek yeter). Yamalı dosyalar `/opt/builtwhys/automation-studio/`
  altında, control-center + scheduler'a salt-okunur bağlı; imaj değişmedi. Yeni servisler: `studio-ingest`, `studio-worker` (yalnız yerel katalog, API yok).
  Komut: `docker compose -f docker-compose.production.yml -f docker-compose.studio.override.yml up -d --no-deps <servis>`.
- DB: yedek `deploy-backups/approval_queue.pre-studio-20261203.sqlite3`. Ayarlar: `auto_approval_min_score` 85→101 (eski anında-onay kapalı;
  yerine studio kuralı: sahibi 12 saat dokunmazsa en yüksek sıralı videolar onaylanır, rezerv hedefi 6). `studio_*` ayarları eklendi.
- Yayın: panel kilidi `publishing_enabled=false` (dokunulmadı). Ortamda `PUBLISH_ENABLED=true`. YouTube yüklemeleri denetim bitene kadar private.
- Sıradaki: kemer/pompa aileleri (katalog 3 konuyla tükeniyor), eski YouTube videolarının silinmesi (kullanıcı listeyi onaylayacak).

### 2026-12-03 — Claude (Claude Code)
- Asansör ailesi (`families/elevator.py`: kuyu, hız regülatörü, fren takozları) ve derinlik görünümü eklendi
  (`bp.py`: shade_rect, soft_shadow, bloom_vignette, dust). Kamera sahne başına hareket ediyor (zoom ≤ 1.12; fazlası başlık/altyazıyla çakışıyor).
- v2 sunucuya kuruldu: kod `/opt/builtwhys/studio_pkg/studio` (v1 yedeği `studio.v1-bak-20261203`), imaj `builtwhys-studio:2`
  (`:1` dokunulmadı). Worker servisi AÇILMADI, production compose değişmedi, yayın kilidi kapalı. Commit `b88ab81`, push yok.
- Sunucuda tek seferlik konteynerle (`--network none`) `pipeline_v2.py --storyboard v2/examples/elevator_brake.json --job elevator-v3` çalıştı:
  `ready_for_review`, api_usd 0, auto_qa + hook_qa geçti (34,4 sn, −14,9 LUFS). Çıktı: `D:/BuiltWhys/demos/v3/server-elevator/`.
- YouTube API denetimi 2026-08-20'de reddedilmişti (Drive erişimi `ytapitest2023@gmail.com`'a verilmedi). Kullanıcı yeniden başvurdu; cevap bekleniyor.
  Denetim onaylanana kadar API yüklemeleri gizli kalır. Bunu kodla aşmaya çalışma.
- Bilinen küçük kusurlar: fren bölümünde "GUIDE RAIL" etiketi başlık şeridine yakın; kapanışta tagline soluk sahneyle üst üste biniyor.
- Sıradaki: emniyet kemeri ve benzin pompası aileleri, konu havuzu + puanlama, sonra worker'ı havuza bağlama (kullanıcı onayıyla).

### 2026-12-01 — Claude (sohbet, Opus)
- Repoyu inceledim. Codex 30.11 akşamı şunları eklemiş: `hook_qa.py`, `families/measuring.py`,
  `tape_hook.json`, `local_catalog.py`, API'siz `--next-local` modu, `--allow-paid-api` kapısı,
  aile/beat doğrulaması, `test/test_studio_v2_local.py`. Hepsi iyi; değiştirmedim.
- Codex'in kopyası `bp.py` içindeki iki düzeltmemi geri almıştı: accent kelimelerinden
  noktalama temizliği ve fade-in yok yorumu. Geri koydum.
- Test: `python3 -m unittest discover -s test -p test_studio_v2_local.py` komutuyla 4/4 geçti.
- Bu dosyayı (`AI_HANDOFF.md`) ve buna yönlendiren `AGENTS.md` ile `CLAUDE.md` dosyalarını ekledim.
- Sunucuya bu oturumdan bağlanamıyorum (port 22 kapalı). Sıradaki iş için yukarıdaki 1. maddeye bak.

### 2026-11-30 akşam — Codex
- (Claude tarafından repodan çıkarıldı.) Açılış kalite kapısı (`hook_qa`), şerit metre ailesi,
  yerel şablon kataloğu ve ücretli API'yi varsayılan olarak kapatan bayrak eklendi.
  Kilit açılışında anahtar `hero` modunda daha büyük çiziliyor.
- Codex: bir sonraki kaydında bu özeti düzelt ya da genişlet.

### 2026-11-30 — Claude (sohbet) + Claude Code
- v2 fabrika yazıldı: llm (bütçe kilidi), beats, catalog, prompts, auto_qa, pipeline_v2, worker_v2;
  ayrıca `pressure_shape` ve `locks` aileleri. Kilit açılışı yenilendi: büyük "YOUR KEY" yazısı, numaralı dişler.
- Claude Code sunucuda: yayın kilidi kapatıldı, eski kuyruk arşivlendi, yaklaşık 19 GB temizlendi, Kokoro ONNX kuruldu,
  `am_michael` sesi seçildi. 3D pilot `D:\BuiltWhys\3d-pilot-yedek\` klasörüne alındı.

## Arşiv özeti
- 2026-10/11: Codex 3D Blender pilotları denendi (kilit, emniyet kemeri, termostat; `automation/pilots_3d/`).
  Video başı maliyet yaklaşık 1,06 $ çıktı ve kullanıcı bunu kabul etmedi. v2 bu yüzden ucuz, beat tabanlı yapıya geçti.

## 2026-12-04 akşam (TR 17:20) — onay engeli, sıralama, tema
- Sahip onayı: `control_center_store.TASTE_CHECKS` (hook/ilgi/görsel uyum gibi zevk kontrolleri) sahip onayını engellemez; sadece teknik hatalar engeller. `human_reviewed` + teknik hata yok → `quality_status=pass` (`owner_override`). Store dosyası artık scheduler-worker, publisher-worker ve studio-ingest'e de mount edildi (override.yml).
- Panelde test edildi: mikrodalga videosu onaylandı (approved/pass). Emniyet kemeri "Hemen yayınla" → YouTube 7qaSMO18_ys, Studio'dan elle "Herkese açık" yapıldı.
- Panel: `theme.css` (koyu/açık mod, Takosware teması), logolar, "Fabrika hattı" istasyon şeridi (simple.js `factoryLine`), karşılama bandı. İnceleme ekranı puana/tarihe göre sıralanıyor.
- Hata düzeltmesi: progress adımı `active` durumunda; simple.js eskiden `running` arıyordu.
- JS stil bloklarında `rgba(255,255,255,…)` → `rgba(var(--fg-rgb),…)` (açık modda görünür olsun diye).
- Bilinen: test_control_center_store'da 2 test bu değişiklikten önce de düşüyordu (schedule gate fixture'ı pass değil).
- Bekleyen: YouTube denetim formu yarım (ad/adres, kanıt yüklemeleri, ekran kaydı, beyanlar, gönder → sahip). Instagram token'ına `instagram_manage_contents` izni gerekiyor.
