# Marketplace review fixes

## Scope
Fix the confirmed runtime-draining, physical ownership, service-permission and persisted-target defects, plus reported documentation/platform/coverage gaps. Source work only; no release, tag, remote publication, deployment, HA restart or hardware commands.

The user confirms all batteries synchronize one reserve value. Review finding 2 assumed impossible heterogeneous physical settings and is withdrawn. Preserve leader/synchronized writes and add an equal-reserve regression, not heterogeneous-device support.

## Ordered slices
1. Runtime recovery: failed unload/cancellation before restore intent cannot resume charging. Tests first, then minimal fix.
2. Synchronized reserve: verify common original, common charge and common restore with leader/slave readback. No alternate per-battery policy.
3. Ownership: stable device overlap and legacy entity overlap reject add/reconfigure; setup cannot silently refresh into an existing owner.
4. Permissions: admin-only domain recalculate; internal automations remain usable; translated target/request errors. Standard entity actions retain HA's permission checks.
5. Journal trust boundary: validate finite bounded target values, key membership, timestamp/bookkeeping shapes and legacy defaults; final executor membership check fails closed.
6. Quality: complete EN/DE field descriptions and removal instructions; explicit platform parallelism; typed runtime config entry; flow and per-module test coverage above 95% without exclusion tricks. Remove only explicitly identified tracked packaging junk, retaining needed assets.
7. Verify full offline tests, lint/format, dependencies, JS syntax, preflight and package consistency. Obtain independent read-only review. Keep logical changes in separate local commits.

## Ownership during parallel work
- Parent: runtime.py, storage.py, __init__.py, entity/platform modules, runtime/security regressions, per-module coverage verification and integration verification.
- Flow worker: config_flow.py, translations/en.json, translations/de.json, strings.json, README.md, flow-specific new test module. Expose a shared source_conflict(hass, data, exclude_entry_id=None) helper for setup validation.
- Coverage worker: new reader/planner/storage coverage test modules only. No production edits.
- Parent alone stages/commits; workers do not touch git refs, shared plans or other files.

## Gates and risk
Observe every behavioral regression fail before the corresponding code fix. Use the existing Python 3.14 environment, offline sockets disabled. Do not normalize bad journals or discard recovery state. Preserve old journal defaults and change-only telemetry behavior. Do not modify the frontend or economics without a reproduced need.

## Task list
Tracked in tasks/todo.md and the session checklist.
