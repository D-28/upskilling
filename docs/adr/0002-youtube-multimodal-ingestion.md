# ADR-0002: Single-Pass Multimodal YouTube Ingestion and Channel Source Promotion

- **Date:** 2026-11-29
- **Status:** Proposed (flip to `Accepted` after Ticket 0 live spike)
- **Owners / Deciders:** `D-28`

## Context

In run `#46343002266`, `fast_lane_url=https://youtu.be/vlfCjWuv4es` failed as `FETCH_INCOMPLETE` (`HTTP 429`). YouTube rate-limits datacenter IPs on watch pages and stores substance in audio and frames, not HTML. Long AI talks also risk Smart Zone dilution, 20-minute CI timeouts, and `$0.50` overruns without hard caps.

## Decision

1. **Video-ID Identity and Metadata-Only oEmbed:** Normalize `watch`, `youtu.be`, `live`, `shorts`, and `embed` URLs to `https://www.youtube.com/watch?v=<11-char-id>`. Dedupe YouTube items by video ID only, and defer Atom entries with `views="0"` to skip unstarted premieres. Use `www.youtube.com/oembed` for best-effort metadata only (never as a gate, skipped on Atom feeds).
2. **Single-Pass Multimodal `STAGE2_MODEL` (`STATIC` Default, `AGENTIC` Knob):** Default to `STATIC` mode (`v1beta`, `fps=0.1`, `end_offset` cap, `tools=None`, `automatic_continuation=False`, `max_attempts=1`). Keep `VIDEO_MEDIA_PROCESSING` configurable to A/B `AGENTIC` in Ticket 0. Daily YouTube survivors watch and score in one Flash call (`Stage2VideoAnalysis`), storing a `<= 8,000`-char repo-agnostic `[MM:SS]` digest in `CandidateItem.body`. Fast-lane runs a minimal digest pass into `gemini-4-neon` Stage 3.
3. **Cost, Runtime, and Channel Guardrails:** Reserve worst-case video and Stage 3 spend before calling, enforce a run-level deadline, and cap daily runs at `2` videos. Verify billed media tokens at runtime, burn terminal 4xx as `FETCH_BLOCKED`, and un-burn transient errors. Keep channel `Source Key`s lowercase, store case-preserved `discovered_feed_url`, and prefer `CandidateItem.domain` in `state.py` and `cli.py`.

## Alternatives Considered (and Why Rejected)

- **Default `AGENTIC` Mode Plus Separate Stage 2 Call:** Rejected as default. `AGENTIC` lacks a step cap and risks tool-call 400s and `~35K` thought spikes. Splitting distillation also doubles Flash cost.
- **Single-Pass `gemini-4-neon` Multimodal Stage 3:** Rejected. Video and thinking tokens risk exceeding `$0.50` at Neon `$15/MTok` rates and dilute full-repo attention.
- **`yt-dlp`, Caption Scrapers, or YouTube Data API in v1:** Rejected or deferred. Scrapers hit datacenter `429`/`403` walls and miss slides. YouTube Data API adds a secret and `NO UNDO` workflow edit.

## Consequences & Guardrails

- **Enables:** Scrape-free YouTube ingestion across fast-lane, Plan B, aggregators, and channel feeds with bounded cost and text-only Stage 3 inputs.
- **Costs / Constraints:** Ticket 0 must verify `LOW` vs `MEDIUM` slide legibility and `TRANSCRIPT` support on YouTube URIs before acceptance. CI must enforce a Stage 3 baseline char cap.
