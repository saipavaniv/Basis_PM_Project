# Put Basis online for free

The website runs on **Vercel** (free, always on, a fixed address like `basis-sai.vercel.app`).
The backend runs on **your computer**, reached through a free **Cloudflare tunnel**.

```
visitor ──► basis-sai.vercel.app (Vercel)
               │  1. "where is the backend right now?"  →  backend.json on GitHub (branch backend-url)
               │  2. API calls                           →  https://<random>.trycloudflare.com
               ▼
         your PC: cloudflared ──► python -m basis serve (127.0.0.1:8000) ──► data/basis.db
```

Why this setup: the backend needs about 1.5 GB of memory and real CPU (a root-cause page is about 9 CPU-seconds).
Free cloud plans like Render's (512 MB, 0.1 CPU) can't run it. Your PC can, for free. The trade-off: **the site
only works while your PC is on and `go-public.bat` is running.** When it's off, visitors see "Basis is offline
right now".

Do the one-time setup once (about 15 minutes). After that, going online is a double-click.

---

## One-time setup

### 1. Publish the code to GitHub
Double-click `publish-to-github.bat` and sign in when asked. Check that
https://github.com/saipavaniv/Basis_PM_Project shows the code.

### 2. Install cloudflared
In PowerShell:
```
winget install --id Cloudflare.cloudflared
```
Close and reopen PowerShell, then check: `cloudflared --version`. No Cloudflare account is needed.

### 3. Create the website on Vercel
1. Go to https://vercel.com and sign up with GitHub (the free **Hobby** plan; it's for personal, non-commercial projects).
2. **Add New → Project →** import `Basis_PM_Project`.
3. **Root Directory:** click *Edit* and choose `web`. The framework is detected as Next.js.
4. Open **Environment Variables** and add:

   | Name | Value |
   |---|---|
   | `NEXT_PUBLIC_BACKEND_DISCOVERY` | `https://api.github.com/repos/saipavaniv/Basis_PM_Project/contents/backend.json?ref=backend-url,https://raw.githubusercontent.com/saipavaniv/Basis_PM_Project/backend-url/backend.json` |
   | `NEXT_PUBLIC_DEMO_EMAIL` | `demo@basis.app` |
   | `NEXT_PUBLIC_DEMO_PASSWORD` | the demo password you pick in step 4 |

5. Click **Deploy**. When it finishes, copy your address (e.g. `https://basis-sai.vercel.app`).

### 4. Create the read-only demo account (for recruiters)
In the project folder, with the venv active:
```
python -m basis demo-user --email demo@basis.app --password "pick four random words"
```
Use the same password as `NEXT_PUBLIC_DEMO_PASSWORD` on Vercel. Visitors get a one-click **Explore the demo**
button. The account can look at everything but can't change anything, and its password can't be changed or reset
from the website. The demo password is visible in the website's code, which is fine because the account is
read-only. **Never** put your own password there.

### 5. Tell the backend about the website
Add these lines to `.env` in the project folder:
```
BASIS_PUBLIC_URL=https://basis-sai.vercel.app
BASIS_DEMO_EMAILS=demo@basis.app
```
`BASIS_PUBLIC_URL` lets the website call the API and makes password-reset emails link to the website.

---

## Going online (every time)

1. Double-click **`go-public.bat`**. It:
   - starts the API (or uses the one already running),
   - opens a Cloudflare tunnel,
   - publishes the tunnel address to the `backend-url` branch on GitHub,
   - keeps everything running and reopens the tunnel if it drops.
2. Keep the window open. Set Windows to **never sleep while plugged in**
   (Settings → System → Power → Screen and sleep).
3. Open your Vercel address. It works from any phone or laptop.
4. To go offline, press **Ctrl+C** in that window. The site then says it's offline instead of breaking.

## Updating the website after code changes
Push to GitHub (run `publish-to-github.bat` again). Vercel rebuilds the website automatically. Restart
`go-public.bat` to load new backend code.

## Good to know
- **Safety:** visitors only reach the API, never your files.
  - Requests through the tunnel are treated as remote, never as "this computer".
  - New accounts need an invite from you.
  - Sign-in attempts are rate-limited.
  - Web-source collection can't reach your home network.
- **Your AI key:** the demo account can use **Ask**, which calls the AI provider in your `.env` (limited to 20
  questions a minute for everyone sharing the demo account). If you'd rather not spend that quota, set
  `LLM_PROVIDER=none` while public. Every number in Basis is still computed without AI.
- **The address file** is public on purpose. It's how the website finds the backend. `go-public.bat` overwrites
  that branch each time (always one commit), and Vercel is told to ignore it (`web/vercel.json`).
- **Quick tunnels** are free with no account. Cloudflare gives no uptime guarantee and allows up to 200 requests
  at once, which is plenty for a portfolio project. For a fixed tunnel address, put a domain on Cloudflare
  (~₹800/year) and use a named tunnel.
- **Want it online 24/7 without your PC?** Oracle Cloud's Always Free VM (2 cores, 12 GB) can run the same backend.
  It needs a card for identity checks (not charged).
