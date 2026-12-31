# r/homeassistant Post Draft

Nicht committen — nur fuer dich als Vorlage.

---

## Titel-Optionen (eine waehlen)

1. **"HA-AHPT: remote access for Home Assistant without open ports, VPN, or a third-party cloud (uses any WebDAV account + Noise IK)"**
2. "I built a Home Assistant remote integration for people who can't or don't want to use Nabu Casa, port-forwarding, or a VPN"
3. "Zero-open-ports Home Assistant remote via a WebDAV dead-drop + end-to-end Noise IK encryption"

Ich wuerde **(1)** nehmen -- sagt sofort was es ist, wen es anspricht, und mit welcher Technik.

---

## Body

Hi r/homeassistant,

For the last few weeks I've been building **HA-AHPT**, a Home Assistant integration + Android app for remote access that doesn't need any of the usual tradeoffs.

**The problem I wanted to solve for myself**

I live behind CGNAT / DS-Lite, so classic port forwarding isn't available. Nabu Casa works great but requires a subscription and routes through their infrastructure. VPNs mean another always-on server or tying the phone to a specific router. I wanted something that:

- Needs no inbound connection to my home
- Needs no third-party cloud account
- Doesn't let any provider read my Home Assistant data

**The approach**

HA-AHPT uses an asymmetric polling tunnel through any WebDAV account you already own (GMX, mailbox.org, Nextcloud, your own server). The HA integration polls a specific directory on that WebDAV. The phone drops encrypted request files there. HA picks them up, handles the request, drops an encrypted response file back. Phone fetches it.

All traffic between phone and HA is **end-to-end Noise IK encrypted**. The WebDAV host (GMX etc.) only ever sees two short ciphertext blobs per request and never learns the content. If you self-host the WebDAV on Nextcloud, you're the only party with any access.

**What's in the box today**

- HA integration (Python, via HACS)
- Android companion app (Kotlin)
- QR-code pairing with auto-pair over LAN (no manual pubkey copying)
- Dashboard mirror: the app shows the same rooms and entities as your HA default dashboard, with local rename support
- Direct switch dispatch (no fragile alias list to maintain)
- Sensor values, adaptive polling with night-pause, in-app update checker

**What it's not**

- Not a Nabu Casa replacement for voice, Alexa/Google integration, backups, remote config, or any of the convenience features. It's purely a thin remote client.
- Not real-time: a request round-trip is roughly 2-5 seconds depending on how often the integration polls. Fine for switching lights, checking sensors, running scenes. Not for live video or snappy automations.
- Still beta: works on my setup, only one "real user" (me) so far. Expect bugs.

**Links**

- Repo + integration: https://github.com/Innobytix-IT/homeassistant-ahpt
- Protocol spec (separate project): https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel
- HACS default-store PR: https://github.com/hacs/default/pull/17818  (pending review -- until merged, install via Custom Repository)
- License: AGPL-3.0

Happy to answer questions. If you try it, please open issues for anything that breaks -- early feedback is gold right now.

---

## FAQ-Spickzettel fuer die Kommentare

Haeufige Fragen auf r/homeassistant und was ich antworten wuerde:

### "Why not just use Nabu Casa / Tailscale / WireGuard?"
Use them if they fit. HA-AHPT is for people who can't (CGNAT and no VPS budget for a WireGuard hop) or don't want to (no interest in a Nabu Casa sub or managing yet another always-on service). Different trade-off, not a replacement.

### "This sounds slow"
It is. ~3 second round-trip in my setup (GMX WebDAV). Fine for switching, status checks, scenes. Not for live streams. If you need snappy, use something else.

### "Why would I trust GMX / <provider> with this?"
You wouldn't -- that's the point. Everything is Noise-IK-encrypted end-to-end. The provider sees two random-looking ciphertext files per request. They cannot read commands, state, or anything else. They can at worst drop packets or correlate timings. Same threat model as Signal using Google Push Services as transport.

### "What's the protocol?"
Spec: https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel -- runs on top of any transport that lets both sides put and get blobs (WebDAV today, S3 / Google Drive / even a guestbook form possible). Noise IK handshake on top for E2E.

### "Does it support ..."
Today: switches, lights, sensors, basic entities via the default dashboard's original-states strategy. Cover / Climate / Scene coming. If you have a specific entity type that matters to you, open an issue.

### "iOS version?"
Not yet. Android first because that's what I use. If anyone wants to kick off iOS -- the protocol is documented, PRs welcome.

### "Why asymmetric polling and not WebSockets through Cloudflare Tunnel?"
Cloudflare Tunnel is excellent and solves the same CGNAT problem. The reason I built this anyway: it's an extra piece of infrastructure to trust and maintain. HA-AHPT only needs an email account you already have. Different taste, not better.

---

## Timing-Tipps

- **Nicht posten vor** die HACS-default-PR durch ist (sonst musst du in 10 Kommentaren erklaeren wie man es ueber Custom Repo installiert).
- **Posten moeglichst** Dienstag/Mittwoch morgens US-Zeit (dann ist die Sub am aktivsten).
- **Keine Links auf dich selbst** im ersten Kommentar -- Reddit-Filter.
- **Bereit sein**, 48 h lang aktiv zu antworten.
