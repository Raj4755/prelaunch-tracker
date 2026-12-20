# Pre-Launch Coin Tracker (roz auto-update)

Ye site roz subah 7:00 AM IST par apne aap fresh data laati hai: exchange listing aur pre-market announcements
(Binance, OKX, Bybit, KuCoin), Polymarket FDV markets, naya funding (DefiLlama), aur naye on-chain tokens (DexScreener).
Pre-market aur NEW wali cheezein sabse upar dikhti hain.

## Setup (ek baar, ~5 minute, free)
1. github.com par account banao, phir **New repository** banao. Naam: `prelaunch-tracker`. **Public** rakho. Create karo.
2. Repo mein **Add file -> Upload files** par is zip ko pehle extract karo, phir `index.html`, `data.json`, `README.md` aur
   `scripts` folder drag-drop karo. Commit karo.
3. `.github` folder hidden hota hai, isliye usse alag banao: **Add file -> Create new file**. Naam ki jagah type karo
   `.github/workflows/daily.yml` (slash type karoge to folder apne aap ban jaate hain). `daily.yml` ka poora content paste karo. Commit karo.
4. **Settings -> Pages -> Build and deployment -> Source: GitHub Actions** select karo.
5. **Actions** tab kholo -> **Daily update and deploy** -> **Run workflow**. 1 se 2 minute mein green tick aayega.
6. Settings -> Pages mein aapki site ka link milega (jaise `https://<username>.github.io/prelaunch-tracker/`). Bookmark kar lo.

Uske baad har din 7:00 AM IST par khud update hoga. Time badalna ho to `daily.yml` mein `cron` line badlo (UTC time hota hai).

## Dhyan rakhne wali baatein
- Site ke neeche "Sources" line mein har source ka status dikhta hai. Koi source fail ho (jaise koi exchange GitHub ke servers ko block kare)
  to baaki chalte rehte hain.
- Ye information tool hai, financial advice nahi. Pre-launch aur naye tokens mein poora paisa zero ho sakta hai.
