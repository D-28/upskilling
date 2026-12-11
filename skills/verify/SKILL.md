---
name: verify
description: Run end-to-end runtime verification against the actual running application or interface, enforce structured failure tracking and the 3-strike escalation limit, and emit concrete execution evidence before committing or claiming completion.
---

# Runtime Verification (`verify`)

Use this skill when a code change is ready to verify or before opening a PR. Also use it to confirm a feature or bug fix actually works. Do **not** rely on self-report ("looks good", "should pass") or unit mocks alone.

## Principles
1. **Verification means running the real change.** Static unit tests can pass while the user-facing feature is broken. Boot the service, drive the UI/CLI/API end to end, and inspect real outputs.
2. **Loop on evidence, not confidence.** Every claim must cite a command run, exit code, observed output, or visual/DOM inspection.
3. **Hard exits prevent token burn.** If 3 repair attempts fail, or if the exact same failure repeats twice (`dead_ends`), stop and escalate to a human.
4. **Never fake green.** Never add `sleep()`, skip flaky tests, or weaken assertions to make a check pass. If a flaky test's root cause cannot be found, ask a human before removing or quarantining it. Always document the reason.

---

## Workflow

### Step 1: Inspect the Diff & Define `done_when`
1. Check `git status` and `git diff` (plus `git diff --cached` if staged) to see what files and user flows changed.
2. Identify the concrete `done_when` criteria before running checks:
   - What user flow, API contract, or invariant must hold?
   - If fixing a bug: verify you have a check/repro that **fails without the fix** and **passes with it**.

### Step 2: Run Preflight & Cheap Deterministic Checks First
1. If the repo provides a read-only `doctor` preflight check, run it first.
2. Run fast deterministic checks (typecheck, lint, build, targeted unit/property tests) before booting E2E harnesses.
3. Fix obvious syntax or type errors immediately.

### Step 3: Execute End-to-End Runtime Verification
1. If an existing instance is shared or non-isolated, refuse to double-drive it.
2. Boot from a clean state to usable app readiness, not just an open port.
3. Pick the runtime harness matching the change:
   - **Web UI:** Drive the real user flow via browser tooling (`CDP`) and inspect console, network, and DOM state.
   - **Backend / API:** Send real HTTP/RPC requests to an ephemeral server and assert status codes, payloads, and persisted side effects.
   - **CLI / Library:** Execute the actual binary against realistic inputs and inspect exit codes, stdout, stderr, and output files.
   - **Data / Migrations / Rewrites:** Run **property-based tests** (`fast-check`, `Hypothesis`, `proptest`) or **differential checks** comparing old and new outputs.
4. Verify dry-run boundaries by inspecting generated files, network calls, and git refs.
5. Kill only run-owned PIDs on both pass and fail.
6. Confirm proof artifacts survive teardown before reporting results.

### Step 4: Repair Loop with Structured Feedback (Max 3 Rounds)
Track a `dead_ends` list across attempts. On any failure, record:

```text
FAILED      <test or user flow name>
EXPECTED    <exact expected behavior / output>
SAW         <exact observed error / output / screenshot summary>
FENCE       <files/modules allowed to change>
DEAD ENDS   <approaches already tried that failed>
```

**Stop & Escalate Immediately if:**
- You hit **3 failed repair rounds** on the same issue, OR
- `SAW` matches an entry already in `DEAD ENDS` (same failure twice).

When escalating, stop editing code and report the exact `FAILED / EXPECTED / SAW / DEAD ENDS` state. State what missing tool, visibility, or human decision is blocking progress.

### Step 5: Emit Verification Evidence
List any stand-in versus target environment deltas as `UNCONFIRMED` under `Gaps / Not Verified`.
Output a concise evidence summary (never just "all tests pass"):

```markdown
### Verification Evidence
- **Checks Executed:** `<exact commands / E2E flows run>`
- **Result:** `<pass/fail + key observed output>`
- **Scope Verified:** `<user journeys / endpoints / invariants checked>`
- **Gaps / Not Verified:** `<anything skipped or needing human sign-off, e.g. prod migration>`
- **Suggested Commit Trailer:** `Verified-By: <e.g., e2e,unit | lint,unit | none>`
```
