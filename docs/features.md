# Keryx — Supported Features

What the app does today, in one list. How it works lives in
[architecture/c4.md](architecture/c4.md); keep this file to one line per feature.

## Ingestion

### Feeds
- RSS ingestion every 30 min from 71 feeds across 47 publishers (Railway cron → `POST /admin/ingest`)
- Dedup by exact article URL (upsert; existing rows keep their date)
- Publishers flagged as paywalled

### Content extraction
- Article text extraction (trafilatura, browser User-Agent); blocked or unparseable pages stay title-only

## Enrichment

### Classification
- Single-tag classification: 7 topics, 30 tags, batched Haiku calls; no confident match → Uncategorized
- Quizzes, reader polls and live coverage are rejected (not news)
- Entity extraction (entities, aliases, article links)
- Region tagging: countries and alliances, with a role per article (subject, involved, mentioned)

### Story grouping
- Story grouping: Voyage embeddings of headline + RSS summary find candidate stories (cosine ≥ 0.85, 14-day pool, any tag); a Haiku "same story?" check confirms which ones the article joins, and only confirmed stories merge
- Stories split into updates (developments) by Haiku; the story gets a neutral title once it has two updates
- Story title revision: the story overview call replaces a title only when it no longer fits (new main subject, much wider scope, or misleading), never for rewording or a new outcome, at most once every 24 h
- Story TLDR (Haiku): 2–3 sentences of background and where things stand, for stories with 3+ updates, rewritten at ingest whenever the story's update count changes
- Update headlines and 1–2 sentence summaries (Haiku), written once and shared by all readers
- Breaking news flag: Haiku judges each new update once, at a world-news bar (catastrophic disasters and accidents, world-shocking attacks, wars and coups; not regional incidents, even deadly ones; only decisive turning points in ongoing stories); it counts for 24 h
- On-demand re-split of recent stories from the Inngest dashboard (no endpoint)

### Learned interests
- Daily job weighs entities from the reader's article opens (last 30 days)

## News

### All news
- Ranked feed: tag weight + region weight + entity rules + learned entity signal + saved story boost (+1) + breaking news boost (+2, 24 h, if Include breaking news is on) + recency decay (12 h half-life)
- Precomputed per reader (top 1,000 items), rebuilt on ingest, login and settings changes
- Grouped items: an update with several articles shows as one group
- Story marker: items from a multi-update story show the story title and earlier updates, linking to the story page
- Breaking news: a red rule on the left and "Breaking" in red in the source line, for breaking items under 24 h old (if Include breaking news is on)
- Topic filter pills

### Top stories
- Default tab on `/news`: top 10 / 15 / 20 stories for the past day, week or month
- Score: affinity + 2 × importance (distinct publishers), +1 for a saved story and +2 for breaking news (24 h, if Include breaking news is on) when personalized; week and month need 2+ publishers
- Breaking stories get a red rule on the left and a red Breaking chip
- Personalized switch (off = importance only; mutes still apply)
- Timeline by day, with New and Updated markers since the last visit
- Story TLDR on cards of stories with 3+ updates: two lines while collapsed, the whole TLDR above the updates when open
- Live refresh over SSE when new summaries are written, or a story's TLDR or title changes
- "Matched" line for explicitly followed entities

### Story pages
- Story page (`/stories/:id`): title, topics, regions, the TLDR in a grey box (stories with 3+ updates), every update with headline, summary and sources; breaking updates say "Breaking" in red under the headline
- Summaries written lazily when a story is opened, pushed over SSE
- Share a story (from Top stories or the story page): the phone's share sheet, or on desktop a popover with the link and Copy link
- Share links (`/s/:id`) show a preview card in messaging apps (title, the TLDR else the latest update, fixed image) and open the story; signed-out readers land on sign-in

### Story chat

- "Ask about this story" on a story page opens a chat: docked to the right on desktop, a bottom sheet on phones
- Three starters ("What's the background?", "What changed most recently?", "Who are the key players?") or a question of your own; follow-ups keep the conversation
- Answers stream in from Claude Haiku and use only Keryx's coverage of the story; they render as formatted text (lists, bold, links), facts carry numbered citation chips that open the article, and general background is marked and muted
- 30 questions per reader per day (the count shows once fewer than 10 are left), 10 questions per chat (then "New chat")
- Cut-off and failed answers can be retried; they don't count against the day's questions
- Nothing is saved for the reader: closing the page ends the chat. Questions and answers are logged for quality review

### Bookmarks
- Article bookmarks and a Bookmarked tab
- Save a story (from Top stories or the story page); bookmarks follow the story through merges
- Bookmarked splits into News and Stories tabs (`?saved=stories`); the badge counts both
- Saved stories list, most recently active first, with an Updated marker until the story is opened

## Personalisation

### Preferences
- Topics: Muted / Normal / Priority per tag
- Regions: Fewer / Normal / Priority per country or alliance
- Entities: search, then Follow / Less / Mute
- Muted tags and muted entities are removed from the feed and Top stories
- Feed: Include breaking news (on by default) and Hide paywalled articles in All news, saved per reader, applied straight away

### Newsletters
- Daily or weekly, at a chosen local hour (and weekday for weekly), in the reader's timezone
- Topic paragraphs written by Claude Sonnet, sent via Resend
- One-click unsubscribe (List-Unsubscribe headers and a public endpoint)
- Unsubscribe link in the email opens a public page that unsubscribes without login
- Skipped when there's no news in the window or the email isn't verified

## Accounts

### Authentication
- Email + password signup, cookie session auth
- Email verification and password reset (Resend)

### Onboarding & settings
- Onboarding: pick topics, then regions
- Settings page with Topics, Regions, Entities, Feed and Newsletter tabs
- Light / dark theme toggle (defaults to the system setting, remembered per browser)

## Admin

### Access
- Superuser-only `/admin` area (also reachable with the static `X-API-Key`)

### Monitoring & management
- News feeds table with per-feed stats
- Tagging health panel (classification status counts)
- Email to `ADMIN_NOTIFICATION_EMAIL` whenever someone creates an account (Resend)
- Manage feeds, tags and tag categories via the admin API

## Not supported

- The daily Briefing (replaced by Top stories, KER-237)
- Up/down votes (KER-189; learned entity signals replaced them)
- On-demand article summaries (KER-183)
