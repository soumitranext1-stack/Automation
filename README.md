# Sudip Ki Raat — Automation (`soumitranext1-stack/Automation`)

Automated 2026 Indian urban horror reel studio with daily 3-draft generation at **9:00 AM IST**, manual review & approval dashboard (`index.html`), word-by-word Hinglish captions, custom thumbnails, token-health banners, and modular publishers for **Instagram Reels**, **Facebook Page ("Sudip Ki Raat")**, and **YouTube Shorts**.

## Files
- `stories_bank.json` & `STORY_BANK.md`: 18 original grounded Indian urban/highway/apartment horror stories (~110–130s each) with spoiler-free 0–5s hooks, ticking-clock tension, A/B branching, and Act 1–3 reveals.
- `assets/` & `assets/manifest.json`: Pre-built 2D SVG library (`backgrounds/`, `props/`, `characters/sudip/` states: `neutral`, `tense`, `shocked`, `reveal`) with strict non-overlapping safe zones.
- `asset_resolver.py`: Deterministic 4-tier resolver (`exact` → `fallback_chain` → `tag_match` → `generic`) logging every fallback into `state.json` under `asset_fallbacks`.
- `bot.py`: Main story expander, strictly 2D renderer, TTS narration (speaking beats only), ducked SFX audio mix, and publish CLI (keeps legacy `def kabir` wrapper delegating to `sudip`).
- `character_config.py`: Locked realistic character bible for **Sudip**, Act 1–3 horror progression, 110–130s duration bounds, and photorealistic AI video prompt builder.
- `captions.py`: Word-by-word & phrase-synced Hinglish caption timing cues + SRT export.
- `thumbnails.py`: Act-aware vertical thumbnail generator (doorway/peephole/white-eye split reveal).
- `publishers.py`: Modular Instagram Reels, Facebook Page (`Sudip Ki Raat`), and YouTube Shorts adapters + Meta/YouTube token expiry inspection.
- `.github/workflows/daily.yml` (and synced `daily.yml`): 422-safe workflow (9 inputs) running at `30 3 * * *` (9:00 AM IST) with `make`, `post`, `cleanup`, and `check_tokens`, including optional `story_id` targeting and `asset_fallbacks` persistence.
- `index.html`: Self-contained icon-first review dashboard (works both on GitHub Pages and served locally on port `3000` via `server.js`) with fullscreen player, delete-all cleanup, Story ID override, ticking-clock chips, and asset fallback alerts.
- `state.json`: Persistent 5-part sequel state with `bank_index`, `used_story_ids`, `asset_fallbacks`, A/B comment voting, and red losing-branch recap continuity.

## Setup Checklist
1. Add GitHub Secrets (`Settings -> Secrets and variables -> Actions`):
   - Required: `GEMINI_API_KEY`
   - Instagram Reels: `IG_USER_ID`, `IG_TOKEN`
   - Facebook Page (`Sudip Ki Raat`): `FB_PAGE_ID`, `FB_PAGE_TOKEN`
   - Optional exact Meta expiry days: `META_APP_ID`, `META_APP_SECRET`
   - YouTube Shorts: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`
2. Local test commands:
   ```bash
   python bot.py check-tokens
   python bot.py resolve-asset petrol_pump      # test exact/fallback asset resolution
   python bot.py make 1 1 sk_01_flat304_knock   # single draft test for a specific bank story
   python bot.py make 0 3                       # full 3-draft 9:00 IST batch from stories_bank.json
   ```
3. Verify daily 9:00 AM IST run:
   - Check Actions tab for `Sudip Ki Raat Reel Automation` (`cron: "30 3 * * *"`).
   - Open `index.html`, review the 3 drafts (video, thumbnail, ticking clock, live word-by-word captions, AI video prompts, fallback alerts), verify token health banners, and click the platform publish button only on the draft you approve.