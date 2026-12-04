# BuiltWhys YouTube API Compliance Audit

Answer sheet and evidence checklist for the official YouTube API Services audit form
(`https://support.google.com/youtube/contact/yt_api_form`). Updated 2026-12-04 for the current "studio" pipeline.
Every statement must stay true; update this file when the product changes.

## Kısaca (sahip için, Türkçe)

- YouTube, denetimden geçmemiş Google Cloud projelerinin API ile yüklediği her videoyu **gizli**ye kilitler.
  Bunu kodla aşmanın yolu yoktur. Tek çözüm bu formu doldurup onay almaktır.
- Formu kanal sahibi kendi Google hesabıyla doldurur. Yanıtlar aşağıda İngilizce olarak hazırdır, kopyala-yapıştır yeterli.
- Onay genelde birkaç hafta sürer ve e-postayla gelir. Onay gelince sunucuda
  `YOUTUBE_API_AUDIT_APPROVED=true` açılır; bundan sonra videolar doğrudan herkese açık yüklenir.
- Onay gelene kadar panelde **📺 Yayındaki videolarım** bölümü gizli videoları listeler. Her birinin yanındaki
  "Herkese aç" düğmesi YouTube Studio'yu açar.

## Project and owner

- API project: the Google Cloud project shown as `BuiltWhys Publisher` (OAuth client `BuiltWhys Publisher`).
- Website / About: `https://control.builtwhys.space/about`
- Privacy policy: `https://control.builtwhys.space/privacy`
- Terms: `https://control.builtwhys.space/terms`
- Data deletion: `https://control.builtwhys.space/data-deletion`
- YouTube channel: `BuiltWhys` (`UC_owbRSmCX1dtpXXN5VX3MQ`).
- Users: one, the channel owner. The Control Center is not offered to anyone else.

## Product description (paste into the form)

> BuiltWhys Publisher is a private, owner-operated production and publishing tool for one YouTube channel, BuiltWhys,
> which publishes original English Shorts explaining how safety mechanisms and everyday machines work. The owner
> chooses the topics. Each video is an original animated technical drawing rendered by our own code (no stock footage,
> no third-party YouTube content). An AI model drafts a short narrated script, which is fact-checked against cited
> public sources (mainly Wikipedia), and a local text-to-speech voice reads it. Every finished video goes to the
> owner's review queue in the Control Center, where the owner watches it and approves, rejects or requests a
> revision. Videos that pass automatic quality and fact checks may be approved automatically if the owner has not
> acted within 12 hours. The tool then uploads approved videos to the owner's own channel and reads the owner's
> channel analytics to report performance.

## API use

- YouTube Data API v3: `videos.insert` (upload), `thumbnails.set`, `videos.list` (status and statistics of our own
  uploads, to detect videos the owner deleted), `channels.list` (`mine=true`), and read-only `search.list` /
  `videos.list` on public videos for weekly topic research (titles and view counts only; nothing is downloaded or
  republished).
- YouTube Analytics API: reports for the owner's own channel only.
- OAuth scopes: `youtube.upload`, `youtube.readonly`, `yt-analytics.readonly`.
- Upload frequency: at most 3 Shorts per day, typically 2. One channel, one user.
- No scraping, view automation, artificial engagement, comment automation or subscriber automation.

## Data handling

- OAuth credentials and API data are stored on a private server (HTTPS, firewall, restricted access, authenticated
  Control Center) and shown only to the owner.
- Data is used only for uploads, duplicate prevention, the owner's performance reports and topic research.
- Data is not sold, used for advertising or shared with third parties.
- The owner can revoke access in Google security settings. A deletion request removes stored OAuth credentials and
  API-derived records within seven days.

## Evidence to attach (fresh screenshots)

1. About page with the product description, privacy link and the official "Developed with YouTube" mark.
2. Privacy policy, terms and data-deletion pages.
3. Google OAuth consent screen showing the three scopes.
4. Control Center home ("Ana Sayfa") and the review screen: video player with Approve / Publish / Reject buttons.
5. Published-videos screen and analytics screen (owner's channel only).

Never attach tokens, client secrets, passwords, `.env` files, terminal output with credentials or database files.

## Before submitting

- The OAuth consent screen is "In production".
- The four policy URLs return HTTPS 200.
- Keep `YOUTUBE_API_AUDIT_APPROVED=false` until Google's approval e-mail arrives.
