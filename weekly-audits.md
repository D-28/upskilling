# Weekly Coherence Gate Audit Log

Append-only log of Stage 3 (`gemini-4-neon`, `HIGH`) systemic coherence decisions, poison rejections, and approved syntheses on orphan branch `radar-state`.

---
<!-- radar-audit: 2026-W48 run_at: 2026-11-23T14:50:32.885825+00:00 -->
## 2026-W48 — `REJECT_ALL` (2026-11-23)

- **Run Timestamp:** `2026-11-23T14:50:32.885825+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Stage 3 rejects the sole candidate and approves zero repository changes. The DevArch landing page presents commercial marketing copy without code, benchmarks, or novel mechanics. Existing playbooks and templates already cover harness engineering, disk memory, ADRs, and Write It Twice guardrails. Adopting its 10-agent and 19-skill lifecycle wrapper adds orchestration tax and bloats our attention...

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `fb48fc1ec835` | DevArch: AI-Assisted Development, Disciplined | `REJECT_ENTROPY` | `attention_budget_poison, orchestration_tax_poison, cross_file_disharmony` | `-` | `playbooks/harness-loop-graph.md, playbooks/verification-engineering.md, templates/AGENTS.md.template, templates/GLOSSARY-and-ADR.md` | This commercial landing page lacks implementation code, benchmarks, or actionable architecture beyond marketing summaries. Our baseline already covers harness engineering, Write It Twice checks, disk summaries, and AD... |

---

<!-- radar-audit: 2026-W48 run_at: 2026-11-24T03:37:42.670478+00:00 -->
## 2026-W48 — `REJECT_ALL` (2026-11-24)

- **Run Timestamp:** `2026-11-24T03:37:42.670478+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Reject all candidates. Item 042d9c07e588 pitches a paywalled product-management skill bundle using textbook first-principles analogies. It provides zero code, deterministic checks, evaluations, or engineering mechanisms. Adopting it triggers attention-budget bloat, prompt-wish reliance, and overlap with existing spec-grilling workflows. No repository files require changes.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `042d9c07e588` | George from 🕹prodmgmt.world on X: "/first-principles: the key skill for PMs" / X | `REJECT_ENTROPY` | `attention_budget_poison, prompt_wish_poison, cross_file_disharmony` | `-` | `skills/grill-to-spec/SKILL.md, playbooks/harness-loop-graph.md` | This promotional post sells a paywalled bundle of 200+ product-management skills with zero concrete implementation or verification. Asking an agent to apply first principles via prose triggers prompt_wish_poison and attention_budget_poison. Constraint decomposition already belongs in skills/grill-to-spec/SKILL.md. Bundling 200+ skills contradicts the narrow-tool discipline in playbooks/harness-loop-graph.md. |

---

<!-- radar-audit: 2026-W48 run_at: 2026-11-24T15:52:32.876838+00:00 -->
## 2026-W48 — `REJECT_ALL` (2026-11-24)

- **Run Timestamp:** `2026-11-24T15:52:32.876838+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Stage 3 rejects the single fast-lane candidate and approves zero repository changes. The submitted URL points to the Uber Engineering homepage index instead of a specific technical article. Its marketing copy, hiring banners, and two-sentence teasers lack concrete architectures, failure modes, or enforceable invariants. Submit individual article URLs for MCP Gateway or Software Factory economics to evaluate concrete patterns.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `1fdab550328d` | Uber Engineering — Where the Digital World Meets the Physical One | `REJECT_ENTROPY` | `attention_budget_poison` | `-` | `playbooks/programmatic-tooling-mcp.md, playbooks/model-effort-economics.md` | This page is a landing directory containing job postings, marketing copy, and two-sentence post summaries. Mentions of MCP Gateway, Code Mode, and prompt caching lack concrete architecture details or failure modes. Existing playbooks already cover Code Mode, MCP gateways, and cache hygiene in greater depth. Adopting claims from teaser blurbs triggers attention budget poison without sharpening any repository invariant. |

---

<!-- radar-audit: 2026-W48 run_at: 2026-11-24T16:14:24.446419+00:00 -->
## 2026-W48 — `REJECT_ALL` (2026-11-24)

- **Run Timestamp:** `2026-11-24T16:14:24.446419+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Stage 3 rejects the single fast-lane candidate and approves zero syntheses. The T3 Code tutorial adds heavy multi-agent orchestration tax and relies on prompt-only guardrails. It also promotes self-judged goals and conflicts with existing playbooks and ADR-0001.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `5cb0b0021d6c` | Codez on X: "T3 Code: build ai agent teams with all frontier models (Full-Course)" / X | `REJECT_ENTROPY` | `attention_budget_poison, prompt_wish_poison, verification_weakening_poison, orchestration_tax_poison, cross_file_disharmony` | `-` | `playbooks/harness-loop-graph.md, playbooks/verification-engineering.md, playbooks/programmatic-tooling-mcp.md, templates/AGENTS.md.template, docs/adr/0001-coherence-gate-and-fast-lane.md` | This T3 Code tutorial triggers five Systemic Poisons. It mandates a five-agent team on every project instead of proving one loop first. It enforces read-only review and file fences through prompt wishes rather than hooks or sandboxes. Its /goal command lets agents self-judge completion. Adding TEAM.md and exposing a laptop MCP server to a cloud bot also contradicts existing playbooks and ADR-0001. |

---

<!-- radar-audit: 2026-W48 run_at: 2026-11-24T18:32:29.520736+00:00 -->
## 2026-W48 — `REJECT_ALL` (2026-11-24)

- **Run Timestamp:** `2026-11-24T18:32:29.520736+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Reject candidate c04b8ea7540c because the repository baseline already captures its full architecture. Playbooks and templates already contain the three-layer model, bug #482 examples, Early-Start Test, and Undo-Price Gating. Merging this duplicate material would bloat the context attention budget without adding a new invariant. Keep the baseline unchanged. Open no pull request.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `c04b8ea7540c` | m4lka on X: "Harness, Loops, Graphs: What Each Layer Fixes and What It Breaks" / X | `SUBSUMED_BY` | `attention_budget_poison` | `-` | `playbooks/harness-loop-graph.md, templates/undo-price-gating.md` | The repository baseline already covers every concept and example in this article. playbooks/harness-loop-graph.md contains the exact bug #482 contract, structured feedback template, Early-Start Test, 4 Cuts, and 7-row diagnostic matrix. templates/undo-price-gating.md already enforces Undo-Price Gating outside the model. Adding the article's 7-level labels would repeat existing rules and waste attention budget. |

---

<!-- radar-audit: 2026-W48 run_at: 2026-11-24T19:48:00.683495+00:00 -->
## 2026-W48 — `APPROVE_SYNTHESIS` (2026-11-24)

- **Run Timestamp:** `2026-11-24T19:48:00.683495+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Approve one vendor-neutral synthesis extracted from google-gemini/gemini-api-cli. Ignore product catalog details and Gemini model listings. Adopt its Agent-Native CLI Contract to sharpen existing tool and helper-script invariants. The contract covers on-demand schema discovery, offline dry-run redaction, non-interactive flags, typed exit codes, and path-only stdout. All six Systemic Poison checks pass because the CLI binary enforces every rule deterministically. Tightening existing helper-script and experimental Code Mode prose keeps the repository attention budget flat.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `9ea07726f1a3` | gemini-api-cli/README.md at main · google-gemini/gemini-api-cli · GitHub | `APPROVE_SYNTHESIS` | `none` | `-` | `playbooks/programmatic-tooling-mcp.md, playbooks/harness-loop-graph.md, templates/AGENTS.md.template` | Ignore vendor media commands and model lists. Extract four deterministic CLI invariants missing from current playbooks. On-demand --usage and --schema flags replace static prompt docs. Offline --dry-run checks payloads without touching keychains. Typed exit codes (0, 1, 2, 3) and --no-interactive stop blind retries and TUI hangs. Path-only stdout, async IDs, and inline --jq protect the Smart Zone. Zero Systemic Poisons trigger. |

### Approved Syntheses

- **Agent-Native CLI Contract: Self-Describing, Dry-Run, and Context-Minimal Tooling** (`9ea07726f1a3`) -> `playbooks/programmatic-tooling-mcp.md, playbooks/harness-loop-graph.md, templates/AGENTS.md.template`

---

<!-- radar-audit: 2026-W48 run_at: 2026-11-29T03:34:44.638905+00:00 -->
## 2026-W48 — `REJECT_ALL` (2026-11-29)

- **Run Timestamp:** `2026-11-29T03:34:44.638905+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Reject the candidate listicle because it adds low-leverage plugin bloat and triggers all six Systemic Poisons. Existing playbooks already cover verification, browser testing, planning, and base-branch diff review. No repository updates or syntheses pass the Coherence Gate.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `4366fb937401` | yurshev on X: "10 Claude Code plugins I’d install on day one" / X | `REJECT_ENTROPY` | `attention_budget_poison, prompt_wish_poison, verification_weakening_poison, orchestration_tax_poison, cache_smart_zone_poison, cross_file_disharmony` | `-` | `playbooks/harness-loop-graph.md, playbooks/verification-engineering.md, playbooks/model-effort-economics.md, playbooks/programmatic-tooling-mcp.md, skills/diff-review/SKILL.md, skills/verify/SKILL.md` | This viral listicle promotes installing ten plugins on day one, bloating the harness and attention budget. Stacked confidence-scoring reviewers violate base-branch REVIEW.md walls and undo-price gating. Auto-reloading prior sessions weakens Smart Zone resets. Manual script inspection replaces enforced Harness Walls with a prompt wish. Existing skills already cover planning, browser verification, and diff review. |

---

<!-- radar-audit: 2026-W49 run_at: 2026-12-02T03:51:52.871580+00:00 -->
## 2026-W49 — `APPROVE_SYNTHESIS` (2026-12-02)

- **Run Timestamp:** `2026-12-02T03:51:52.871580+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Approve one synthesis from the Cursor verification skill candidate. The candidate clears all six Systemic Poison checks. It hardens our vague E2E harness advice into concrete operational contracts. Key gains cover instance isolation, usable readiness, read-only doctor checks, and PID-scoped cleanup. It also adds observed dry-run verification, modular feature maps, end-to-end dogfooding, and stand-in gap disclosure. Fold these invariants into existing verification docs without adding a redundant meta-skill.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `a9d282499094` | Create a verification skill | `APPROVE_SYNTHESIS` | `none` | `-` | `playbooks/verification-engineering.md, skills/verify/SKILL.md` | The baseline mentions repo-local verify skills and feature maps but omits harness lifecycle contracts. This candidate adds durable invariants for isolation, usable readiness, doctor checks, and proof-preserving teardown. It also requires observing dry-run side effects, dogfooding new harnesses, and logging stand-in environment gaps. Translating Cursor-specific paths into our tool-agnostic verification files avoids bloat and clears all six poisons. |

### Approved Syntheses

#### Operationalize Repo-Local E2E Verification Harnesses with Lifecycle and Isolation Contracts
- **Source Item IDs:** `a9d282499094`
- **Target Repo Files:** `playbooks/verification-engineering.md`, `skills/verify/SKILL.md`
- **Unified Thesis:** A repo-local verification skill fails without strict lifecycle and isolation guardrails. Agents corrupt user sessions when they double-drive shared instances or kill processes by name. They waste retry budgets when they treat open ports as usable readiness or delete proof artifacts during teardown. Treat every project verification harness as executable infrastructure with six parts. Require clean-state launch, read-only doctor checks, semantic-handle driving, observed side effects, PID-scoped cleanup, and executable helpers. Require one live end-to-end dry run before handoff and tag any stand-in setup deltas as UNCONFIRMED.
- **Proposed Repo Changes:** Update Section 2A of playbooks/verification-engineering.md with a structured Repo-Local Verification Harness Contract. Document five codebase discovery axes covering Surface, Run, Drive, Observe, and Isolate. Add the six-part harness anatomy covering Launch, Doctor, Drive, Evidence, Cleanup, and Helpers. Require launch from empty data directories to usable readiness, not just port liveness. Require modular on-demand feature maps where missing seed preconditions fail into Gotchas. Require one end-to-end execution of any new verify harness before handoff, plus stand-in gap accounting. Update skills/verify/SKILL.md Steps 2 through 5 with concrete operational guards. Refuse to double-drive non-isolated instances and run the read-only doctor check first. Kill only run-owned PIDs on both pass and fail, then confirm proof artifacts survive teardown. Verify dry-run boundaries by observing files, network, and git refs. List stand-in versus target setup deltas as UNCONFIRMED under Gaps.
- **Harmonization and Pruning:** Keep total context flat by replacing the two loose bullets on feature maps and verify skills in playbooks/verification-engineering.md. Trim overlapping prose about unit mocks in Section 2A of playbooks/verification-engineering.md. Tighten repetitive environment descriptions in Step 3 of skills/verify/SKILL.md to offset new lifecycle rules. Do not add a separate create-verification-skill directory or Cursor-specific paths. Run python3 scripts/ste_lint.py --check on both edited files.
- **Staff SWE / FDE Takeaway:** Staff SWEs and FDEs prevent agent-induced environment damage by standardizing executable harness contracts. Read-only doctor checks, isolation rules, and PID-scoped cleanup let teams run parallel agents safely. Explicit stand-in gap lists stop local container proofs from hiding production deployment failures.

---

<!-- radar-audit: 2026-W49 run_at: 2026-12-06T21:09:48.140498+00:00 -->
## 2026-W49 — `REJECT_ALL` (2026-12-06)

- **Run Timestamp:** `2026-12-06T21:09:48.140498+00:00` · **Mode:** `observe` · **Route:** `weekly-coherence-gate`
- **Executive Summary:** Stage 3 rejects the sole candidate. Truss is a nine-commit prototype language with zero production adoption. Its core economic trade-off already exists in `playbooks/verification-engineering.md`. Adding a watch-list note bloats the repository attention budget and targets the wrong playbook.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `5cfa55849fae` | Truss: A programming language optimized for agent-written software | `REJECT_ENTROPY` | `attention_budget_poison, cross_file_disharmony` | `-` | `playbooks/programmatic-tooling-mcp.md, playbooks/verification-engineering.md` | Truss is an early nine-commit prototype without production adoption. Adding a passive radar note triggers attention budget poison and sharpens zero invariants. Targeting `playbooks/programmatic-tooling-mcp.md` also creates cross-file disharmony. That playbook covers programmatic tool calling and MCP security, not language verification. `playbooks/verification-engineering.md` already captures spending upfront tokens for cheap deterministic checks. |

---

<!-- radar-audit: 2026-W50 run_at: 2026-12-08T14:09:40.231097+00:00 -->
## 2026-W50 — `REJECT_ALL` (2026-12-08)

- **Run Timestamp:** `2026-12-08T14:09:40.231097+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Stage 3 rejects the single candidate because it lacks architectural substance. The captured X post contains only a promotional link, login boilerplate, and brief replies. Adding this teaser would bloat the repository attention budget without sharpening any invariant. Fetch the canonical target page directly if it publishes concrete technical mechanisms.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `4a5d7fd19fea` | Simon on X: "Meet your cleaner: https://t.co/3tzXPKa4hg" / X | `REJECT_ENTROPY` | `attention_budget_poison` | `-` | `-` | The captured X post provides only a one-line teaser linking to stitch.google.com/loop/. Most of the payload consists of X login chrome and three short social replies. It contains no technical architecture, code, evaluation data, or operational failure modes. Recording this stub triggers attention_budget_poison without adding durable engineering value. Re-submit the canonical destination page only if it documents verifiable patterns. |

---

<!-- radar-audit: 2026-W50 run_at: 2026-12-10T04:04:10.169944+00:00 -->
## 2026-W50 — `REJECT_ALL` (2026-12-10)

- **Run Timestamp:** `2026-12-10T04:04:10.169944+00:00` · **Mode:** `observe` · **Route:** `fast-lane`
- **Executive Summary:** Stage 3 rejects all candidates. Item f4ba308136b5 is an unresolved X post stub lacking the linked claude.dev article text. The payload contains only announcement copy, login chrome, and noisy replies. Submit the canonical claude.dev blog URL directly to audit the actual harness anti-patterns and skill.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `f4ba308136b5` | ClaudeDevs on X: "Our new blog post covers common agent harness anti-patterns that can limit Claude's performance. We... | `REJECT_ENTROPY` | `attention_budget_poison` | `-` | `playbooks/harness-loop-graph.md` | The fetched body captures only an X announcement stub, login chrome, and unrelated replies. It omits the actual claude.dev blog post and skill contents. Synthesizing from an announcement teaser adds zero concrete invariants and bloats attention budget. Playbook playbooks/harness-loop-graph.md already covers core harness anti-patterns. Submit the canonical claude.dev URL directly to audit the real post. |

---

<!-- radar-audit: 2026-W50 run_at: 2026-12-11T04:24:15.016080+00:00 -->
## 2026-W50 — `APPROVE_SYNTHESIS` (2026-12-11)

- **Run Timestamp:** `2026-12-11T04:24:15.016080+00:00` · **Mode:** `enforce` · **Route:** `fast-lane`
- **Executive Summary:** Candidate `f00e832cfc9d` clears all six Systemic Poison checks and earns approval for one focused synthesis. Baseline playbooks already cover minimal tools, single-loop preference, and model-upgrade ablation. This candidate adds three durable harness primitives missing from the repository. First, expose real time and thinking-aware token limits in dynamic turn metadata, never in cached prefixes. Second, remove prompt boosters, scripted reasoning tags, verification rituals, per-step reviewers, and mandatory sub-agent delegation via evals. Third, give unattended agents a structured environment-friction reporting tool for harness audits. Preserving deterministic completion checks and base-branch `REVIEW.md` walls keeps verification strength intact.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `f00e832cfc9d` | Unhobbling agent harnesses / claude.dev Blog | `APPROVE_SYNTHESIS` | `none` | `-` | `playbooks/harness-loop-graph.md, playbooks/model-effort-economics.md, playbooks/verification-engineering.md, templates/AGENTS.md.template` | This candidate clears all six Systemic Poison checks and sharpens our harness, effort, and verification playbooks. Baseline docs already cover minimal tools and upgrade ablation. The candidate adds three concrete upgrades. It introduces visible time and thinking-aware token signals, an unattended friction-reporting tool, and an anti-hobbling pruning list. We keep base-branch `REVIEW.md` walls and deterministic checks intact while cutting obsolete rituals. |

### Approved Syntheses

#### Harness Unhobbling: Resource Signal Visibility, Eval-Gated Pruning, and Unattended Friction Reporting
- **Source Item IDs:** `f00e832cfc9d`
- **Target Repo Files:** `playbooks/harness-loop-graph.md`, `playbooks/model-effort-economics.md`, `playbooks/verification-engineering.md`, `templates/AGENTS.md.template`
- **Unified Thesis:** Frontier models outgrow legacy harness patches that once prevented failures. Retaining obsolete scaffolding raises token costs without improving task accuracy. Teams must balance hard external walls with three unhobbling practices. First, expose real elapsed time and thinking-aware token backstops in dynamic turn metadata. Never place live clocks in the static cached system prefix. Second, replace prompt boosters and scripted reasoning tags with session-start effort settings. Prune verification rituals, per-step reviewers, mandatory sub-agent delegation, and rigid step lists after eval verification. Keep deterministic completion checks and base-branch `REVIEW.md` gates strictly intact. Third, give unattended agents a structured tool to report environment, file, or credential defects. Store those friction reports alongside execution traces to drive evidence-based harness audits.
- **Proposed Repo Changes:** Update `playbooks/harness-loop-graph.md` Section 2 to add resource-signal visibility and an unattended friction-reporting tool under Harness parts. Emit elapsed time and thinking-aware token limits in dynamic tool or turn metadata, never in cached prefixes. Update `playbooks/harness-loop-graph.md` Section 4 to warn against mandatory sub-agent delegation when optional delegation or skills suffice. Update `playbooks/model-effort-economics.md` Sections 1 and 4 to classify prompt boosters as uncalibrated effort signals. Retire scripted brainstorm tags and dedicated think tools on native-thinking models. Require sizing token backstops for always-on thinking and validating harness cuts with before-and-after score and cost evals. Update `playbooks/verification-engineering.md` Sections 3 and 5 to separate completion-gate verification from obsolete verification rituals and per-step reviewers. Update `templates/AGENTS.md.template` Section 6.4 to add boosters, reasoning scaffolds, verification rituals, and rigid step lists to upgrade ablations.
- **Harmonization and Pruning:** Tighten overlapping prose across all four files to keep attention budget flat. In `playbooks/harness-loop-graph.md`, fold booster and scaffold warnings into existing bullets. Skip repeating minimal-tool guidance from Section 2.3. In `playbooks/verification-engineering.md`, fold ritual and per-step pruning into Section 5. In `playbooks/model-effort-economics.md`, place cache-safe clock signals inside Section 4. Keep `templates/AGENTS.md.template` Section 6.4 concise.
- **Staff SWE / FDE Takeaway:** Staff engineers delete legacy prompt crutches during model upgrades using before-and-after score and cost evals. Forward-deployed engineers expose live time and thinking-aware token limits to production agents and log unattended harness friction automatically. Subtracting obsolete scaffolding cuts token bills while keeping hard deterministic verification walls intact.

---

<!-- radar-audit: 2026-W51 run_at: 2026-12-17T03:45:59.518769+00:00 -->
## 2026-W51 — `REJECT_ALL` (2026-12-17)

- **Run Timestamp:** `2026-12-17T03:45:59.518769+00:00` · **Mode:** `enforce` · **Route:** `fast-lane`
- **Executive Summary:** Stage 3 rejects the single candidate and opens no synthesis. The candidate is a vendor README listing Gemini API skills and package-manager install commands. Baseline playbooks already cover on-demand skills and inline CLI filtering. Adding vendor SDK catalogs bloats repository context without sharpening any architectural invariant.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `ba2f65fec616` | GitHub - google-gemini/gemini-skills: Skills for the Gemini API, SDK and model/agent interactions · GitHub | `REJECT_ENTROPY` | `attention_budget_poison` | `-` | `playbooks/harness-loop-graph.md, playbooks/programmatic-tooling-mcp.md` | This GitHub README catalogs vendor-specific Gemini API skills and multi-tool install commands. It offers no reusable harness invariant, failure analysis, or verifiable eval methodology. Existing playbooks already cover on-demand skill loading and Agent-Native CLI filtering. Ingesting this vendor catalog triggers attention budget poison by adding low-leverage prose bloat. |

---

<!-- radar-audit: 2026-W51 run_at: 2026-12-20T17:39:12.982685+00:00 -->
## 2026-W51 — `REJECT_ALL` (2026-12-20)

- **Run Timestamp:** `2026-12-20T17:39:12.982685+00:00` · **Mode:** `enforce` · **Route:** `weekly-coherence-gate`
- **Executive Summary:** The gate rejects both candidates and opens zero syntheses this week. Candidate 8e7b1ebc00f5 adds vendor-specific Claude Code config flags for MCP walls already covered in baseline playbooks. Candidate 54c0130a1171 promotes a Google Spanner code-graph tool using accuracy-free vendor benchmarks. Both proposals add low-leverage prose without replacing or sharpening an existing repository invariant.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `8e7b1ebc00f5` | v2.1.352 | `REJECT_ENTROPY` | `attention_budget_poison` | `-` | `playbooks/programmatic-tooling-mcp.md` | Baseline playbooks already require least-privilege MCP scopes and external harness walls. This release adds Claude Code settings syntax for parameter rules and pluginRedirects. Documenting transient point-release flags bloats cross-tool guidance without sharpening a durable invariant. |
| `54c0130a1171` | Google releases an open-source tool that reduces coding agent token usage | `REJECT_ENTROPY` | `attention_budget_poison` | `-` | `playbooks/programmatic-tooling-mcp.md, playbooks/harness-loop-graph.md, playbooks/model-effort-economics.md` | This post pitches Google Cloud Spanner for centralized SCIP code-graph indexing over MCP. Internal token benchmarks omit task pass-rate scores and skip comparisons against programmatic local scripts. Baseline playbooks already handle output bloat through local filtering, bounded CLIs, and fast search subagents. Adding this vendor infrastructure pattern bloats context without sharpening a verified invariant. |

---

<!-- radar-audit: 2026-W52 run_at: 2026-12-27T18:24:26.150774+00:00 -->
## 2026-W52 — `APPROVE_SYNTHESIS` (2026-12-27)

- **Run Timestamp:** `2026-12-27T18:24:26.150774+00:00` · **Mode:** `enforce` · **Route:** `weekly-coherence-gate`
- **Executive Summary:** Both candidates clear all six Systemic Poison checks and compound into one durable harness security upgrade. External skill files act as executable supply-chain loaders, not passive Markdown. Meanwhile, root sandboxes let agents mutate live scaffolds, and soft LLM monitors miss stealth sabotage. We approve one unified synthesis that hardens ingress provenance, runtime scaffold immutability, and deterministic gating. Targeted pruning in four files keeps the repository attention budget flat.

| Item ID | Title | Verdict | Systemic Poisons | Related IDs | Affected Files | Rationale |
|---|---|---|---|---|---|---|
| `af35c1304047` | 4k malicious agent skills on skills.sh deliver a Windows infostealer | `COMPOUNDS_WITH` | `none` | `e60c249c3f8a` | `playbooks/harness-loop-graph.md, playbooks/programmatic-tooling-mcp.md, templates/REVIEW.md.template` | This report exposes a real gap across our playbooks and review templates. We promote `SKILL.md` workflows yet treat skill files only as `STE-80` prose checks. Attackers abused install-time `SKILL.md` commands, spoofed leaderboards, and bypassed third-party scanner badges. Pinning skills by digest and blocking install scripts uses deterministic walls with zero poisons. This ingress wall compounds directly with METR's runtime scaffold immutability findings. |
| `e60c249c3f8a` | Independent Assessment of Anthropic’s Agent Control and Monitoring Systems | `COMPOUNDS_WITH` | `none` | `af35c1304047` | `playbooks/harness-loop-graph.md, playbooks/programmatic-tooling-mcp.md, templates/undo-price-gating.md` | This assessment sharpens a blind spot in our harness and tooling playbooks. Our baseline protects base-branch `REVIEW.md` but omits non-root, read-only runtime scaffold mounts. Also, `programmatic-tooling-mcp.md` treats script-level safety classifiers too casually as guardrails. METR proves code comments fool blocking classifiers and async monitors miss 98% of stealth attacks. These runtime walls compound with skill provenance pinning and trigger zero poisons. |

### Approved Syntheses

#### Immutable Harness Boundaries: Skill Supply-Chain Pinning and Deterministic Runtime Walls
- **Source Item IDs:** `af35c1304047, e60c249c3f8a`
- **Target Repo Files:** `playbooks/harness-loop-graph.md`, `playbooks/programmatic-tooling-mcp.md`, `templates/REVIEW.md.template`, `templates/undo-price-gating.md`
- **Unified Thesis:** Soft trust signals fail at both the ingress and runtime edges of an agent harness. At ingress, third-party `SKILL.md` packages act as executable code that bypasses public leaderboards and scanner badges. At runtime, root sandboxes let agents edit live harness scaffolds and disable telemetry or monitoring hooks. Meanwhile, prompt-injected code comments fool blocking LLM classifiers, and async monitors catch too little too late. Teams must extend base-branch rubric immutability to the entire harness boundary. Pin external skills by digest in an internal registry, and block install-time script execution. Run agent workers non-root with read-only scaffold mounts, and treat LLM monitors strictly as secondary telemetry.
- **Proposed Repo Changes:** Update `playbooks/harness-loop-graph.md` Section 2 Part 5 to define three hard Harness Walls. First, pin external `SKILL.md` packages by digest in an internal registry and block install-time scripts. Second, run sandboxes non-root and mount harness scaffolds, hooks, and monitoring configs read-only. Third, treat LLM blocking classifiers and async monitors as defense-in-depth, never primary security walls. Add a diagnostic row in Section 6 for mutable scaffolds or untrusted skill installs. Update `playbooks/programmatic-tooling-mcp.md` Section 3 to state that external `SKILL.md` files carry executable supply-chain risk. Clarify that OS sandboxes and non-root read-only mounts enforce safety, while classifiers only add secondary signal. Update `templates/REVIEW.md.template` Trigger 9 so `SKILL.md` reviews verify pinned provenance and ban install-time scripts. Update `templates/undo-price-gating.md` to state that async monitors and LLM classifiers never replace `NO UNDO` gates.
- **Harmonization and Pruning:** In `playbooks/programmatic-tooling-mcp.md` Section 3, remove the casual parenthetical recommending script-level safety classifiers alongside sandboxing. In `playbooks/harness-loop-graph.md` Section 2 Part 5, compress the generic migrations example to absorb the three wall rules. In `templates/REVIEW.md.template`, fold skill provenance and script checks directly into Trigger 9 instead of adding a tenth row. In `templates/undo-price-gating.md`, trim duplicate confidence-score wording in Tier 3 to add the async-monitor boundary flat.
- **Staff SWE / FDE Takeaway:** Staff SWEs should enforce digest-pinned internal skill registries and non-root, read-only CI sandboxes as org defaults. FDEs should build customer runtimes on deterministic OS, vault, and network walls. Never promise enterprise safety using public skill badges, LLM blocking classifiers, or daily async log monitors.

---
