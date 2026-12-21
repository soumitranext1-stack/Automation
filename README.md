# Sudip Ki Raat — Automation (`soumitranext1-stack/Automation`)

Automated 2026 Indian urban horror reel studio with daily 3-draft generation at **9:00 AM IST**, manual review & approval dashboard (`index.html`), word-by-word Hinglish captions, custom thumbnails, token-health banners, and modular publishers for **Instagram Reels**, **Facebook Page ("Sudip Ki Raat")**, and **YouTube Shorts**.

## Files
- `bot.py`: Main story, TTS narration, ducked SFX audio mix, rendering, and publish CLI (keeps legacy `def kabir` wrapper delegating to `sudip`).
- `character_config.py`: Locked realistic character bible for **Sudip**, Act 1–3 horror progression, and photorealistic AI video prompt builder.
- `captions.py`: Word-by-word & phrase-synced Hinglish caption timing cues + SRT export.
- `thumbnails.py`: Act-aware vertical thumbnail generator (doorway/peephole/white-eye split reveal).
- `publishers.py`: Modular Instagram Reels, Facebook Page (`Sudip Ki Raat`), and YouTube Shorts adapters + Meta/YouTube token expiry inspection.
- `.github/workflows/daily.yml` (and synced `daily.yml`): 422-safe workflow running at `30 3 * * *` (9:00 AM IST) with `make`, `post`, `cleanup`, and `check_tokens`.
- `index.html`: Self-contained review dashboard (works both on GitHub Pages and served locally on port `3000` via `server.js`).
- `state.json`: Persistent 5-part sequel state with A/B comment voting and red losing-branch recap continuity.

## Setup Checklist
1. Add GitHub Secrets (`Settings -> Secrets and variables -> Actions`):
   - Required: `GEMINI_API_KEY`
   - Instagram Reels: `IG_USER_ID`, `IG_TOKEN`
   - Facebook Page (`Sudip Ki Raat`): `FB_PAGE_ID`, `FB_PAGE_TOKEN`
   - Optional exact Meta expiry days: `META_APP_ID`, `META_APP_SECRET`
   - YouTube Shorts: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`
2. Local test command:
   ```bash
   python bot.py check-tokens
   python bot.py make 1 1   # quick single draft test
   python bot.py make 0 3   # full 3-draft 9:00 IST batch
   ```
3. Verify daily 9:00 AM IST run:
   - Check Actions tab for `Sudip Ki Raat Reel Automation` (`cron: "30 3 * * *"`).
   - Open `index.html`, review the 3 drafts (video, thumbnail, live word-by-word captions, AI video prompts), verify token health banners, and click the platform publish button only on the draft you approve.