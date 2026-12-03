я# TikTok Search Scraper (Playwright + network interception)

A Python script that collects public TikTok data the way a visitor would see it. It opens
`https://www.tiktok.com`, searches for a keyword, switches to the **Videos** tab and takes the
**first 5 posts** together with the **first comments of each post**.

All data comes from TikTok's own web API responses, which Playwright intercepts. HTML is used for
navigation only: clicks, typing and closing overlays. Nothing is parsed from the page markup.

A ready result is committed in [`output/sample_travel.json`](output/sample_travel.json).

## How it works

```text
tiktok.com ──► search box ──► "Videos" tab ──► open card #1 ──► "next video" ×4
                                   │                  │                 │
              GET /api/search/item/full/   GET /api/comment/list/?aweme_id=…  (per post)
                                   │                  │
                        page.on("response")  ──►  ApiCapture buffer  ──►  parsers  ──►  JSON
```

| Data | Intercepted endpoint | Triggered by |
|---|---|---|
| Posts (video/photo), author, stats, music, media URLs | `GET /api/search/item/full/` (`item_list[]`) | clicking the **Videos** tab |
| Comments of a post | `GET /api/comment/list/?aweme_id=<id>&count=20&cursor=0` | opening the post in the in-page viewer / "next video" |

- The page itself builds and signs every request (`msToken`, `X-Bogus`, `X-Gnarly`). The script only
  listens to `page.on("response")`, so it never calls the API on its own.
- The post order follows `item_list`, which matches the on-screen card order. Ads and LIVE cards are skipped.
- Comments are routed to their post by the `aweme_id` query parameter. Every comment also stores
  `video_id`, and the output nests comments inside their post.
- Each normalized record keeps the untouched API object in `raw`, so no public field is lost.

## Requirements

- Python ≥ 3.13 and [uv](https://docs.astral.sh/uv/)
- **Google Chrome** installed (recommended, see [Captcha & anti-bot](#captcha--anti-bot-approach)).
  Without it the script falls back to Playwright's bundled Chromium.
- A desktop session. The browser runs in headed mode by default, so a human can solve a captcha if one appears.

## Setup

```bash
uv sync
uv run playwright install chromium   # fallback browser; Chrome itself is used if installed
```

## Usage

```bash
uv run tiktok-scraper --keyword travel
# or: uv run python -m tiktok_scraper --keyword travel
```

```text
[step] home
[step] search
[step] videos-tab
captured 5 posts from search API
[step] video 1/5
  7651278417266068769: 19 comments (total 549)
...
Saved 5 videos, 83 comments in 12.7s → output/tiktok_travel_20261203_155045.json
```

| Option | Default | Description |
|---|---|---|
| `--keyword` | `travel` | Search query |
| `--videos` | `5` | Number of posts from the "Videos" tab, 1–5. TikTok renders only 6 result cards for guests, so later posts cannot be opened for comments |
| `--output` | `output/tiktok_<keyword>_<ts>.json` | Result path |
| `--browser-channel` | `chrome` | `chrome`, `msedge` or `chromium` (bundled) |
| `--profile-dir` | `.browser-profile` | Persistent browser profile (cookies are reused between runs) |
| `--headless` | off | Run without a window (a captcha cannot be solved then) |
| `--captcha-timeout` | `300` | Seconds to wait for a human to solve a captcha |
| `--more-comments` | off | Also scroll the comment panel to load up to 3 more batches |
| `--fast` | off | No human pauses and no wait for the home feed: ~9.5 s instead of ~11.5 s, with a higher captcha risk |
| `--careful` | off | Slower human-like pacing (2.5–4.5 s pauses, 120 ms/key) if captchas show up often |
| `--locale` | `en-US` | Browser UI locale |
| `--slow-mo` | `0` | Playwright slow motion (ms), useful for demos |
| `-v, --verbose` | off | Log every intercepted API URL |

Exit codes: `0` complete, `2` partial result (fewer posts, per-post errors or an unsolved captcha),
`1` no posts captured, `130` interrupted. **The JSON file is always written**, including on errors
and Ctrl+C.

## Output

One JSON document per run. The full JSON Schema is in
[`schema/output.schema.json`](schema/output.schema.json).

```jsonc
{
  "keyword": "travel",
  "started_at": "2026-12-03T14:50:45Z", "finished_at": "2026-12-03T14:50:58Z",
  "requested_videos": 5, "collected_videos": 5,
  "source": {"search_endpoint": "/api/search/item/full/", "comment_endpoint": "/api/comment/list/"},
  "notes": ["existing browser profile reused (cookies/session kept between runs)", "browser: chrome", "run duration: 12.7s"],
  "errors": [],
  "videos": [
    {
      "position": 1,
      "id": "7651278417266068769",
      "post_type": "video",                       // or "photo" (image carousel)
      "url": "https://www.tiktok.com/@laraaaws/video/7651278417266068769",
      "description": "Sooo worth it 🤍 #foryou #switzerland #travel #dolomites #italy ",
      "created_ts": 1781452084, "created_at": "2026-06-14T15:48:04Z",
      "language": "en",
      "author": {"id": "106613560272625664", "username": "laraaaws", "nickname": "lara",
                 "followers": 14600, "following": 641, "total_likes": 5200000, "video_count": 465, "verified": false,
                 "avatar_url": "https://…", "bio": "…", "profile_url": "https://www.tiktok.com/@laraaaws"},
      "stats": {"likes": 176200, "comments": 549, "views": 1000000, "shares": 13800, "saves": 37200, "reposts": 0},
      "hashtags": ["foryou", "switzerland", "travel", "dolomites", "italy"], "mentions": [],
      "music": {"id": "7182285600846088966", "title": "we are the people", "original": true, "duration": 37,
                "play_url": "https://…", "cover_url": "https://…"},
      "media": {"duration": 35, "width": 576, "height": 1024, "ratio": "540p", "cover": "https://…",
                "origin_cover": "https://…", "dynamic_cover": "https://…", "play_url": "https://…",
                "download_url": "https://…", "images": []},
      "flags": {"is_ad": false, "comments_status": 0, "comments_disabled": false, "duet_enabled": true, "...": "..."},
      "comments_total": 549, "comments_has_more": true, "comments_note": null,
      "comments": [
        {
          "id": "7651547926636938006",
          "video_id": "7651278417266068769",     // == parent videos[].id
          "text": "I see traveling not as spending money but as investing them",
          "created_ts": 1781514867, "created_at": "2026-06-15T09:14:27Z",
          "likes": 15204, "reply_count": 13, "language": "en",
          "is_pinned": false, "liked_by_author": false,
          "author": {"id": "7339910466917680160", "username": "jakey0926", "nickname": "Jakey", "avatar_url": "https://…"},
          "raw": { /* original comment object */ }
        }
      ],
      "raw": { /* original item object from /api/search/item/full/ */ }
    }
  ]
}
```

Values that are absent in the source are written as `null` and never left out.

**Comments turned off.** The search API already reveals this: `itemCommentStatus = 3` with
`commentCount = 0`, while regular posts have `itemCommentStatus = 0`. Such a post gets
`flags.comments_disabled: true`, `"comments": []` and `"comments_note": "comments turned off"`. It is
still opened in the viewer so the "next video" sequence stays intact, but the script waits only 2 s
for comments instead of the usual 25 s, and the post does not count as an error.

## Captcha & anti-bot approach

What happens in practice:

1. **Captcha: human-in-the-loop.** Before and after every navigation step the script looks for captcha
   containers (`#captcha-verify-container-main-page`, captcha iframes and similar). When it finds one,
   it prints `[captcha] … solve it in the browser window`, polls every 2 s for up to `--captcha-timeout`
   seconds, and then **continues the same step** (it retries the step once if needed). If the captcha
   is not solved in time, the script saves what it has and exits with code 2.
2. **Lowering the captcha / anti-bot rate:**
   - It drives the **installed Google Chrome** (`channel="chrome"`). With Playwright's bundled Chromium,
     TikTok answered the Videos-tab search API with *HTTP 200 and an empty body*, while real Chrome got the data.
   - It uses a **persistent profile** (`.browser-profile/`), so cookies, `ttwid` and the device id survive
     between runs. A warm profile completes a run in about 12 s.
   - **Pacing**: the script waits until the page has made its own signed API call (home feed, Top results),
     pauses 0.5–1.5 s, and pastes the keyword. `--fast` drops the pauses and the home-feed wait.
     `--careful` switches to 2.5–4.5 s pauses and key-by-key typing at 120 ms/key. Navigation is strictly sequential through the real UI.
   - `--disable-blink-features=AutomationControlled` and `--mute-audio` are set, the viewport and locale are realistic,
     and there are no parallel sessions.
3. **Distrusted profiles.** TikTok trusts some new device ids and not others: about half of the fresh
   profiles got empty search answers, and a distrusted profile stayed distrusted on later runs. The
   script detects the empty answers and restarts from the home page once. If that does not help, it
   **moves the profile aside** (`.browser-profile.distrusted-<ts>`; only the newest 3 archives are kept)
   and retries with a fresh profile, up to 3 profiles in total. Every retry waits with exponential
   backoff and jitter (3 s base: 1.5–3 s, then 3–6 s, …, capped at 30 s), so retries never come at
   fixed intervals. Captcha polling is jittered as well (2 s ± 25 %).

   | Situation | Typical duration |
   |---|---|
   | Warm profile | ~11.5 s (`--fast`: ~9.5 s) |
   | Fresh profile, trusted immediately | ~25–30 s |
   | Distrusted profile → rotated to a fresh one | ~45 s |
4. **Login wall and onboarding (no login is performed).** Guests get a blocking "Log in to TikTok" modal
   (`#app` becomes `inert`), a "What would you like to watch on TikTok?" interests modal (closed with
   its ×, nothing selected), and later a "Log in to see more search results" prompt. The script declines optional
   cookies, clicks the modal close button when present, injects CSS that hides the login modal and
   restores pointer events, and removes the `inert` attribute. Modal nodes are **hidden, never removed**,
   because removing them crashed TikTok's React app. No form is submitted and no credentials are used.

## Edge cases

| Case | Behaviour |
|---|---|
| Ads, LIVE cards, duplicates in the results | Skipped; the next real posts are taken |
| Fewer than N posts | Scrolls for more results; otherwise saves what exists, note `only N of M`, exit 2 |
| Comments turned off | Detected from the search API (`itemCommentStatus`, `item_control.can_comment`); 2 s wait, no error |
| Comment request fails (network) | TikTok's page retries it by itself; the script waits up to 25 s, then records `timeout` |
| `comments: null` although the post has comments | Recorded in `errors` (exit 2). Re-opening the post or loading its page does not refetch: TikTok serves the cached answer |
| Content-warning screen over a post | If no comments arrive within 6 s, clicks **Watch** and keeps waiting |
| Ad or LIVE between posts in the viewer | Presses "next" up to 3 times, then falls back to closing the viewer and clicking the card |
| Photo (carousel) post | The next post is opened by its card, because the carousel has its own arrows |
| Non-English TikTok UI (follows the IP region) | The Videos tab is picked by position; the API response and URL confirm it |
| Profile already used by another run or Chrome window | Clear error, exit 1; never falls back to Chromium on that profile |
| Browser window closed mid-run | Partial results saved, `browser window was closed before the run finished` |
| Distrusted profile | Restart, then a fresh profile (up to 3); only the newest 3 archived profiles are kept |
| Captcha | Waits for a human (headed); in headless mode stops and marks unreached posts as skipped |

## Development

```bash
uv run pytest -q                      # offline tests on real (trimmed) API fixtures
uv run ruff check . && uv run ruff format --check .
uv run pyright
```

```text
src/tiktok_scraper/
├── cli.py          # argparse, exit codes, summary line
├── config.py       # defaults
├── selectors.py    # every DOM selector / endpoint path in one place
├── browser.py      # Chrome launch (persistent profile), overlay neutralizer
├── interceptor.py  # page.on("response") → buffers; waits; empty-body detection
├── navigator.py    # home → search → Videos tab → viewer → next (DOM for navigation only)
├── captcha.py      # detection + wait for human
├── parsers.py      # pure JSON → dataclass mapping (unit-tested)
├── models.py       # Run / Video / Author / Comment
├── scraper.py      # orchestration, per-post error isolation, always writes output
└── output.py       # JSON writer
```

## Limitations

- TikTok's markup and API change often. Selectors live in `selectors.py`. Field mapping is best effort,
  and `raw` always keeps the original objects.
- Search results depend on region, IP and time. The sample was collected from Poland as a guest.
- Only top-level comments are collected (reply counts are included). By default each post gets the
  first batch only, which is usually 15–20 comments after TikTok's own filtering.
- In headed runs no captcha appeared during development, so the manual-solve path was not tested
  against a live captcha. In headless mode a captcha did appear after a few runs; it was detected and
  the run stopped with partial results.
- `--headless` works on a warm profile, but TikTok shows captchas sooner there, and nobody can solve them.
- Photo posts and content-warning screens never showed up in the "Videos" tab during testing (region PL,
  guest), so those two paths are defensive and were not tested live.
