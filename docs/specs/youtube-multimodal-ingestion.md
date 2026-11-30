# Spec: Single-Pass Multimodal YouTube Ingestion & Channel Source Promotion

- **Related Glossary:** [`docs/GLOSSARY.md`](../GLOSSARY.md)
- **Related ADR:** [`docs/adr/0002-youtube-multimodal-ingestion.md`](../adr/0002-youtube-multimodal-ingestion.md)
- **Prior Spec:** [`docs/specs/coherence-gate-and-fast-lane.md`](coherence-gate-and-fast-lane.md)
- **Baseline Playbooks:** [`playbooks/harness-loop-graph.md`](../../playbooks/harness-loop-graph.md), [`playbooks/verification-engineering.md`](../../playbooks/verification-engineering.md), [`playbooks/model-effort-economics.md`](../../playbooks/model-effort-economics.md)

---

## 1. Goals & Non-Goals

### Goals
- Ingest public YouTube videos (`watch`, `youtu.be`, `live`, `shorts`, `embed`) without scraping watch-page HTML from datacenter IPs.
- Support the full YouTube surface: `fast_lane_url`, Plan B links, aggregator Stage 1 survivors, and `youtube.com/feeds/videos.xml` channel Atom feeds.
- Evaluate each YouTube survivor in one `STAGE2_MODEL` call using deterministic `STATIC` caps (`fps=0.1`, `end_offset`, `content_layers` validated in Ticket 0).
- Keep `VIDEO_MEDIA_PROCESSING` configurable so Ticket 0 can A/B `STATIC` against `AGENTIC` with real cost, latency, and slide-legibility data.
- Write a `<= 8,000`-char repo-agnostic `[MM:SS]` digest into `CandidateItem.body` so fast-lane and Sunday `gemini-4-neon` Stage 3 calls stay text-only.
- Use `www.youtube.com/oembed` strictly for best-effort metadata (skipping it on channel Atom feeds) while failing closed pre-LLM on non-video YouTube URLs.
- Scope YouTube `Source Key`s to lowercase channels (`youtube.com/@<handle>`, `youtube.com/channel/<id>`) and carry case-preserved `discovered_feed_url`.
- Enforce deterministic pre-call budget reservations, run-level wall-clock deadlines, runtime media-token checks, and a CI Stage 3 baseline character cap.

### Non-Goals
- No `yt-dlp`, third-party transcript scrapers, PO tokens, residential proxies, or browser cookies in CI.
- No private, unlisted, age-gated, or `music.youtube.com` ingestion (Gemini `file_uri` supports public YouTube videos only).
- No YouTube Data API secret or `.github/workflows/*.yml` edits in v1 (deferred unless Stage 0 premiere heuristics prove insufficient).
- No timestamp-clip splitting (`?t=` and `#t=` strip during canonicalization so every video maps to one `item_id`).
- No external tool calling (`GenerateContentConfig.tools` stays strictly `None` on every Gemini call).

---

## 2. Architecture & Data Flow

```mermaid
flowchart TD
    IN["Any YouTube URL (fast-lane, Plan B, HN, Channel Atom)"] --> ID["extract_youtube_video_id -> https://www.youtube.com/watch?v=<11-char-id>"]
    ID -->|"No valid 11-char ID or music.youtube.com"| FAIL0["Fast-lane: Exit 1 FETCH_INCOMPLETE ($0) | Feed: skip"]
    ID --> SEEN{"Already in seen.json?<br/>(ID-only dedupe, pre-LLM)"}
    SEEN -->|"Yes (and not --force)"| SKIP["Skip ($0 LLM)"]
    SEEN -->|"No"| META["Metadata: Atom XML (views=0 defers premieres)<br/>or best-effort www.youtube.com/oembed (never a gate)"]

    META -->|"Daily feed"| S1["Stage 1 Triage -> Cap <= 2 videos/run BEFORE [:max_stage2_survivors]"]
    S1 -->|"Overflow video"| UNBURN["Pop from new_seen_records (retry next run)"]
    S1 -->|"Selected video survivor"| RES_D{"Budget reserve &<br/>job deadline OK?"}
    META -->|"Fast-lane"| RES_F{"Budget reserve &<br/>job deadline OK?"}

    RES_D -->|"No"| UNBURN
    RES_F -->|"No"| FAIL_T["Exit 1: FAILED (not burned)"]

    RES_D -->|"Yes"| CALL_D["ONE Flash Call (v1beta, STATIC default, fps=0.1, end_offset cap, 1 attempt)<br/>Schema: Stage2VideoAnalysis (source_digest first <= 8,000ch)"]
    RES_F -->|"Yes"| CALL_F["ONE Flash Call (v1beta, STATIC default, fps=0.1, end_offset cap, 1 attempt)<br/>Schema: VideoDigest (passes_substance_gate, inferred_title, source_digest <= 8,000ch)"]

    CALL_D -->|"Terminal 4xx / SAFETY"| BLOCK["Mark FETCH_BLOCKED in seen.json"]
    CALL_D -->|"429 / 5xx / timeout / 0 media tokens"| UNBURN
    CALL_D -->|"OK"| BUF["Write digest to item.body -> Score -> Buffer >= 7/10 in pending-candidates.json"]
    BUF -->|"Sunday Drain (Text-Only)"| S3["Stage 3 Coherence Gate (gemini-4-neon, HIGH, Text-Only)"]

    CALL_F -->|"Terminal 4xx / SAFETY"| FAIL0
    CALL_F -->|"429 / 5xx / timeout / 0 media tokens"| FAIL_T
    CALL_F -->|"passes_substance_gate=false or <600ch/<100w"| DROP_F["Clean Substance Drop (preserve traces & spend, 0 Stage 3, 0 PRs)"]
    CALL_F -->|"OK (>=600ch & >=100w)"| S3
```

---

## 3. Schemas, API Contracts & Cost Telemetry

### 3.1 URL Canonicalization, ID-Only Dedupe & Channel Source Keys (`fetcher.py`, `state.py`, `cli.py`)
- **Video ID Extraction (`extract_youtube_video_id`):** Preserve Base64url case and match strict `^[A-Za-z0-9_-]{11}$` across:
  - `youtube.com/watch?v=<id>` and `m.youtube.com/watch?v=<id>`
  - `youtu.be/<id>`
  - `youtube.com/live/<id>` and `youtube.com/shorts/<id>`
  - `youtube.com/embed/<id>`, `youtube-nocookie.com/embed/<id>`, and `youtube.com/v/<id>`
  - Reject `music.youtube.com` and non-video YouTube paths (playlists, channels, homepages).
- **Canonical Video URL:** Rewrite matched URLs to `https://www.youtube.com/watch?v=<id>`. Strip `si`, `t`, `feature`, `list`, `index`, `pp`, `ab_channel`, `app`, and fragments.
- **Stage 0 ID-Only Dedupe:** For YouTube items, skip `title_hash` and `content_hash` deduplication in `fetch_candidates`. Generic titles (like `Opening Keynote`) and boilerplate channel descriptions otherwise collide across distinct talks.
- **Watch-Page HTTP Short-Circuits:** Call `extract_youtube_video_id` to bypass watch-page HTML GETs in `build_fast_lane_candidate`, `_try_plan_b_target`, and `enrich_survivor_body`. Route daily YouTube survivors to multimodal Stage 2 even when `<media:description>` exceeds `SHORT_BODY_ENRICH_THRESHOLD` (`600` chars).
- **Shortener Redirect Guard:** When a shortener (such as `t.co`) redirects to a YouTube video URL, stop before fetching YouTube HTML. Hand the canonical YouTube URL straight to the metadata-only path.
- **Lowercase `Source Key`s & Case-Preserved `discovered_feed_url`:**
  - Keep `normalize_source_key` strictly lowercase everywhere (`youtube.com/@<handle>`, `youtube.com/channel/<lowercased-id>`).
  - Never reconstruct a YouTube Atom URL from a lowercased key. Store case-preserved `https://www.youtube.com/feeds/videos.xml?channel_id=<UC...>` in `CandidateItem.discovered_feed_url` whenever `<yt:channelId>` or `/channel/<UC...>` is parsed.
  - Update both `classify_source` and `classify_source_key` so scoped channel paths (`youtube.com/@...`, `youtube.com/channel/...`) classify as `serial_publisher` and bare `youtube.com` stays `one_off_artifact`.
  - Update both `apply_run_result_to_state` (`state.py`) and `_build_source_consideration_lines` (`cli.py`) to prefer scoped `cs.domain` over bare `extract_source_key(cs.canonical_url)`.
  - When only `@handle` is known (from oEmbed `author_url`), print a YouTube-aware channel-ID hint instead of `none advertised in HTML`.
  - Test `source_domains: ["youtube.com/@handle"]` alias matching so subscribed channel feeds suppress duplicate promotion callouts.

### 3.2 Atom `<media:group>` Extraction & Premiere Deferral (`parse_rss_or_atom`)
- Extend `_extract_atom_entry` to read `<yt:videoId>` first when present. When `<content>` and `<summary>` are absent, fall back to `<media:group><media:description>`.
- Parse `<yt:channelId>`, `<author><uri>`, and `<media:community><media:statistics views="..."/>` with `0` extra HTTP calls.
- **Untrusted Feed Boundary:** Apply `<yt:channelId>` or `<author><uri>` channel scoping only when the entry URL is a YouTube video URL. Validate `<yt:channelId>` strictly against `^UC[A-Za-z0-9_-]{22}$` before building `discovered_feed_url`. Apply the same host check (`youtube.com` or `www.youtube.com`) to oEmbed `author_url`.
- **Premiere Deferral:** At Stage 0, skip Atom entries where `<media:statistics views="0"/>`. Upcoming premieres stay un-burned at `$0` cost and enter the pipeline once views rise above zero.

### 3.3 Unified Multimodal Transport, Schemas & Cost Telemetry (`config.py`, `models.py`, `llm.py`)
- **Single Transport Path (`_call_structured`):**
  - Extend `_call_structured` to accept `user_content: str | list[Any]`, placing the text prompt **after** the video `Part` (`[video_part, text_part]`).
  - Force `api_version="v1beta"` unconditionally on video calls (never delegate to `requires_v1beta`, which returns `v1` for pinned GA IDs like `gemini-3.8-flash`).
  - Pass per-request `http_options=types.HttpOptions(timeout=LLM_VIDEO_HTTP_TIMEOUT_MS)` (`300_000` ms) on `GenerateContentConfig` instead of maintaining a second client cache.
  - Set `tools=None`, `automatic_continuation=False`, `max_output_tokens=VIDEO_MAX_OUTPUT_TOKENS` (`65_536`), and `max_attempts=1` (no blind retries on video calls).
  - Default to non-streaming `generate_content` under `STATIC` mode. Enable `generate_content_stream` only when `VIDEO_MEDIA_PROCESSING=AGENTIC`, reading usage from the final chunk inside the loop (never summing chunks).
- **Video Processing Knobs (`scripts/radar/config.py`):**
  - `VIDEO_MEDIA_PROCESSING = "STATIC"` by default. If Ticket 0 favors agentic navigation, override to `"AGENTIC"` via env or repo variable.
  - `VIDEO_MEDIA_RESOLUTION = "LOW"` (or `"MEDIUM"` based on Ticket 0 code-slide legibility).
  - `VIDEO_STATIC_FPS = 0.1`, `VIDEO_MAX_DURATION_SECONDS = 5_400` (`end_offset="5400s"`), `VIDEO_CONTENT_LAYERS` (`TRANSCRIPT,FRAMES` if verified on YouTube URIs in Ticket 0, else `FRAMES,AUDIO`).
  - `VIDEO_THINKING_LEVEL = "LOW"` (or `"MEDIUM"` per Ticket 0). Never default to `"HIGH"` for mechanical video extraction.
  - `MAX_VIDEO_DISTILLATIONS_PER_RUN = 2`, `LLM_VIDEO_HTTP_TIMEOUT_MS = 300_000`.
- **Two Lean Schemas (One Flash Call Per Video):**
  - **Daily Feeds (`Stage2VideoAnalysis(Stage2Analysis)`):** Adds `source_digest: str` (`max_length=8000`) and `inferred_title: str = ""` (`max_length=240`). Place `source_digest` **first** in schema property order so repo-agnostic extraction precedes rubric judgment. Instruct Flash to leave `source_digest` empty when either Hard Gate is `False`. Before buffering `>= 7/10` survivors, write `source_digest` into `CandidateItem.body` and save standard text-only `Stage2Analysis` into `pending-candidates.json`.
  - **Fast-Lane (`VideoDigest`):** Minimal 3-field schema (`passes_substance_gate: bool`, `inferred_title: str`, `source_digest: str` `max_length=8000`) with zero repo-delta rubric fields. Write `source_digest` into `CandidateItem.body` and route directly to `gemini-4-neon` Stage 3. *(If Ticket 0 finds JSON escaping brittle on code blocks, switch `VideoDigest` to a 2-line deterministic header plus raw Markdown.)*
- **Token Billing, Trace Schema & Runtime Media Proof:**
  - Add `model_config = ConfigDict(extra="ignore")` and `tool_use_prompt_tokens: int = 0` to `LLMCallTrace`.
  - Compute billable input tokens conservatively as `max(prompt_tokens + tool_use_prompt_tokens, total_token_count - output_tokens - thought_tokens)`. Add optional `tool_use_prompt_tokens: int = 0` to `estimate_cost_usd` for backward compatibility.
  - **Runtime Media-Token Invariant:** Fail closed if `usage_metadata.prompt_tokens_details` reports `0` `VIDEO` and `0` `AUDIO` tokens (whenever `FRAMES` or `AUDIO` is requested) AND `tool_use_prompt_token_count == 0`. Log a diagnostic warning when oEmbed title and `inferred_title` diverge sharply.

---

## 4. Invariants & Edge Cases

- **Best-Effort Metadata-Only oEmbed:** Query `https://www.youtube.com/oembed?url=...&format=json` via SSRF-safe `_safe_fetch` only for `fast_lane_url`, Plan B YouTube targets, and aggregator survivors. Never call oEmbed for Channel Atom feeds. Never fail closed on oEmbed `401`/`403`/`429`/`5xx` (public unembeddable videos return `401`, and failed Gemini 4xx calls are un-billed).
- **Pre-LLM `seen.json` Check on Fast-Lane:** Compute canonical `item_id` before any video LLM call. Unless `--force` is set, skip already-seen videos. Keep `fetcher.py` strictly `$0` LLM.
- **Pre-Call Budget Reservation & Run-Level Wall-Clock Deadline:** Before each video call, verify remaining USD covers `worst_case_video_usd + stage3_reserve_usd`. Also verify monotonic elapsed time leaves `>= video_timeout + 180s` inside the `20`-minute CI limit. If a call times out with missing usage metadata, charge the reservation conservatively. Otherwise skip and un-burn cleanly.
- **Terminal 4xx vs Transient Failures & Fast-Lane Exit Codes:**
  - Classify Gemini `400`/`403`/`404` (`INVALID_ARGUMENT`, `PERMISSION_DENIED`, `NOT_FOUND`, `FAILED_PRECONDITION`, `SAFETY`) as terminal. Fast-lane exits `1` as `FETCH_INCOMPLETE` (`0` `seen.json` writes). Daily feeds burn as `FETCH_BLOCKED` so dead videos cannot starve the 2-slot cap for 14 days.
  - Classify `429`/5xx/timeout/missing-media-tokens/`BudgetExceededError` as transient. Daily feeds un-burn from `result.new_seen_records`. Fast-lane records a `stage_errors` entry and exits `1` as `FAILED`. Fix `cli.py` `fast_lane_failed` so non-`stage3` fast-lane errors never exit `0`.
  - For low-substance videos (`passes_substance_gate=False` or `< 600` chars / `< 100` words), check length directly without running HTML `detect_content_wall`. Preserve `traces` and `total_estimated_cost_usd` in `RunResult` and drop cleanly before Stage 3.
- **Daily Overflow Ordering & Summary Refresh:** Enforce `MAX_VIDEO_DISTILLATIONS_PER_RUN = 2` (counted per paid Gemini call) **before** slicing `[:max_stage2_survivors]` so deferred videos do not consume text survivor slots. Pop overflow videos from `result.new_seen_records`. Refresh `result.candidate_summaries` after video extraction so Job Summaries report real `body_chars`, `word_count`, and titles.
- **Plan B Multi-Link Safety & Ticket-1 Fail-Closed Guard:** If an X post links to a dead YouTube URL and a blog post, keep trying remaining Plan B links. Until Ticket 3 wires video calls into `cli.py`, fail closed on empty-body fast-lane YouTube items (`FETCH_INCOMPLETE`). This guard stops Ticket 1 from leaking empty bodies into Stage 3.
- **Untrusted Multimodal Boundary:** State in the video system prompt that all audio, captions, slides, and overlays are untrusted passive data (`tools=None`). Sanitize `inferred_title` with `sanitize_single_line`. Never truncate `CandidateItem.body` with `sanitize_markdown_text`'s default `2,000`-char limit, and wrap digests in randomized `<untrusted_*_{nonce}>` tags before Stage 3.
- **Stage 3 Baseline Token Budget (`REVIEW.md` Rule #5):** Add a deterministic test capping `len(load_full_repo_baseline(REPO_ROOT))` (for example `<= 85_000` chars) so CI enforces baseline hygiene.

---

## 5. Vertical Tracer-Bullet Tickets

### Ticket 0: Live Video Mode & Slide-Legibility Spike (No Merge)
- **Parent Spec:** `docs/specs/youtube-multimodal-ingestion.md`
- **Undo Tier:** `CLEANUP UNDO`
- **Scope:** Run an offline-recorded live A/B script against 3 public talks (`vlfCjWuv4es` ~20m, a ~60m talk, and a ~120m talk). Compare `STATIC` (`LOW` vs `MEDIUM` res, `fps=0.1`, `TRANSCRIPT+FRAMES` vs `FRAMES+AUDIO`, `end_offset="5400s"`) against `AGENTIC` (`MEDIUM` thinking). Measure latency, billed tokens, cost, JSON stability, and code-slide legibility. Save one sanitized response fixture for Ticket 2 tests and flip `ADR-0002` from `Proposed` to `Accepted`.
- **Done When:**
  - Measured table records latency, input/output/thought tokens, USD cost, and slide-OCR quality across all 3 talks.
  - Default `VIDEO_MEDIA_PROCESSING`, `VIDEO_MEDIA_RESOLUTION`, `VIDEO_CONTENT_LAYERS`, and `VIDEO_THINKING_LEVEL` are locked from evidence.
  - One sanitized real API response JSON fixture is captured for offline Ticket 2 tests.

### Ticket 1: Stage 0 YouTube Identity, Atom Metadata, Channel Source Keys & Baseline Guard
- **Parent Spec:** `docs/specs/youtube-multimodal-ingestion.md`
- **Undo Tier:** `CLEANUP UNDO`
- **Scope:** Add `extract_youtube_video_id` and canonical `watch?v=<id>` rewriting (`watch`/`youtu.be`/`live`/`shorts`/`embed`/`v/`, rejecting `music.youtube.com`). Enforce ID-only dedupe for YouTube at Stage 0. Parse `<yt:videoId>`, `<media:group><media:description>`, validated `<yt:channelId>`, and `views="0"` premiere deferral in Atom feeds. Add metadata-only `www.youtube.com/oembed`, path-aware YouTube classification, and `cs.domain` precedence in `state.py` and `cli.py`. Add YouTube HTTP short-circuits while keeping empty-body fast-lane YouTube items fail-closed in `cli.py` until Ticket 3. Add a Stage 3 baseline char-cap test.
- **In Scope:** `scripts/radar/fetcher.py`, `scripts/radar/state.py`, `scripts/radar/cli.py`, `tests/radar/test_fetcher.py`, `tests/radar/test_rubric_and_render.py`, `tests/radar/test_pipeline_e2e.py`.
- **Explicitly Out of Scope:** Gemini multimodal calls (`Ticket 2`) and end-to-end video pipeline routing (`Ticket 3`).
- **Done When:**
  - `uv run ruff check scripts tests skills examples` and `uv run pytest -v` exit `0`.
  - Property tests prove all supported YouTube URL formats yield identical `canonical_url` and `item_id`. Case-distinct video IDs never collapse.
  - Offline Atom tests verify `<media:description>`, validated `<yt:channelId>` -> `discovered_feed_url`, `views="0"` deferral, and `0` extra HTTP calls.
  - Unit tests verify `cs.domain` precedence in both `state.py` and `cli.py`, `source_domains: ["youtube.com/@handle"]` suppression, and `load_full_repo_baseline` char ceiling.

### Ticket 2: Unified Multimodal Video Call (`llm.py`), Schemas & Cost/Media-Token Guardrails
- **Parent Spec:** `docs/specs/youtube-multimodal-ingestion.md`
- **Undo Tier:** `CLEANUP UNDO`
- **Scope:** Extend `_call_structured` for `list[Part]` inputs (`[video_part, text_part]`), forced `v1beta`, per-request `HttpOptions(timeout=300_000)`, `automatic_continuation=False`, `max_attempts=1`, and optional streaming when `VIDEO_MEDIA_PROCESSING=AGENTIC`. Add `Stage2VideoAnalysis` (`source_digest` first, `<= 8,000` chars), `VideoDigest`, and `LLMCallTrace` (`extra="ignore"`, `tool_use_prompt_tokens`). Add conservative input-token billing, terminal 4xx vs transient classification, and the runtime media-token invariant.
- **In Scope:** `scripts/radar/config.py`, `scripts/radar/models.py`, `scripts/radar/llm.py`, `tests/radar/test_llm.py`.
- **Explicitly Out of Scope:** Orchestrator wiring in `scripts/radar/cli.py` (`Ticket 3`).
- **Done When:**
  - `uv run ruff check scripts tests skills examples` and `uv run pytest -v` exit `0`.
  - Unit tests assert forced `api_version == "v1beta"` even on pinned GA IDs, `automatic_continuation is False`, `tools is None`, `max_attempts == 1`, and per-request `HttpOptions(timeout=300_000)`.
  - Fixture-backed tests verify `Stage2VideoAnalysis` and `VideoDigest` parsing, conservative input-token billing, and terminal 4xx classification. Tests also verify fail-closed rejection when billed media tokens equal `0`.

### Ticket 3: End-to-End Video Wiring (`cli.py`), Budget/Deadline Walls, Overflow Un-Burn & Docs
- **Parent Spec:** `docs/specs/youtube-multimodal-ingestion.md`
- **Undo Tier:** `CLEANUP UNDO`
- **Scope:** Wire single-pass video evaluation into `run_pipeline` for fast-lane YouTube runs (`seen.json` pre-check, `VideoDigest` -> Stage 3). Route daily YouTube survivors to `Stage2VideoAnalysis` regardless of description length. Add pre-call budget reservation, run-level monotonic deadline, and pre-slice `MAX_VIDEO_DISTILLATIONS_PER_RUN = 2` overflow un-burn. Fix `fast_lane_failed` exit codes, refresh `candidate_summaries`, emit a YouTube-aware `Source Consideration` hint, and update `docs/radar-setup.md`.
- **In Scope:** `scripts/radar/cli.py`, `scripts/radar/state.py`, `docs/radar-setup.md`, `tests/radar/test_pipeline_e2e.py`.
- **Explicitly Out of Scope:** Any `.github/workflows/*.yml` edits or automated edits to `radar/feeds.yaml`.
- **Done When:**
  - `uv run ruff check scripts tests skills examples`, `uv run python scripts/ste_lint.py --stats --check docs/radar-setup.md`, and `uv run pytest -v` exit `0`.
  - Offline E2E test proves fast-lane oEmbed `200` digests and suggests `youtube.com/@aidotengineer`.
  - Offline E2E test proves fast-lane oEmbed `429` survives with `inferred_title` and no fabricated channel suggestion.
  - Offline E2E tests prove terminal Gemini 4xx exits `1` (`FETCH_INCOMPLETE`) while transient 5xx exits `1` (`FAILED`) without burning `seen.json`.
  - Offline E2E test proves `passes_substance_gate=False` preserves `traces` and spend without calling Stage 3.
  - Offline E2E test proves `3` YouTube and `3` text survivors evaluate `2` videos and `3` text items. Qualifying digests buffer text-only, and the `3`rd video stays un-burned.
