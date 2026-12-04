# Phase 3 — Understanding report

**Health: 28/36 checks passed** (⚠️ = warning)

How to read this: complaints (1–3★ kept reviews) are grouped into issues automatically. **Purity** = share of randomly drawn members that a blind judge agrees belong to the issue. **Coverage** = share of complaints placed in some issue. **Stability** = agreement between two runs with different random seeds (adjusted Rand index; 1 = identical). Root causes are only claimed with evidence; anything without timing/release evidence is labelled *hypothesis*.

## Quality overview

| app | complaints | issues | coverage | purity | purity (weighted) | stability | non-English | non-EN grouped with EN | root causes | embedding |
|---|---|---|---|---|---|---|---|---|---|---|
| digilocker | 7,351 | 48 | 82% | — | — | 0.94 | 10% | 100% | 0 | multilingual-e5-base |
| irctc | 14,008 | 40 | 82% | — | — | 0.72 | 11% | 87% | 0 | multilingual-e5-base |
| netflix | 6,750 | 46 | 72% | — | — | 0.82 | 4% | 100% | 0 | multilingual-e5-base |
| phonepe | 3,504 | 54 | 79% | — | — | 0.94 | 15% | 100% | 0 | multilingual-e5-base |
| swiggy | 9,818 | 34 | 70% | — | — | 0.91 | 7% | 81% | 0 | multilingual-e5-base |
| zomato | 10,351 | 33 | 76% | — | — | 0.95 | 8% | 52% | 0 | multilingual-e5-base |

## Health checks

| check | result | details |
|---|---|---|
| digilocker: enough distinct issues (≥ 24 for 7,351 complaints) | ✅ pass | 48 issues |
| digilocker: no issue swallows > 25% of complaints | ✅ pass | largest 11% |
| digilocker: issues named by an LLM (keywords only otherwise; purity not measured) | ⚠️ warning | add an API key in .env for names + purity |
| digilocker: coverage ≥ 50% | ✅ pass | 82% |
| digilocker: stability (ARI) ≥ 0.5 | ✅ pass | 0.94 |
| digilocker: ≥ 60% of non-English complaints grouped with English ones | ✅ pass | 100% |
| irctc: enough distinct issues (≥ 40 for 14,008 complaints) | ✅ pass | 40 issues |
| irctc: no issue swallows > 25% of complaints | ✅ pass | largest 12% |
| irctc: issues named by an LLM (keywords only otherwise; purity not measured) | ⚠️ warning | add an API key in .env for names + purity |
| irctc: coverage ≥ 50% | ✅ pass | 82% |
| irctc: stability (ARI) ≥ 0.5 | ✅ pass | 0.72 |
| irctc: ≥ 60% of non-English complaints grouped with English ones | ✅ pass | 87% |
| netflix: enough distinct issues (≥ 22 for 6,750 complaints) | ✅ pass | 46 issues |
| netflix: no issue swallows > 25% of complaints | ✅ pass | largest 5% |
| netflix: issues named by an LLM (keywords only otherwise; purity not measured) | ⚠️ warning | add an API key in .env for names + purity |
| netflix: coverage ≥ 50% | ✅ pass | 72% |
| netflix: stability (ARI) ≥ 0.5 | ✅ pass | 0.82 |
| netflix: ≥ 60% of non-English complaints grouped with English ones | ✅ pass | 100% |
| phonepe: enough distinct issues (≥ 11 for 3,504 complaints) | ✅ pass | 54 issues |
| phonepe: no issue swallows > 25% of complaints | ✅ pass | largest 14% |
| phonepe: issues named by an LLM (keywords only otherwise; purity not measured) | ⚠️ warning | add an API key in .env for names + purity |
| phonepe: coverage ≥ 50% | ✅ pass | 79% |
| phonepe: stability (ARI) ≥ 0.5 | ✅ pass | 0.94 |
| phonepe: ≥ 60% of non-English complaints grouped with English ones | ✅ pass | 100% |
| swiggy: enough distinct issues (≥ 32 for 9,818 complaints) | ✅ pass | 34 issues |
| swiggy: no issue swallows > 25% of complaints | ✅ pass | largest 8% |
| swiggy: issues named by an LLM (keywords only otherwise; purity not measured) | ⚠️ warning | add an API key in .env for names + purity |
| swiggy: coverage ≥ 50% | ✅ pass | 70% |
| swiggy: stability (ARI) ≥ 0.5 | ✅ pass | 0.91 |
| swiggy: ≥ 60% of non-English complaints grouped with English ones | ✅ pass | 81% |
| zomato: enough distinct issues (≥ 34 for 10,351 complaints) | ❌ fail | 33 issues |
| zomato: no issue swallows > 25% of complaints | ✅ pass | largest 7% |
| zomato: issues named by an LLM (keywords only otherwise; purity not measured) | ⚠️ warning | add an API key in .env for names + purity |
| zomato: coverage ≥ 50% | ✅ pass | 76% |
| zomato: stability (ARI) ≥ 0.5 | ✅ pass | 0.95 |
| zomato: ≥ 60% of non-English complaints grouped with English ones | ⚠️ warning | 52% |

## DigiLocker — top issues

7,351 complaints · 48 issues · labels by `keywords only`

| # | issue | category | size | share | avg ★ | purity | languages | peak versions |
|---|---|---|---|---|---|---|---|---|
| 1 | marksheet · bihar · board | other | 792 | 10.8% | 1.47 | — | EN 86%, Hinglish 13%, HI 2% | 9.2.5, 9.4.2 |
| 2 | nahi · ho · raha | other | 467 | 6.3% | 1.36 | — | Hinglish 67%, EN 24%, MR 3% | 9.4.2, 9.0.6 |
| 3 | aadhar · verify · number | other | 310 | 4.2% | 1.2 | — | EN 96%, Hinglish 3%, HI 1% | 9.4.2, 9.0.0 |
| 4 | working · login · properly | other | 299 | 4.1% | 1.06 | — | EN 98%, Hinglish 2%, HI 0% | 9.4.2, 8.2.1 |
| 5 | open · crashing · working | other | 298 | 4.0% | 1.27 | — | EN 100%, Hinglish 0% | 9.4.2, 9.0.6 |
| 6 | certificate · driving · licence | other | 224 | 3.0% | 1.56 | — | EN 96%, Hinglish 3%, HI 0% | 9.5.2, 8.2.2 |
| 7 | mode · off · turn | other | 216 | 2.9% | 1.32 | — | EN 98%, Hinglish 2% | 8.2.2, 8.2.1 |
| 8 | out · login · automatically | other | 172 | 2.3% | 1.41 | — | EN 99%, HI 1% | 8.2.1, 8.2.2 |
| 9 | open · able · working | other | 166 | 2.3% | 1.14 | — | EN 100% | 9.4.2, 9.0.6 |
| 10 | documents · fetching · upload | other | 146 | 2.0% | 1.39 | — | EN 94%, Hinglish 6% | 9.2.2, 8.2.0 |
| 11 | update · latest · updating | other | 131 | 1.8% | 1.27 | — | EN 98%, Hinglish 1%, HI 1% | 8.2.0, 7.4.5 |
| 12 | emulators · supported · physical device | other | 120 | 1.6% | 1.27 | — | EN 98%, Hinglish 2%, HI 1% | 8.2.0, 8.1.8 |

**1. marksheet · bihar · board** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* marksheet, bihar, board, 10th, 12th, year
  > i can't able to add my class 10 and 12 marksheet from Rajasthan board of secondary education as there is only one year that this is showing only 2026. we can't able to add documents of any other years in rbse.
  > class 10th 12th marksheet not available to Bihar please solve this problem 🙏
  > DigiLocker has not yet uploaded the 10th marksheet of 2022 and the 12th marksheet of 2024.😫😫

**2. nahi · ho · raha** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* nahi, ho, raha, ye, nhi, bar
  > bhut vadiya ap aa jhe
  > kmmkm u ki jlollm..mmmumk
  > ekdam bakwas app aahe ajun sudharna karayachi garaj aahe

**3. aadhar · verify · number** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* aadhar, verify, number, aadhaar, card, already
  > I not able to verify my adhaar. Everytime i try to verify it and i put my adhaar number, it says my adhaar is already verified but the main screen still shows that I have to verify. Horrible experience
  > Useless app. Even after I registered my Adhar identity still asking me about my Adhar number and even after I add my number this app is still unable to give me my documents
  > Worst app it it.. i am trying to verify through my aadhar card but again and again it is coming that you are already registered.. even if i am registered then also why the hell they are again and again asking for verifyi

**4. working · login · properly** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* working, login, properly, open, always, many glitches
  > worst app ever, never opens
  > a very very very bad app such a waste of time
  > Not even working ..the worst app very slow

**5. open · crashing · working** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* open, crashing, working, update, automatically, closes
  > App is getting closed automatically while opening it. tried uninstalling the app and re-installing it but still not working.
  > The app is crashing as soon as I open it. it was working fine earlier. I tried all the methods to fix it but the app itself has a problem please fix it asap
  > Doesn't open. As soon as I try to open app it crashed. Don't see any update so what is the issue

**6. certificate · driving · licence** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* certificate, driving, licence, state, card, vehicle
  > I am unable to download my Marriage Certificate registered under Hindu Marriage Act and I also I am not able to download my driving licence. I am getting error as entered details are not correct.
  > cant able to add my vehicle registration certuficate
  > I can't find my license I provide all the details of licence but still not getting my license


## IRCTC Rail Connect — top issues

14,008 complaints · 40 issues · labels by `keywords only`

| # | issue | category | size | share | avg ★ | purity | languages | peak versions |
|---|---|---|---|---|---|---|---|---|
| 1 | tatkal · ticket · booking | other | 1,648 | 11.8% | 1.21 | — | EN 99%, Hinglish 1%, HI 0% | 4.3.20, 4.3.16 |
| 2 | ticket · nahi · ho | other | 992 | 7.1% | 1.17 | — | Hinglish 75%, EN 19%, HI 5% | 4.3.16, 4.3.15 |
| 3 | logo · open · working | other | 599 | 4.3% | 1.25 | — | EN 88%, Hinglish 11%, HI 1% | 4.3.20, 4.3.16 |
| 4 | mode · enabled · off | other | 590 | 4.2% | 1.34 | — | EN 98%, Hinglish 2% | 4.3.14, 4.3.16 |
| 5 | slow · server · performance | other | 519 | 3.7% | 1.37 | — | EN 96%, Hinglish 4%, HI 0% | 4.3.16, 4.3.15 |
| 6 | playstore · disgusting · need | other | 516 | 3.7% | 1.03 | — | EN 97%, Hinglish 2%, HI 1% | 4.3.20, 4.3.16 |
| 7 | berth · lower · upper | other | 491 | 3.5% | 1.34 | — | EN 92%, Hinglish 6%, HI 2% | 4.3.16, 4.3.12 |
| 8 | payment · failed · refund | other | 470 | 3.4% | 1.48 | — | EN 96%, Hinglish 4% | 4.3.16, 4.3.12 |
| 9 | ticket · deducted · booked | other | 402 | 2.9% | 1.29 | — | EN 97%, Hinglish 2%, HI 1% | 4.3.16, 4.3.13 |
| 10 | tatkal · ticket · booking | other | 345 | 2.5% | 1.4 | — | EN 98%, Hinglish 2% | 4.3.16, 4.3.20 |
| 11 | booking · ticket · slow | other | 336 | 2.4% | 1.41 | — | EN 96%, Hinglish 4%, HI 0% | 4.3.16, 4.3.13 |
| 12 | load · high · always | other | 328 | 2.3% | 1.24 | — | EN 90%, Hinglish 8%, HI 1% | 4.3.15, 4.3.16 |

**1. tatkal · ticket · booking** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* tatkal, ticket, booking, load, payment, high
  > Very bad experience. Last 4-5 times I tried to book a Tatkal ticket, the app got stuck on fetching / loading at 10.55 AM and then crashes / logs out. Ticket is not booked. Server is very slow during Tatkal hours. Please 
  > worst app for ticket booking, always high load ,they can't even handle load , u can never get tatkal ticket money will get deducted but you will not get ticket even if seats are available. worst experience.
  > worst worst worst..Ticket booking app i've ever seen. whenever you need to book the tatkal tickets..this app will keep throw you out and you've to log in again and again it will throw you out automatically. you need urge

**2. ticket · nahi · ho** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* ticket, nahi, ho, bhi, nhi, raha
  > gol gol ghumata kahe hai
  > aaakthuuuuu thu tere app par. tu kuch layak ni he thuuuuu
  > Edhi oka yerupu app

**3. logo · open · working** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* logo, open, working, issue, mobile, screen
  > irctc app not working
  > I have been facing this issue for a long time, and I am quite worried. The IRCTC app is not opening on my device. Kindly look into this issue and help me resolve it as soon as possible.
  > suddenly not open irctc app from my android phone . I have uninstalled and installed it again but the same problem

**4. mode · enabled · off** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* mode, enabled, off, open, error, disable
  > unable to open the app. Even though developer mode is not enabled it's displaying me to off developer mode.
  > After last app update, while trying trying to open App it says turn off developer mode from mobile settings, but no such option is enabled. Need fix for the issue
  > what is developer mode on opening this app it is asking to switch off the developer mode

**5. slow · server · performance** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* slow, server, performance, site, working, process
  > very poor and slow
  > very slow server
  > very bad slow process

**6. playstore · disgusting · need** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* playstore, disgusting, need, always, decade, mankind
  > worst app ever I saw in my life
  > Worst App. So much to be improved.
  > Worst app. Never use this app


## Netflix — top issues

6,750 complaints · 46 issues · labels by `keywords only`

| # | issue | category | size | share | avg ★ | purity | languages | peak versions |
|---|---|---|---|---|---|---|---|---|
| 1 | ads · movies · shows | other | 333 | 4.9% | 1.48 | — | EN 100%, tl 0% | 9.81.0 build 5 64424, 9.87.1 build 9 74620 |
| 2 | hindi · language · english | other | 331 | 4.9% | 1.86 | — | EN 92%, Hinglish 4%, HI 1% | 9.87.1 build 9 74620, 9.78.0 build 7 64348 |
| 3 | expensive · price · high | other | 303 | 4.5% | 1.68 | — | EN 98%, Hinglish 2%, it 1% | 9.81.0 build 5 64424, 9.87.1 build 9 74620 |
| 4 | chromebook · watch · open | other | 269 | 4.0% | 1.43 | — | EN 99%, Hinglish 1%, nl 0% | 9.89.0 build 14 74684, 9.93.0 build 8 74808 |
| 5 | payment · refund · plan | other | 249 | 3.7% | 1.15 | — | EN 95%, Hinglish 2%, tl 2% | 9.81.0 build 5 64424, 9.87.1 build 9 74620 |
| 6 | cast · tv · removed | other | 207 | 3.1% | 1.24 | — | EN 100% | 9.82.0 build 8 74524, 9.78.0 build 7 64348 |
| 7 | na · sa · ng | other | 199 | 2.9% | 1.42 | — | EN 58%, Hinglish 18%, tl 10% | 9.81.0 build 5 64424, 9.86.0 build 5 74592 |
| 8 | movies · available · series | other | 189 | 2.8% | 1.98 | — | EN 97%, es 1%, Hinglish 1% | 9.81.0 build 5 64424, 9.83.0 build 6 74540 |
| 9 | household · account · home | other | 153 | 2.3% | 1.38 | — | EN 99%, es 1%, it 1% | 9.78.0 build 7 64348, 9.87.1 build 9 74620 |
| 10 | loading · phone · screen | other | 152 | 2.2% | 1.38 | — | EN 99%, Hinglish 1%, es 1% | 9.78.0 build 7 64348, 9.80.0 build 5 64396 |
| 11 | movies · series · shows | other | 148 | 2.2% | 1.95 | — | EN 95%, Hinglish 4%, de 1% | 9.81.0 build 5 64424, 9.84.0 build 3 74548 |
| 12 | login · sign · account | other | 129 | 1.9% | 1.18 | — | EN 98%, Hinglish 2% | 9.78.0 build 7 64348, 9.81.0 build 5 64424 |

**1. ads · movies · shows** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* ads, movies, shows, watch, price, pay
  > Overall Netflix is good.. but the ads are ridiculous. I PAY for Netflix so I shouldnt be seeing ads at all, that's really stupid first of all. But to make it worse, when you pause a show/movie, it instantly throws up an 
  > With neverending price hikes, and continual loss of features, and continual removal of desired content there is little to love about Netflix in its current era. I always hope that they will do better, but I'm continually
  > Netflix, if you're going to put your prices up then I am going to cancel my subscription. You don't get any actual benefits from paying more other than no ads and more screens but that's it. You have all these different 

**2. hindi · language · english** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* hindi, language, english, tamil, dubbed, subtitles
  > we have so many kdramas and cdramas but they are not in hindi so pls we want the Hindi dub pls
  > for many movies there is no Tamil dubbing
  > So many hit top chart shows and movies collection but many of these do not have hindi dub or hindi subtitles like Narcos Season 3 (hindi dub but no hindi subtitles for Spannis dialogue). Tapping the Indian audience but s

**3. expensive · price · high** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* expensive, price, high, greedy, increase, cost
  > prices are way too expensive now
  > Constant price increases.
  > Good, but too expensive.

**4. chromebook · watch · open** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* chromebook, watch, open, phone, loading, issue
  > when I open Netflix in my mobile it's still in Netflix screen it's some bug I need a solution
  > Completely unusable on my chromebook, hasn't worked for the last few days. Uninstalled the app, reinstall and it works once. Open Netflix again and it just doesn't load, can only access downloads - internet fine, chromeb
  > netflix not working I have downloaded it several times and it is still not working

**5. payment · refund · plan** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* payment, refund, plan, account, deducted, subscription
  > I purchased a one-month Netflix subscription, but after just 5 days, Netflix started showing "Update your payment." The money was deducted from my account, but I haven't received the subscription service or a refund. I a
  > i already cancelled the monthly plan but they still charged me. and they can't refund
  > i deleted my acct. several times..but still always deducted the payment in my gcash account..i want to refund my membership..like i already subscribed in my other account..then i deleted my prev. acct. but still deducted

**6. cast · tv · removed** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* cast, tv, removed, phone, button, longer
  > There is no longer an option to cast from my phone to my Chromecast. This prevents me from watching on my Chromecast. If I can't cast, I can't watch. Time to cancel my subscription.
  > Was 5 stars because I love Netflix! Since the most recent update they removed casting capabilities so I can no longer cast to my Chromecast. My phone screen is so damaged it's hard to watch shows properly without casting
  > removed casting to older Chromecast devices, which makes my bedroom TV irrelevant as we only use it for Netflix in the evening. need to bring back casting or it's not worth paying for


## PhonePe — top issues

3,504 complaints · 54 issues · labels by `keywords only`

| # | issue | category | size | share | avg ★ | purity | languages | peak versions |
|---|---|---|---|---|---|---|---|---|
| 1 | raha · bhi · ho | other | 508 | 14.5% | 1.39 | — | Hinglish 50%, EN 38%, HI 6% | 26.09.11.0, 26.07.03.0 |
| 2 | recharge · charges · extra | other | 208 | 5.9% | 1.4 | — | EN 92%, Hinglish 6%, HI 1% | 26.08.28.0, 26.09.11.0 |
| 3 | cashback · cash back · rewards | other | 126 | 3.6% | 1.59 | — | EN 87%, Hinglish 13% | 26.09.11.0, 26.08.28.0 |
| 4 | open · working · crashing | other | 104 | 3.0% | 1.23 | — | EN 97%, Hinglish 3% | 26.09.25.0, 26.10.23.0 |
| 5 | payment · balance · account | other | 100 | 2.9% | 1.57 | — | EN 98%, Hinglish 2% | 26.09.11.0, 26.10.23.0 |
| 6 | ads · many · promotional | other | 94 | 2.7% | 1.63 | — | EN 94%, HI 4%, Hinglish 2% | 26.09.11.0, 26.10.09.0 |
| 7 | account · 00 · wallet | other | 90 | 2.6% | 1.29 | — | EN 92%, Hinglish 3%, HI 3% | 26.08.28.0, 26.09.11.0 |
| 8 | open · working · phone | other | 77 | 2.2% | 1.52 | — | EN 90%, Hinglish 10% | 26.09.11.0, 26.09.25.0 |
| 9 | support · customer · account | other | 72 | 2.1% | 1.08 | — | EN 96%, HI 4% | 26.09.11.0, 26.08.28.0 |
| 10 | founder · takla · act | other | 65 | 1.9% | 1.02 | — | EN 89%, Hinglish 9%, HI 2% | 26.09.11.0, 26.07.03.0 |
| 11 | payment · late · pending | other | 61 | 1.7% | 1.69 | — | EN 95%, Hinglish 3%, HI 2% | 26.09.11.0, 26.09.25.0 |
| 12 | upi · customer · wallet | other | 59 | 1.7% | 1.0 | — | EN 100% | 26.10.23.0, 26.09.11.0 |

**1. raha · bhi · ho** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* raha, bhi, ho, nahin, mera, nhi
  > mukesh kumar 🤙💝
  > hamra sat deta hai bhaiyo
  > tumhari aeshi teshi krvo ab nhi chlavuga

**2. recharge · charges · extra** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* recharge, charges, extra, fee, platform, charging
  > extra charges on recharge
  > good app but mobile recharge platform fee is very high than other apps.
  > heavy platform fee on recharges

**3. cashback · cash back · rewards** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* cashback, cash back, rewards, offers, friend, gift card
  > no rewards cashback
  > good but no provide cashback 🥴😫
  > did not receive cashback

**4. open · working · crashing** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* open, working, crashing, closing, closes, redmi
  > app is not working and when I try to open the app it was closing automatically please solve this issue
  > I updated the app still then it's not opening the app again it's saying update the app
  > The app keeps crashing. Earlier it was running fine. It's crashing since past few days

**5. payment · balance · account** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* payment, balance, account, phone, checking, working
  > it used to be a nice app. but recently it started showing some issues. When I try to do the payment it shows that the payment is successful but actually I didn't even enter the pin , before that only it will show it's su
  > Team Phone pay - as per my observation my phone pay app is not working well specially while I am checking my account balance it's taking 2-3 Minutes please resolve this issue as early as possible
  > unable to make payment. app crash again and again during making payment on my Redmi y2 Android 9 . Please Resolve this issue.

**6. ads · many · promotional** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* ads, many, promotional, notifications, irritating, adds
  > Too many ads. It's more ads than the work I get done in this app.
  > The new update is very impressive but the ads are very irritating, if this continuous app can be replaced.
  > nice app but tooooooo many ads pls remove ads THQ


## Swiggy — top issues

9,818 complaints · 34 issues · labels by `keywords only`

| # | issue | category | size | share | avg ★ | purity | languages | peak versions |
|---|---|---|---|---|---|---|---|---|
| 1 | customer · delivery · support | other | 798 | 8.1% | 1.07 | — | EN 98%, Hinglish 2%, HI 0% | 4.116.2, 4.115.0 |
| 2 | late · delivery · order | other | 620 | 6.3% | 1.28 | — | EN 97%, Hinglish 3% | 4.116.2, 4.120.3 |
| 3 | order · delivery · food | other | 478 | 4.9% | 1.03 | — | EN 100%, Hinglish 0%, HI 0% | 4.116.2, 4.115.1 |
| 4 | order · delivery · food | other | 373 | 3.8% | 1.04 | — | EN 98%, Hinglish 2% | 4.116.2, 4.115.0 |
| 5 | offers · cash · delivery | other | 272 | 2.8% | 1.46 | — | EN 100%, Hinglish 0% | 4.120.3, 4.115.0 |
| 6 | order · food · refund | other | 267 | 2.7% | 1.04 | — | EN 99%, Hinglish 0%, HI 0% | 4.115.1, 4.121.2 |
| 7 | zomato · better · order | other | 253 | 2.6% | 1.08 | — | EN 96%, Hinglish 4% | 4.115.0, 4.118.0 |
| 8 | delivery · order · mins | other | 248 | 2.5% | 1.11 | — | EN 98%, Hinglish 2%, HI 0% | 4.116.2, 4.120.3 |
| 9 | order · customer · food | other | 246 | 2.5% | 1.02 | — | EN 100%, HI 0% | 4.116.2, 4.115.0 |
| 10 | customer · order · download | other | 243 | 2.5% | 1.03 | — | EN 97%, Hinglish 2%, HI 1% | 4.116.2, 4.115.0 |
| 11 | zomato · order · delivery | other | 207 | 2.1% | 1.07 | — | EN 98%, Hinglish 1%, HI 0% | 4.120.3, 4.116.2 |
| 12 | delivery · food · tasty | other | 196 | 2.0% | 2.06 | — | EN 99%, Hinglish 0%, HI 0% | 4.120.3, 4.116.2 |

**1. customer · delivery · support** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* customer, delivery, support, care, order, boy
  > very worst service from customer care
  > Delivery service. Poor Services and Customer support
  > Worst service ever pathetic customer service

**2. late · delivery · order** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* late, delivery, order, slow, always, delay
  > very late delivery
  > not deliver on time
  > the order's are coming late

**3. order · delivery · food** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* order, delivery, food, customer, partner, minutes
  > worst service I have ever seen from Swiggy. I ordered the order it is showing 2mins I have waited for almost 50mins. The delivery partner is not accepting my call and I requested Swiggy customer service. I still haven't 
  > Extremely disappointing experience with Swiggy. I placed my food order at 10:26 PM, and it's already 12:00 AM, yet my order is still delayed by almost 1.5 hours. Customers order food expecting timely delivery, not to wai
  > Very disappointing experience with Swiggy. We waited for almost 2 hours for our order. The delivery partner finally picked up the order from the restaurant, but instead of giving us our order, he gave us someone else's o

**4. order · delivery · food** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* order, delivery, food, customer, cancel, partner
  > This app is seriously the worst! I ordered food, but even after nearly 2 hours, the delivery partner hadn't even arrived. So I cancelled the order, but they neither refunded my money not delivered the food. Very, very wo
  > the worst app. most times when we deliver it just shows the restaurant is not available or after we already order they just cancel the order for the same reason and when sometimes we finally order something then some of 
  > Worst food delivery app ever. There is no reliable cancellation option. Even if I try to cancel the order the very next second of ordering it by mistake, it says that it can't be cancelled. I literally called the deliver

**5. offers · cash · delivery** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* offers, cash, delivery, payment, discounts, available
  > no cashback offers available
  > payment offer not working.
  > discount not up to the mark

**6. order · food · refund** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* order, food, refund, customer, support, received
  > It's help center is of no work.. I got stale food from a restaurant and as compensation it offered me a 36 rupees coupon..the food was of 227 rupees. The food was stale and gotten sour.. Still They didn't take my complai
  > I ordered Veg Biryani (Aloo Biryani), but to my utter shock, I found chicken bones in the food. This is completely unacceptable and raises serious concerns about food quality, hygiene, and the possibility of cross-contam
  > Worst support I am extremely disappointed with the support I received. My order (worth ₹180) arrived completely burnt and inedible. Rather than taking action against the restaurant for poor food quality, your support tea


## Zomato — top issues

10,351 complaints · 33 issues · labels by `keywords only`

| # | issue | category | size | share | avg ★ | purity | languages | peak versions |
|---|---|---|---|---|---|---|---|---|
| 1 | order · delivery · food | other | 742 | 7.2% | 1.04 | — | EN 98%, Hinglish 2%, HI 0% | 19.8.6, 19.8.4 |
| 2 | customer · support · care | other | 611 | 5.9% | 1.05 | — | EN 99%, Hinglish 1% | 19.8.6, 19.8.4 |
| 3 | late · delivery · order | other | 436 | 4.2% | 1.45 | — | EN 97%, Hinglish 3%, TE 0% | 19.8.6, 20.0.4 |
| 4 | customer · support · ai | other | 435 | 4.2% | 1.06 | — | EN 99%, Hinglish 1% | 19.8.6, 19.9.9 |
| 5 | delivery · customer · food | other | 409 | 4.0% | 1.05 | — | EN 96%, Hinglish 3%, nl 0% | 19.8.6, 19.9.0 |
| 6 | order · delivery · food | other | 355 | 3.4% | 1.06 | — | EN 100% | 19.8.6, 20.0.4 |
| 7 | nahi · kumar · ha | other | 330 | 3.2% | 1.48 | — | EN 56%, Hinglish 39%, HI 2% | 19.8.6, 19.8.4 |
| 8 | food · quality · taste | other | 300 | 2.9% | 1.22 | — | EN 98%, Hinglish 1%, HI 1% | 19.8.6, 19.9.0 |
| 9 | high · price · rate | other | 278 | 2.7% | 1.67 | — | EN 98%, Hinglish 1%, HI 1% | 19.8.6, 19.9.9 |
| 10 | food · एंड · delivery | other | 255 | 2.5% | 2.06 | — | EN 97%, Hinglish 2%, HI 1% | 19.8.6, 19.9.1 |
| 11 | cash delivery · delivery cash · delivery available | other | 249 | 2.4% | 1.46 | — | EN 89%, Hinglish 11%, HI 0% | 19.8.6, 19.9.1 |
| 12 | charges · delivery · extra | other | 246 | 2.4% | 1.26 | — | EN 96%, Hinglish 2%, HI 1% | 19.8.6, 19.9.3 |

**1. order · delivery · food** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* order, delivery, food, customer, support, refund
  > Worst delivery app. Order is always delayed. I ordered the food one hour earlier and the food was not even prepared when I tried to cancel the order they said refund was not possible. I waited for more than one hour and 
  > I would not even given 1 star , its worst this days my orders show 30 to 40 mins but in actual it takes more than hours to deliver, no support from app and even if we try to cancel it's ultimately a customer who will suf
  > Such a worst delivery service, I have booked food at 10 PM and now is 12:15 still not received my order hereafter I never book food through this app and won't recommend anyone, guys these people won't deliver order in ti

**2. customer · support · care** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* customer, support, care, delivery, order, response
  > very worst customer service
  > very very bad experience. no proper support from customer care
  > Worst service, worst customer support.

**3. late · delivery · order** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* late, delivery, order, slow, delay, always
  > delivery is very late
  > late delay delivery
  > time delivery to late

**4. customer · support · ai** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* customer, support, ai, order, chat, bot
  > No customer support available: there is no way to connect customer support just an Ai bot keep talking to you for hours when you do have any issue regarding delivery, food etc.
  > poor support and not possible to call customer care theirs email and chat support not trying to resolve issues neglecting customers with automated reply..
  > Absolutely pathetic customer service. Received the wrong order, uploaded clear pictures as proof, and still got no actual solution. Just endless bot replies with no human support or accountability. If you can take my mon

**5. delivery · customer · food** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* delivery, customer, food, order, support, refund
  > very worst app in the all apps
  > this is worst app didn't support customer service don't use this app
  > worst app no proper support ..waste app

**6. order · delivery · food** — 
- *Likely problem:* 
- *User need (hypothesis to verify):* 
- *Keywords:* order, delivery, food, minutes, customer, partner
  > Extremely disappointing experience with Zomato! My last two orders were delayed due to poor delivery management. Restaurants had prepared the food, but Zomato failed to assign delivery partners on time. One order arrived
  > I am extremely disappointed with the delivery service. My order was prepared and ready, but it took an unreasonable amount of time to get delivered because no delivery partner was assigned. Despite the delay, I was not g
  > Extremely disappointed with Zomato! It has been over an hour since I placed my food order, and it still hasn't been delivered. No proper update, no satisfactory response, and absolutely no respect for the customer's time


_Generated 2026-11-27 20:21 UTC by Hindsight._
