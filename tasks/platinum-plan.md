# Unofficial Platinum quality-scale target

## Scope and acceptance
Meet every applicable Bronze, Silver, Gold and Platinum rule for this custom integration; keep an auditable 54-rule matrix with explicit rule-specific exemptions. Do not claim an official Home Assistant tier or add a core tier to manifest.json. Source changes stay local: no push, tag, release, HA restart/deployment or device commands are authorized by this task.

The existing planner, synchronized reserve policy, original-reserve floors, durable journal, pending Shadow recovery and failed-unload draining contract are invariants. Test all behavioral changes before implementation. Baseline: release1.1.1, a7a1f8e, 470 offline tests passing.

## Places the work must reach
1. User actions: domain service and button/number/select/switch callers; Runtime settings/recalculate entry points; error mapping, translated exceptions and failure/cancellation tests.
2. Source health: SourceReader refresh/log state; plan/PV entity availability; configuration/diagnostic categories, device classes, icons, default-enabled choices and their HA registry fixtures.
3. Recovery UX: setup/notify/unload lifecycle, entry-linked repair issues and EN/DE issue text; never discard journals or disable safety controls to hide an error.
4. Typing: all Python integration modules, all typed-config-entry entrypoints, callbacks, journal and external payload boundaries, dev dependencies, mypy configuration, CI, packaging tests. Strict typing must be real, not skipped files or blanket Any/ignore switches.
5. Documentation and evidence: setup/options/action/entity tables, supported and unsupported devices, update timing, examples, debug/troubleshooting, safe removal; all54 rule assessments and verification results.

## Work order
- [x] Confirm clean baseline and isolate typing worktree.
- [x] Audit current official rule definitions/exceptions and map all54 rules.
- [x] Add failure/availability/repair/entity UX regressions; implement minimal shared fixes.
- [x] Integrate strictly typed code and CI enforcement from isolated worktree.
- [x] Finish documentation and rule matrix, without inventing account/discovery/device APIs.
- [x] Full offline suite/coverage, mypy strict, lint/format, metadata/localization/package checks; independent review; logical local commits.

## Verified completion
- Final independently accepted application/evidence ref: `34780422031bc88f6b3e7168cc07c665cdf7582d`. All54 rules: 42 Met, 12 N/A, zero Not met/Unknown; no official custom tier.
- Full offline suite: 501 passed; all22 modules 100% measured statement/branch coverage (1,600 statements, 486 branches). Strict mypy, Ruff lint/format and dependency compatibility pass.
- Official hassfest, pinned image digest `sha256:fde7847abc1fcbd73ca89b69b11b2d0335111fd001d6e5c03770d4a098ebd761`, read-only source/network disabled: 1 integration, 0 invalid. Package archive: all30 tracked files match HEAD byte-for-byte; no caches or Finder metadata.
- Independent code review approved; independent rule review closed F1/F2/D1 and reran71 focused tests. Reports are under `/opt/data/reviews/ecoflow-smart-charge-platinum/`.
- No push, release, HA deployment/restart or battery commands. Real installation/hardware validation and current-branch remote CI remain outside this local task.

## Parallel ownership
Typing worker owns `/opt/data/projects/ha-ecoflow-smart-charge-typing` and local `chore/platinum-typing` commits. Parent owns functional quality changes in the normal checkout; parent reconciles overlap explicitly. Audit worker is read-only and writes its matrix outside the repository. No concurrent modification of the same working-tree file.

## Applicability constraints
This integration creates one fixed service/controller device per config entry and orchestrates explicitly selected source entities owned by other integrations. Do not auto-adopt newly discovered physical batteries or remove devices owned by EcoFlow Cloud. It has no vendor login, standalone network library or cookie/session handling; document true exceptions rather than adding unused clients or authentication flows. Issue ownership/support responsiveness can only be claimed with observed evidence or stated as an open process requirement.
