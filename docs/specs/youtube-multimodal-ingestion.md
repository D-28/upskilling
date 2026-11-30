# Spec: Two-Stage Agentic YouTube Ingestion & Channel Source Promotion

- **Related Glossary:** [`docs/GLOSSARY.md`](../GLOSSARY.md)
- **Related ADR:** [`docs/adr/0002-youtube-multimodal-ingestion.md`](../adr/0002-youtube-multimodal-ingestion.md)
- **Prior Spec:** [`docs/specs/coherence-gate-and-fast-lane.md`](coherence-gate-and-fast-lane.md)
- **Baseline Playbooks:** [`playbooks/harness-loop-graph.md`](../../playbooks/harness-loop-graph.md), [`playbooks/verification-engineering.md`](../../playbooks/verification-engineering.md), [`playbooks/model-effort-economics.md`](../../playbooks/model-effort-economics.md)

---

## 1. Goals & Non-Goals

### Goals
- Ingest public YouTube videos (`watch`, `youtu.be`, `live`, `shorts`) without scraping HTML watch pages from datacenter IPs.
- Support the full YouTube surface: `fast_lane_url`, Plan B links, aggregator Stage 1 survivors, and `youtube.com/feeds/videos.xml` channel Atom feeds.
- Validate public availability via `youtube.com/oembed`, failing closed (`FETCH_INCOMPLETE`, `$0` LLM) on `401`/`403`/`404` while tolerating transient `429`/`5xx` on valid IDs.
- Distill 30–120+ minute talks on `STAGE2_MODEL` (`gemini-flash-latest`, `AGENTIC` on `v1beta`) with `REPO_INVENTORY` into a `<= 16,000`-char `[MM:SS]` Markdown dossier.
- Capture spoken mechanisms, on-screen slides, code diffs, diagrams, and caveats inside that `CandidateItem.body` dossier.
- Keep `STAGE3_MODEL` (`gemini-4-neon`, `HIGH`) in the Smart Zone by passing bounded text from fast-lane and `pending-candidates.json` runs.
- Scope YouTube `Source Key`s to channels (`youtube.com/@<handle>` or `youtube.com/channel/<id>`) as `serial_publisher` for Two-Tier Source Promotion.

### Non-Goals
- No `yt-dlp`, third-party transcript scrapers, PO tokens, residential proxies, or browser cookies in CI.
- No private or unlisted YouTube video ingestion (Gemini `file_uri` supports public YouTube videos only).
- No timestamp-clip splitting (`?t=` and `#t=` strip during canonicalization so every video maps to one `item_id`).
- No `/shorts/` special-case filter (Shorts canonicalize and pass through the same pipeline and substance gates as long-form talks).
- No external tool calling (`GenerateContentConfig.tools` remains strictly `None` on every Gemini call).

---

## 2. Architecture & Data Flow

```mermaid
flowchart TD
    FL["Fast-Lane URL or Plan B Link (youtu.be / youtube.com)"] --> CANON["Canonicalize to https://www.youtube.com/watch?v=<11-char-id>"]
    CANON --> OEMBED["GET youtube.com/oembed?url=...&format=json"]
    OEMBED -->|"HTTP 401 / 403 / 404 or Bad ID"| FAIL["Exit 1: FETCH_INCOMPLETE ($0 LLM, not marked seen)"]
    OEMBED -->|"HTTP 200 (title + channel) or Transient 429/5xx"| DISTILL["Video Distillation (gemini-flash-latest, v1beta, AGENTIC, stream 300s)<br/>Input: YouTube file_uri + REPO_INVENTORY"]

    FEEDS["Scheduled Feeds (YouTube Channel Atom / HN / Linklogs)"] --> S0["Stage 0 Parse (<media:description>, <yt:channelId>) + Stage 1 Triage"]
    S0 -->|"SURVIVOR (<= 2 videos/run, overflow un-burned)"| OEMBED_S2["Optional oEmbed Metadata + Video Distillation (gemini-flash-latest, AGENTIC)"]

    DISTILL --> GATE{"is_substantive_tech_talk=true<br/>AND >=600ch & >=100w?"}
    GATE -->|"No (trailer, music, unavailable)"| FAIL
    GATE -->|"Yes (CandidateItem.body <= 16,000ch)"| S3["Stage 3 Coherence Gate (gemini-4-neon, HIGH, Text-Only)"]

    OEMBED_S2 --> GATE_S2{"Passes Video Sufficiency Gate?"}
    GATE_S2 -->|"No"| BLOCKED["Mark FETCH_BLOCKED in seen.json"]
    GATE_S2 -->|"Yes"| S2["Stage 2 Rubric Delta -> Buffer >= 7/10 in pending-candidates.json"]
    S2 -->|"Sunday Drain (Text-Only, No Re-Watch)"| S3
```

---

## 3. Schemas, API Contracts & Cost Telemetry

### 3.1 URL Canonicalization & Channel Source Keys (`scripts/radar/fetcher.py`)
- **Video ID Extraction (`extract_youtube_video_id`):** Match strict `^[A-Za-z0-9_-]{11}$` across:
  - `youtube.com/watch?v=<id>` and `m.youtube.com/watch?v=<id>`
  - `youtu.be/<id>`
  - `youtube.com/live/<id>`
  - `youtube.com/shorts/<id>`
- **Canonical Video URL:** Rewrite matched video URLs to `https://www.youtube.com/watch?v=<id>`, dropping `si`, `feature`, `t`, `list`, `index`, and fragments.
- **Channel Source Scoping (`extract_source_key` & `classify_source`):**
  - `youtube.com/@<handle>` maps to `youtube.com/@<lowercased-handle>` (`serial_publisher`).
  - `youtube.com/channel/<UC...>` or `feeds/videos.xml?channel_id=<UC...>` maps to `youtube.com/channel/<UC...>` (`serial_publisher`).
  - `resolve_feed_hint` preserves the case-sensitive `UC...` channel ID to emit `https://www.youtube.com/feeds/videos.xml?channel_id=<UC...>`.
  - Bare `youtube.com/watch?v=<id>` before channel metadata resolution maps to `youtube.com` (`one_off_artifact`).
  - When oEmbed (`author_url`) or Atom (`<yt:channelId>` / `<author><uri>`) resolves the channel, `CandidateItem.domain` updates to the scoped channel key.
  - When `channel_id` is known, `CandidateItem.discovered_feed_url` records `https://www.youtube.com/feeds/videos.xml?channel_id=<UC...>`.
  - Subscribed feeds in `radar/feeds.yaml` may list `source_domains: ["youtube.com/@handle"]` aliases so `is_source_subscribed` suppresses duplicate callouts.

### 3.2 Atom `<media:group>` Extraction (`parse_rss_or_atom`)
- Extend `_extract_atom_entry` to fall back to `<media:group><media:description>` when `<content>` and `<summary>` are absent.
- Capture `<yt:channelId>` and `<author><uri>` from Atom XML so entries populate `discovered_feed_url` and channel `domain` with `0` extra HTTP calls.

### 3.3 Video Distillation Envelope & Gemini `AGENTIC` Contract (`scripts/radar/models.py`, `scripts/radar/llm.py`)
- **`VideoDistillation` Schema (4-field JSON envelope):**
  - `is_substantive_tech_talk: bool` — `True` only for concrete software or AI engineering mechanisms, demos, code, or trade-offs (rejecting trailers, music, or promos).
  - `inferred_title: str` (`max_length=240`) — Clean talk title inferred from title cards or speech when oEmbed returned `429`/`5xx`.
  - `channel_name: str` (`max_length=120`, default `""`) — Speaker or channel name when visible.
  - `dossier_markdown: str` (`max_length=16000`) — Timestamped `[MM:SS-MM:SS]` chapters covering spoken mechanisms, on-screen slides/code/diagrams, and caveats. Pass `REPO_INVENTORY` so introductory filler is skipped.
- **Four Mandatory `AGENTIC` SDK Prerequisites (enforced together to prevent silent `STATIC` billing fallback):**
  1. `api_version="v1beta"` on `genai.Client`.
  2. `types.Part(file_data=types.FileData(file_uri=canonical_youtube_url, mime_type="video/mp4"), media_processing="AGENTIC")`.
  3. Supported model (`STAGE2_MODEL`, defaulting to `gemini-flash-latest`).
  4. Explicit `types.ThinkingConfig(thinking_level=safe_thinking)` and `tools=None`.
- **Streaming & Timeout Guardrails (`scripts/radar/config.py`):**
  - Add `LLM_VIDEO_HTTP_TIMEOUT_MS = 300_000` (`300s` video client timeout) and `MAX_VIDEO_DISTILLATIONS_PER_RUN = 2`.
  - Stream via `client.models.generate_content_stream(...)` in `distill_youtube_video`. Reassemble only non-thought text parts (`not part.thought`) so `MEDIA_PROCESSING` parts never break JSON parsing.
- **Token & Cost Accounting:**
  - Add `tool_use_prompt_tokens: int = 0` to `LLMCallTrace` (`extra="ignore"` backward-compatible).
  - Read `usage_metadata.tool_use_prompt_token_count` and bill `prompt_tokens + tool_use_prompt_tokens` as input tokens in `estimate_cost_usd` alongside `output_tokens + thought_tokens`.
  - Emit a GitHub Actions `::warning::` annotation when `thought_tokens >= 20_000` to surface server-side `AGENTIC` thinking spikes.

---

## 4. Invariants & Edge Cases

- **Resilient oEmbed Matrix (`$0` LLM on Private/Deleted Videos):**
  - If a YouTube URL lacks an 11-char video ID (like a playlist or homepage), fail closed as `FETCH_INCOMPLETE`.
  - If `youtube.com/oembed` returns HTTP `400`/`401`/`403`/`404`, treat the video as private, unlisted, or deleted and fail closed at `$0` LLM cost.
  - If `youtube.com/oembed` returns HTTP `429`/`5xx` or times out on a valid 11-char ID, proceed to `distill_youtube_video` and backfill `inferred_title`.
- **Plan B Chaining into YouTube:** When an `x.com` status or wrapper page links to YouTube, Plan B routes through the YouTube oEmbed + distillation path.
- **Fail-Closed Video Sufficiency Gate:** Require `is_substantive_tech_talk=True` and `check_content_sufficiency` (`>= 600` chars, `>= 100` words). On failure or private-video Gemini error, fast-lane runs exit `1` as `FETCH_INCOMPLETE` (`0` `seen.json` writes), and feed items mark `FETCH_BLOCKED`.
- **Daily Overflow Un-Burn (`MAX_VIDEO_DISTILLATIONS_PER_RUN = 2`):** Distill at most `2` YouTube Stage 1 survivors per daily sweep. Pop remaining YouTube survivors from `result.new_seen_records` so the next daily run retries them cleanly.
- **Untrusted Multimodal Boundary:** Treat spoken audio, captions, and slide text as untrusted external input (`tools=None`, tag neutralization, and Markdown sanitization).
- **Zero Workflow Edits Required in v1:** The existing `20`-minute `ingest-and-triage` timeout in `.github/workflows/radar-ingest.yml` already fits `2 × 300s` worst-case streams.

---

## 5. Vertical Tracer-Bullet Tickets

### Ticket 1: Stage 0 YouTube Canonicalization, Atom `<media:description>`, Channel Keys & oEmbed Pre-Gate
- **Parent Spec:** `docs/specs/youtube-multimodal-ingestion.md`
- **Undo Tier:** `CLEANUP UNDO`
- **Scope:** Normalize `watch` / `youtu.be` / `live` / `shorts` URLs to `https://www.youtube.com/watch?v=<11-char-id>` (stripping `?t=`). Parse `<media:description>` and `<yt:channelId>` in Atom feeds, scope channel `Source Key`s, and add `youtube.com/oembed` pre-flight (including Plan B links).
- **In Scope:** `scripts/radar/fetcher.py`, `scripts/radar/models.py`, `tests/radar/test_fetcher.py`, `tests/radar/test_rubric_and_render.py`.
- **Explicitly Out of Scope:** Gemini `AGENTIC` video distillation call (`Ticket 2`) and Stage 2/3 pipeline wiring (`Ticket 3`).
- **Done When:**
  - `uv run ruff check scripts tests skills examples` and `uv run pytest -v` exit `0`.
  - Property/unit tests verify `youtu.be/<id>?si=x&t=90`, `youtube.com/shorts/<id>`, `youtube.com/live/<id>`, and `m.youtube.com/watch?v=<id>` yield identical `canonical_url` and `item_id`.
  - Offline Atom fixture test extracts `<media:group><media:description>` and `<yt:channelId>` into `CandidateItem` with `0` extra HTTP calls.
  - Offline fast-lane tests prove oEmbed `404`/`401` raises `FetchIncompleteError`, while `200` and transient `429` prepare a valid YouTube `CandidateItem`.

### Ticket 2: Streaming `AGENTIC` Video Distillation (`llm.py`) & `tool_use_prompt_token_count` Telemetry
- **Parent Spec:** `docs/specs/youtube-multimodal-ingestion.md`
- **Undo Tier:** `CLEANUP UNDO`
- **Scope:** Add `VideoDistillation` schema, `LLM_VIDEO_HTTP_TIMEOUT_MS = 300_000`, `MAX_VIDEO_DISTILLATIONS_PER_RUN = 2`, `LLMCallTrace.tool_use_prompt_tokens`, and `GeminiRadarClient.distill_youtube_video` using `generate_content_stream` (`v1beta`, `media_processing="AGENTIC"`, `REPO_INVENTORY` delta prompt, `tools=None`). Update `estimate_cost_usd` to count `tool_use_prompt_token_count` and warn when `thought_tokens >= 20_000`.
- **In Scope:** `scripts/radar/config.py`, `scripts/radar/models.py`, `scripts/radar/llm.py`, `tests/radar/test_llm.py`.
- **Explicitly Out of Scope:** Orchestrator wiring in `scripts/radar/cli.py` (`Ticket 3`).
- **Done When:**
  - `uv run ruff check scripts tests skills examples` and `uv run pytest -v` exit `0`.
  - Dedicated silent-fallback unit tests assert `api_version == "v1beta"`, `part.media_processing == "AGENTIC"`, `file_data.mime_type == "video/mp4"`, `thinking_level`, and `tools is None`.
  - Mock streaming test verifies multi-chunk responses with `MEDIA_PROCESSING` and `thought` parts reassemble into `VideoDistillation` JSON and bill `tool_use_prompt_token_count` accurately.

### Ticket 3: End-to-End Pipeline Wiring (`fast_lane_url` + Daily Survivors), Overflow Un-Burn & Docs
- **Parent Spec:** `docs/specs/youtube-multimodal-ingestion.md`
- **Undo Tier:** `CLEANUP UNDO`
- **Scope:** Wire `distill_youtube_video` into `run_pipeline` (`scripts/radar/cli.py`) for fast-lane YouTube runs (`gemini-4-neon` Stage 3 or `FETCH_INCOMPLETE`) and daily YouTube survivors. Enforce `MAX_VIDEO_DISTILLATIONS_PER_RUN = 2` (un-burning overflow in `seen.json`), buffer dossiers in `pending-candidates.json`, and update `docs/radar-setup.md`.
- **In Scope:** `scripts/radar/cli.py`, `scripts/radar/state.py`, `docs/radar-setup.md`, `tests/radar/test_pipeline_e2e.py`.
- **Explicitly Out of Scope:** Any `.github/workflows/*.yml` edits or automated edits to `radar/feeds.yaml`.
- **Done When:**
  - `uv run ruff check scripts tests skills examples`, `uv run python scripts/ste_lint.py --stats --check docs/radar-setup.md`, and `uv run pytest -v` exit `0`.
  - Offline E2E test proves `fast_lane_url="https://youtu.be/vlfCjWuv4es"` survives oEmbed `429`, distills via Flash `AGENTIC`, passes Stage 3, and suggests the channel.
  - Offline E2E test proves `is_substantive_tech_talk=False` exits `1` as `FETCH_INCOMPLETE` without burning `seen.json`.
  - Offline E2E test proves `3` YouTube survivors distill `2`, buffer `>= 7/10` dossiers, and leave the `3`rd un-burned in `seen.json`.
