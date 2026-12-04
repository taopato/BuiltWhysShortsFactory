# BuiltWhys Studio — kurulum runbook'u (Claude Code için)

Bu paket, BuiltWhys kanalının yeni üretim hattıdır: teknik çizim ("blueprint") stilinde, Kokoro ile
seslendirilmiş, 45–60 sn'lik İngilizce Shorts. Eski stok-klip üreticisinin (producer-worker) yerini alır.
Control Center, scheduler, publisher, analytics, drive-archive, backup korunur.

## Değişmez kurallar
- `.env.automation` içeriğini, token'ları, anahtarları hiçbir çıktıya, loga, commit'e yazma. Sadece değişken adları.
- Roomora, Repair Town, Takosware konteynerlerine ve dosyalarına dokunma.
- Şu işlemlerden önce kullanıcıya ne yapacağını listele ve açık onay al: veritabanı değişikliği (önce yedek),
  toplu silme, Compose yeniden başlatma/servis kaldırma, Docker prune, yayın ayarı değişikliği, main'e push.
- Render ve TTS işleri düşük öncelikte (`nice -n 19`), studio-worker en fazla 3 CPU / 4 GB RAM.
- Sunucudaki kod GitHub'dan farklı olabilir: değiştirmeden önce canlı konteynerdeki kodu esas al.

## Paket içeriği
```
studio/common.py, bp.py        render çatısı: ızgara, çizim yardımcıları, HUD, bölüm başlıkları,
                               karaoke altyazı, göstergeler, kamera, ses efekti sentezi
studio/scenes/*.py             2 hazır örnek video (asansör, lastik) — aynı zamanda Claude'a stil örneği
studio/run_scene.py            sahne modülü -> QA kareleri veya tam render (+SFX)
studio/tts_kokoro.py           satır satır Kokoro seslendirme (kokoro veya kokoro-onnx)
studio/timeline.py             GERÇEK ses sürelerinden zaman çizelgesi (önce ses, sonra görüntü)
studio/voice_mix.py            sesleri yerleştir, SFX'i anlatım altında 8 dB kıs, -14 LUFS, mux
studio/claude_api.py           Claude API + maliyet logu + günlük bütçe tavanı
studio/prompts/*.md            senarist, doğruluk kontrolü, sahne yazarı, görsel QA, metadata, konu planlayıcı
studio/produce_video.py        konu -> senaryo -> fact-check -> ses -> zaman çizelgesi -> sahne kodu ->
                               QA kareleri (Claude görür, düzeltir) -> render -> miks -> teknik kontrol -> metadata
studio/research.py             haftalık: YouTube Data API ile niş outlier'lar + Claude konu önerileri
studio/studio_worker.py        7/24 döngü: kuyruğu dolu tut, tek seferde tek video, nedenli heartbeat
studio/topics_seed.json        ilk 12 konu
Dockerfile, requirements.txt, compose.studio.yml
```
Test edildi (geliştirme ortamında): render çatısı, run_scene, timeline, voice_mix (ducking + -14 LUFS).
Sunucuda ilk kez denenecek: tts_kokoro (sunucudaki Kokoro kurulumuna uyarla), claude_api/produce_video
(Anthropic SDK çağrıları), research (YouTube API).

---

## Aşama 0 — Hazırlık ve güvenlik
1. Repo: `C:\EvArkadasimProje\GitHubRepos\BuiltWhysShortsFactory` içinde yeni dal `feature/studio`; paketi
   `studio_pkg/` altına koy, commit et (push etme). `git status` ile pilot dosyalarının durduğunu doğrula.
2. Paketi sunucuya kopyala: `/opt/builtwhys/studio_pkg/`.
3. **Yayın kilidi:** Control Center'da `publishing_enabled=false` (onay al). Aşama 3'te açılacak.
4. **Meta token:** Kullanıcı Meta tarafında token'ı iptal edip yenisini `.env.automation`'a koyar.
   Sonra (DB yedeği alıp) `events.message` içindeki açık `access_token` geçen 6 satırı maskele; hata loglarına
   `access_token=***` maskelemesi ekle; Drive'daki DB yedeklerinde token olabileceğini kullanıcıya bildir.
5. **Eski kuyruk (kullanıcı kararı: hepsi kalkacak):** DB yedeği al. İncelemede (29) + beklemede (16) olan eski
   işleri `archived` yap (satır silme yok), video dosyalarını sil. Önce listeyi ve kazanılacak disk alanını göster, onay al.
6. **Eski üretici:** `producer-worker` ve `ollama` servislerini durdur/kaldır (onay al). Scheduler'ın eski
   üreticiye bağımlılığı varsa raporla.
7. **Disk:** %87 dolu. Yeni imaj (~3 GB, CPU torch dahil) için yer aç: sadece BuiltWhys'in kullanılmayan eski
   imajlarını listele, onayla sil. Başka projelerin imajlarına dokunma.
8. **Kanal temizliği (kullanıcı kararı):** @BuiltWhys'teki 34 eski videoyu mevcut OAuth ile `private` yap
   (videos.update). Listeyi göster, onay al. Yeni formatın 10. videosu yayınlanınca kalıcı silme ayrıca sorulacak.

## Aşama 0.5 — Sunucu temizliği ve bakım (kullanıcı isteği)

### Temizlik: sadece BuiltWhys/YouTube ile ilgili, artık kullanılmayan şeyler
Önce envanter çıkar ve kullanıcıya tablo halinde göster: öğe, boyut, hangi projeye ait, neden gereksiz.
Bir öğenin sahibi belirsizse SİLME, "belirsiz" diye listele.
- KORU (asla dokunma): Roomora, Repair Town, Takosware'e ait her konteyner, imaj, volume, ağ, klasör, veritabanı,
  Caddy/Nginx yapılandırmasının onlara ait kısımları; `/opt/builtwhys/.env.automation`; approval_queue.sqlite3 ve
  yedekleri; drive-archive/backup çıktıları; `/opt/builtwhys-tools/kokoro-*` (Aşama 1 bitene kadar).
- SİLİNEBİLİR ADAYLAR (onayla): eski stok-klip üreticisinin önbellek/indirilmiş klipleri (Pexels/Pixabay),
  eski render çıktıları ve ara dosyalar, arşivlenen eski kuyruğun video dosyaları, Ollama modelleri ve imajı
  (Aşama 0.6'da servis kaldırıldıktan sonra), BuiltWhys'in eski/etiketsiz Docker imajları ve build cache'i,
  `/opt/builtwhys/storage/3d-pilots` (termostat pilotu; kullanıcıya ayrıca sor, kopya bilgisayarına alınabilir),
  Blender (`/opt/builtwhys-tools/blender-*`, yeni stil 3D kullanmıyor; kullanıcıya ayrıca sor).
- Silmeden önce: toplam kazanılacak alanı göster, onay al, sil, önce/sonra `df -h /` raporla.
- `docker system prune` / `docker image prune -a` gibi genel komutlar YASAK (başka projelerin imajlarını da siler).
  Sadece tek tek, adı/ID'si listelenmiş BuiltWhys öğeleri.

### Loglama
- Tüm BuiltWhys servislerine compose'da `logging: json-file, max-size 10m, max-file 3` (diğer projelerin
  compose dosyalarına dokunma; onlar için sadece öneri raporla).
- Docker daemon varsayılanı (`/etc/docker/daemon.json` log-opts) değişikliği tüm konteynerleri etkiler ve Docker
  yeniden başlatma ister -> sadece öner, kullanıcı açıkça isterse yap.
- Uygulama logları: studio ve worker'lar stdout'a tek satır JSON (ts, service, job, step, level, msg) yazsın;
  token/anahtar maskeleme filtresi ortak yardımcıda olsun.
- journald: `SystemMaxUse=500M` (onayla).
- `/opt/builtwhys/logs/` altında haftalık özet: hata sayıları, üretilen/yayınlanan video sayısı, API harcaması, disk.

### İzleme ve uyarılar
- health-monitor genişlet: disk > %85, RAM swap > 2 GB, studio heartbeat 30 dk'dan eski, art arda 3 başarısız iş,
  günlük API tavanına ulaşma -> Control Center'da uyarı + kullanıcıya bildirim.
- Her BuiltWhys servisine Docker healthcheck.

### Yedekleme
- approval_queue.sqlite3 ve studio/ meta verileri (video dosyaları hariç) günlük yedek, 14 gün sakla, Drive'a da kopya.
  Yedeklerde token olmadığını doğrula.

### Güvenlik (her biri ayrı onayla, mevcut SSH oturumunu kapatmadan test et)
- Güvenlik güncellemeleri: `unattended-upgrades` sadece security kaynakları.
- Güvenlik duvarı: mevcut açık portları ve hangi projeye ait olduklarını listele; UFW kuralını ancak tüm projelerin
  portları doğrulandıktan sonra öner (22, 80, 443 + listelenenler). Yanlış kural Roomora'yı kapatabilir.
- SSH: anahtarla girişin çalıştığını doğrulamadan parola girişini kapatma; fail2ban öner.
- Bu adımların hiçbiri Roomora/Takosware'in çalışmasını kesmemeli: her değişiklikten sonra onların sağlık
  kontrolünü (HTTP 200) yap ve raporla.

## Aşama 1 — İmaj ve duman testi
1. `docker build -t builtwhys-studio:1 /opt/builtwhys/studio_pkg` (nice ile; diğer konteynerleri izle).
2. Kokoro: önce `automation/pilots_3d/thermostat_audio_kokoro.py`'nin Kokoro'yu nasıl yüklediğine bak.
   `kokoro` (KPipeline) ise paket olduğu gibi çalışır. `kokoro-onnx` ise requirements'a `kokoro-onnx` ekle,
   model klasörünü read-only bağla (`/opt/builtwhys-tools/kokoro-model:/models:ro`, `BW_KOKORO_MODEL=/models`).
3. İki hazır sahneyi konteynerde render et:
   `python run_scene.py scenes/elevator_cable_snaps.py --out /data/storage/studio/demo_elevator`
   `python run_scene.py scenes/tire_grooves.py --out /data/storage/studio/demo_tires`
4. Ses denemesi: her demo için 3 ses (`am_michael`, `af_heart`, `bm_george`):
   `python tts_kokoro.py --narration OUT/narration.json --voice V --out OUT/lines_V`
   `python voice_mix.py --video OUT/video_sfx.mp4 --narration OUT/narration.json --lines OUT/lines_V --out OUT/final_V.mp4`
   (Bu iki demo sabit zamanlı olduğu için uzun satırları en fazla 1.12x hızlandırır; sığmazsa çıkış kodu 3 ve
   mix_report.json -> raporla.)
5. 6 videoyu kullanıcının bilgisayarında `D:\BuiltWhys\demos\` altına indir. Kullanıcı sesi seçer -> `BW_VOICE`.
6. Ölç ve raporla: video başı render süresi, CPU/RAM tepe değeri, diğer konteynerlerde gecikme olup olmadığı.

## Aşama 2 — Otomatik üretim
1. Kullanıcı `.env.automation`'a ekler (değerleri sen görme/yazdırma): `ANTHROPIC_API_KEY` (sunucuya özel,
   Console'da aylık limit 25 $), `YOUTUBE_API_KEY` (sadece okuma, research için).
2. `topics_seed.json`'ı `/data/storage/studio/topics_queue.json` olarak kopyala.
3. Tek bir konuyla elle dene: `python produce_video.py --topic "Why are airplane windows round?" --format why`.
   Raporla: adım süreleri, `api_usage.jsonl`'den maliyet, QA döngü sayısı, final video. Kullanıcıya gönder.
4. Kullanıcı onaylarsa `compose.studio.yml`'deki `studio-worker` servisini production compose'a ekle ve başlat.
   Heartbeat: `/data/storage/studio/studio_heartbeat.json` (her durumda nedenli yazılır).

## Aşama 3 — Control Center ve yayın
1. **Adaptör:** `jobs/*/status.json` durumu `ready_for_review` olanları mevcut onay kuyruğuna ekle (mevcut şemaya
   uy; final.mp4, metadata.json, script.json kaynakları, qa.json, api maliyeti). `needs_human` olanlar ayrı rozetle.
2. **Panel sadeleştirme (mobil öncelikli):** "Bugün" (video oynatıcı + Onayla / Reddet / Beklet + başlık/kaynaklar),
   "Takvim", "Performans" (48 saat sonuçları + bu ayın API harcaması). Telefona bildirim (PWA web push veya e-posta).
3. **Sessiz onay:** `BW_SILENT_APPROVAL=false` ile başla: ilk 10 video açık onay ister. Kullanıcı 10'un en az 8'ini
   düzeltmesiz onaylarsa true yap: 24 saat içinde reddedilmeyen video otomatik `approved` olur.
4. **YouTube yayını:** metadata.json'daki başlık/açıklama/etiketler; `selfDeclaredMadeForKids=false`;
   sentetik ses bildirimi için `status.containsSyntheticMedia` alanını kullanıcıya sor (öneri: true).
   - `YOUTUBE_API_AUDITED=true` ise `privacyStatus=public` (kullanıcı otomatik herkese açık yayın istedi).
   - Değilse API videoyu zaten gizliye kilitler: `private` yükle, panelde "Studio'da herkese aç" listesine koy.
   - Denetim formu (https://support.google.com/youtube/contact/yt_api_form) için cevap taslağını hazırla,
     kullanıcı göndersin. Onay e-postası gelmeden `YOUTUBE_API_AUDITED`'ı açma.
5. **Meta (Reels/Facebook):** yeni token ile mevcut publisher; boş dosya yolu hatası (`PosixPath('.')`, 142 deneme)
   için yol kontrolü ve sadece eksik platforma tekrar deneme.
6. Yayın kilidini kullanıcının onayıyla aç.

## Aşama 4 — Öğrenen döngü
- Analytics worker her videonun 48. saatinde izlenme, ortalama izlenme yüzdesi, abone kazanımını
  `/data/storage/studio/performance.json`'a yazar (topic, job, title ile). `research.py` bunu konu seçiminde kullanır.
- Haftalık rapor paneldeki "Performans" ekranında.

## Maliyet ve kaynak beklentisi
- Claude API: video başı tahmini 0,30–0,80 $ (en büyük kalem sahne kodu + görsel QA döngüsü).
  Ayda 30 video ≈ 10–25 $. `BW_DAILY_USD_CAP=1.00` aşılırsa üretim ertesi güne bekler.
- Render: 1080x1920, 30 fps, ~55 sn video, 4 vCPU'da birkaç dakika (2D çizim; GPU gerekmez).
- Disk: iş başına ~30–60 MB; drive-archive yayınlananları arşivleyip storage-cleanup temizlemeli.
