# Marketplace review fix checklist

- [x] Correct finding 2's invalid hardware assumption and verify clean 237-test baseline.
- [x] Failed-unload/cancellation regression and restore-only draining fix.
- [x] Synchronized battery charge/restore regression.
- [x] Stable physical ownership checks in add, reconfigure and setup.
- [x] Admin-only recalculate service and translated errors.
- [x] Strict journal bookkeeping validation and executor writer-boundary checks, including original-reserve floors.
- [x] Complete flow descriptions/removal docs, platform declarations, typing and coverage.
- [x] Full offline suite: 467 passed; lint and formatting clean; logical commits kept separate.
- [ ] Independent final review and exact-head verification (no release, push or deployment).
