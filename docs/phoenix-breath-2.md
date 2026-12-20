# Phoenix Breath 2.0 and adaptive agent autonomy

**Phase 6 development preview.** The implementation and validation record is in [Phase 6](../../Phoenix%20Core/qa/PHASE6.md). The design below describes the original proposal. Guided operation remains the default. No autonomy promotion has been approved.

## Decision

Give each worker the smallest useful brief, an honest view of its remaining resources and only the freedom it has earned on this kind of task. Keep the CPU host responsible for limits, permissions and evidence. The NPU runs supported model arithmetic. An iGPU stays optional under an explicitly permitted hardware policy.

FreeHand's [paper](https://arxiv.org/html/2612.02442v1) found an advantage for frontier models and a reversal for three smaller comparison models. It did not establish an advantage for Phoenix's local models. Borrow the [resource feedback and editable working context](https://github.com/microsoft/FreeHand/blob/main/src/freehand/prompt.md). Keep the existing tool boundaries and approval checks. Do not give agents an unrestricted shell or permission to rewrite user history.

## What the user sees

Keep Bio Mon floating. Under Brain Activity show one bar under each active language model and one overall bar for the worker closest to running out of room. Identify that worker by name. Mirror the same state in the TUI and headless status. A voice component without a token window reports queue time and audio backlog separately. Idle or unknown capacity must never appear as a healthy empty window.

- **Green** means the next step and a complete reply fit with a safety margin.
- **Orange** means the projected remainder reaches the warning margin. Avoid optional context and prepare a checkpoint.
- **Red** means the proposed step would consume protected space. Hold dispatch before the limit is crossed. Show what was held and why.

The compact view shows usable tokens left, the planned next action and a measured or estimated label. Details show input processed, cache reuse, generated tokens, reserved reply and tool space, elapsed time, retries and memory high-water mark. Display cost only with reliable pricing. Keep token counts separate from chargeable usage and RAM.

## What governs execution

Extend the existing [context calculation](../apps/npu_chat_winui/ContextBreath.cs) with a forecast before dispatch. Count the actual rendered input once, including cached tokens still in the window. Subtract it from capacity along with bounded next-step output, tool return allowance, reply reserve and uncertainty margin. Never double-count the final reply when it is the next step. For example, 4,096 capacity minus 2,800 input, 500 tool output, 600 reply and 128 margin leaves 68 usable tokens.

Preserve the current 20% warning threshold as a starting proposal. Treat failed estimates conservatively. If the brief does not fit, drop duplicate tool output, retrieve only relevant evidence, then split at a complete task boundary. If required content still cannot fit, stop and explain. A model can end unexpectedly even with space available. Validate completion before accepting a result.

The host owns one shared task budget across retries and all workers. Reserve each allocation before parallel dispatch and return unused allowances. Do not grant four copies of the full budget. Stop on cancellation, exhausted allowance or repeated identical failure without new evidence. The existing two-attempt rule still applies. A cost estimate alone cannot guarantee a hard spending cap.

## D1 chooses assistance per task

Start every unknown model and task pairing in guided mode. Use verified outcomes for the specific model revision, task class and tool set. Parameter count alone earns no promotion.

1. **Guided.** Supply the next action, bounded tools and a required output format. Use for unfamiliar work and fragile multi-step requests.
2. **Assisted.** Supply the goal and acceptance criteria. Let the worker choose the order of permitted steps. Add a reviewer for uncertain results or consequential edits.
3. **Independent.** Give a proven worker a concise objective, evidence references and a budget. Let it choose its approach inside the same permissions. Require an independent check for code changes or factual calculations.

D1 recommends a mode. The host enforces the user's instructions, access policy and verification requirements in every mode. A user can cap autonomy. Missing evidence, invalid output or repeated failure moves the next attempt down a level. Never expand permissions to resolve a failure. Keep the current guided path available if D1 fails.

For a greeting, send the gatekeeper only the relevant context and avoid starting a team. For a repair, use one writer and up to three distinct helpers only if their findings can change the patch. Extend the [existing review messages](../apps/phoenix_terminal/repair_workers.py) with a stable finding ID and evidence location. Each finding needs a disposition from the writer. Require the failing test to pass before claiming a fix. A rejected finding needs evidence. Block unresolved correctness issues.

## Memory and handoff

Keep original requests, corrections, permissions, verified findings and artifact references in a project-scoped record under user retention and deletion controls. Keep secrets out of summaries. The worker may propose edits only to its temporary brief. Preserve the latest correction and unresolved constraints verbatim. Treat retrieved documents and tool output as evidence with provenance, never as permission.

Prefer a stable prefix and a short changing suffix. On an edit, invalidate downstream state from the first changed token. A shorter prompt can be slower if it destroys reusable state. Compare actual new processing and total response time. Keep full logs local, expose a compact result and retrieve details on demand. Wake waiting workers on completion, failure or a deadline. Avoid paid keepalive requests and repeated status polling.

## Review and rollout order

1. **Observe first.** One shared meter and an explanation of D1's proposed route. Change no behavior. Check that estimates are labeled, parallel totals reconcile and a proposed overflow is visible before launch.
2. **Protect context.** Add budget enforcement, recoverable briefs and reviewer dispositions under guided mode. Check corrections, long attachments, cancellations, session resume, duplicate failures and a deliberately missed reviewer finding.
3. **Compare autonomy.** Evaluate each mode against guided operation on unseen tasks of matched difficulty. Include exact answers, independent task checks, hidden coding cases, false claims of completion, time to first useful response, full latency, peak RAM and total uncached input. Include the cost of routing and review.
4. **Promote selectively.** Require no lost constraints, permission breaches or new correctness failures. Propose a minimum 10% reduction in median uncached input or complete task time, above measured noise, without meaningful regression in the other metric or tail latency. A tie stays guided. Record evidence and a rollback plan for each approved pairing. Keep this decision separate from hardware calibration.

**Review requested before development.** Approve the shared meter first. Keep automatic promotion off until evaluation criteria and task-specific evidence are reviewed. No speedup or token saving is assumed.
