# ADR-0002: Two-Stage Agentic YouTube Ingestion and Channel Source Promotion

- **Date:** 2026-11-29
- **Status:** Accepted
- **Owners / Deciders:** `D-28`

## Context

In run `#46343002266`, `fast_lane_url=https://youtu.be/vlfCjWuv4es` failed as `FETCH_INCOMPLETE` (`HTTP 429`). YouTube rate-limits datacenter IPs on watch pages and stores substance in audio and frames, not static HTML. Also, 30–120+ minute AI talks risk Smart Zone dilution and `$0.50` cost overruns under static or single-pass frontier calls.

## Decision

1. **Canonical Video URL and Resilient oEmbed Gate:** Normalize `watch`, `youtu.be`, `live`, and `shorts` links to `https://www.youtube.com/watch?v=<11-char-id>`, ignoring `?t=` timestamps. Query `youtube.com/oembed` for public metadata, failing closed (`FETCH_INCOMPLETE`, `$0` LLM) on `401`/`403`/`404`. On transient `429`/`5xx`, proceed to Gemini `file_uri` when the 11-char video ID is valid.
2. **Repo-Aware `AGENTIC` Video Distillation (`STAGE2_MODEL`):** Stream the YouTube `file_uri` (`media_processing="AGENTIC"` on `v1beta`, `300s` timeout, `tools=None`) plus `REPO_INVENTORY` into `gemini-flash-latest`. Emit a 4-field JSON envelope holding a `<= 16,000`-char `[MM:SS]` Markdown dossier of mechanisms, slides, code, and caveats.
3. **Full-Surface Delivery and Guardrails:** Require `is_substantive_tech_talk=true`, `>= 600` chars, and `>= 100` words before Stage 2 or Stage 3 routing. Route fast-lane dossiers directly to `gemini-4-neon` Stage 3, and cap daily sweeps at `MAX_VIDEO_DISTILLATIONS_PER_RUN = 2` (un-burning overflow). Parse `<media:description>` and `<yt:channelId>` in Atom feeds, scope YouTube `Source Key`s to channels, and bill `tool_use_prompt_token_count`.

## Alternatives Considered (and Why Rejected)

- **Single-Pass `gemini-4-neon` Multimodal Stage 3:** Rejected. `AGENTIC` spikes (`~35K` `thoughts_token_count`) exceed `$0.50` at Neon `$15/MTok` rates, dilute repo attention, and leave `CandidateItem.body` empty.
- **`yt-dlp` or Caption Scrapers in CI:** Rejected. YouTube blocks cloud runner IPs (`429`/`403`), anti-bot proxies violate zero-evasion walls, and caption scrapers miss slides and demos.
- **Per-Chapter Nested JSON Arrays:** Rejected. Escaped arrays truncate brittlely on 60–120 minute talks and mangle multi-line code or slide tables.

## Consequences & Guardrails

- **Enables:** Scrape-free YouTube support across `fast_lane_url`, aggregator survivors, and channel Atom feeds with visual slide extraction and clean Stage 3 text.
- **Costs / Constraints:** Tests must assert `v1beta`, `media_processing="AGENTIC"`, supported model, and `thinking_level` to prevent silent `STATIC` fallback, plus `tool_use_prompt_token_count` billing.
