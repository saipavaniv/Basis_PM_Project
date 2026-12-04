# Phase 2 — Cleaning & language report

**Health: 5/5 checks passed**

Reviews cleaned: **110,700** of 110,700 collected · kept for problem analysis: **54,692 (49%)**

Nothing is deleted. Flagged reviews still count for star-rating statistics; flags only decide what the issue finder (Phase 3) reads.

## What was set aside, and why

| category | reviews | share |
|---|---|---|
| empty (stars only, no text) | 0 | 0.0% |
| low information ("good app", "worst", 👍) | 55,985 | 50.6% |
| spam / promotion / gibberish | 54 | 0.0% |
| duplicate — same author again | 747 | 0.7% |
| duplicate — copy-paste across accounts | 4 | 0.0% |
| **kept** | **54,692** | **49.4%** |
| stars ≠ words (flagged, still kept) | 191 | 0.2% |
| personal data masked (phone, email, UPI id, card...) | 6 | 0.01% |

## Per app

| app | reviews | kept | low-info | spam | dupes | avg ★ (kept) | languages (kept) |
|---|---|---|---|---|---|---|---|
| digilocker | 25,500 | 44% | 56% | 0.1% | 0.7% | 2.51 | English 90%, Hinglish 8%, Hindi 1% |
| irctc | 48,900 | 43% | 57% | 0.0% | 1.1% | 2.45 | English 90%, Hinglish 8%, Hindi 1% |
| netflix | 36,300 | 61% | 39% | 0.1% | 0.0% | 3.86 | English 97%, Hinglish 1%, es 0% |

## Languages in kept reviews

Detected per review: Indian scripts by Unicode block, Hinglish (Hindi in English letters) by a lexicon of ~190 unambiguous romanised-Hindi words, everything else by the Lingua detector.

| language | reviews | share | avg confidence |
|---|---|---|---|
| English | 50,920 | 93.1% | 0.75 |
| Hinglish | 2,883 | 5.3% | 0.93 |
| Hindi | 436 | 0.8% | 0.85 |
| es | 88 | 0.2% | 0.90 |
| Marathi | 58 | 0.1% | 0.71 |
| tl | 46 | 0.1% | 0.95 |
| Urdu | 30 | 0.1% | 0.93 |
| Tamil | 29 | 0.1% | 0.94 |
| pt | 27 | 0.0% | 0.94 |
| id | 21 | 0.0% | 0.96 |
| Bengali | 18 | 0.0% | 0.95 |
| de | 17 | 0.0% | 0.97 |

**Examples per language** (kept reviews):

- *Hinglish* — sabse jyada ghatiya app railway ka IRCTC sabse ghatiya app Jaipuri ticket tatkal mein bech lega tab yah ghatiya app apna side chalu karta hai kya maloom Sarkar 
- *Hinglish* — tiket saare dalaal le lete hai aam logo ke liye only buffering
- *Hindi* — सब अच्छा है बस हम जो सीट सेलेक्ट करते है वो नहीं आती है ये बेकार है
- *Hindi* — पहले से बहुत स्लो चल रहा है
- *Tamil* — ரொம்ப த்ரில்லா இருந்தது ஒரு வழியா முடித்து விட்டேன்
- *Tamil* — சூப்பர் மொவேய் 👍
- *Telugu* — తెలుగు లాంగ్వేజ్
- *Telugu* — వేస్ట్ ఆఫ్ వెరుపు కాపు పిచ్చిది పట్టింది మెంటల్ ఆపు మెంటల్ రాంగా వేరే వేస్ట్ వేస్ట్ వేస్ట్ యాప్ నాట్ డౌన్లోడ్ ప్లీజ్ డౌన్లోడ్ చెప్పండి ఈ యాప్స్ యాప్ డౌన్లోడ్ ప్
- *Bengali* — খুব ভালো
- *Bengali* — ড্রাইভিং লাইসেন্স আধার কার্ড
- *Marathi* — तुमचे खूप खूप धन्यवाद, आम्ही घाटात होतो तरी आमचे तिकीट बुक झाले, जय नेम कोरोली बाबा
- *Marathi* — हे ॲप उघडत नाही.

## Examples of each flag (random)

**low information**
- 5★ — Best Pletfaram
- 4★ — Good
- 5★ — super app
- 5★ — good

**spam**
- 2★ (repeated character) — tr TT t5 TT TT TT R5 TT 6 TT 5.n rf t TT TT TT TT TT TT t TT TT TT TT 65 to TT TT TT t TT t5t TT utt
- 2★ (mostly symbols) — l, ,,x,s, l,zp aa,, xx, z, , ,,"₹,,444*,'$€<}aX, se
- 3★ (mostly symbols) — .7 .. ..
- 5★ (repeated character) — SBR IS SOOOOOOOOOOOOOOOO PEAK ↘️ 🏔️

**copy-paste duplicate**
- 3★ — hello digilocker support team, I am unable to open the digilocker app whenever I open the app, the app shows: security issue detected. this device doe
- 3★ — Hello, Digilocker Team - I am facing a problem in digilocker app : security issues detected . this device doesn't meet security requirements. please s
- 3★ — Hello, Digilocker Team - I am facing a problem in digilocker app: security issues detected. this device doesn't meet security requirements. please sol
- 4★ — hello digilocker support team, I am unable to open the digilocker app whenever I open the app, the app shows: security issue detected. this device doe

**stars ≠ words**
- 4★ — government worst app ever
- 1★ — irctc Best app
- 1★ — I love Netflix
- 1★ — Awesome

## Health checks

| check | result | details |
|---|---|---|
| No personal-data patterns left in cleaned text | ✅ pass | 0 matches |
| Kept share is plausible (30–90%) | ✅ pass | 49% |
| Unknown language < 5% of kept reviews | ✅ pass | 0.0% |
| Every collected review was processed | ✅ pass | 110700 / 110700 |
| Kept reviews skew negative (expected — problems live there) | ✅ pass | kept avg 3.03★ vs all 3.77★ |

## Frozen snapshot: `v2`

- rows: 110,327 (kept 54,493)
- as of **2026-11-26**, test window starts **2026-10-27** (30 days)
- hold-out (final exam) apps: groww, rapido, umang, zepto
- files fingerprinted with SHA-256: reviews.parquet, apps.parquet, store_snapshots.parquet

| app | hold-out | reviews | train days | test reviews | backtest-ready |
|---|---|---|---|---|---|
| netflix |  | 35,623 | 89 | 7,198 | ✅ |
| digilocker |  | 24,978 | 642 | 573 | ✅ |
| irctc |  | 48,233 | 89 | 9,993 | ✅ |

_Generated 2026-11-27 18:09 UTC by Hindsight._
