# Marketplace review fix checklist

- [x] Correct finding 2's invalid hardware assumption and verify clean 237-test baseline.
- [x] Failed-unload/cancellation regression and restore-only draining fix.
- [x] Synchronized battery charge/restore regression.
- [x] Stable physical ownership checks in add, reconfigure and setup.
- [x] Admin-only recalculate service and translated errors.
- [x] Strict journal bookkeeping validation and executor writer-boundary checks, including original-reserve floors.
- [x] Complete flow descriptions/removal docs, platform declarations, typing and coverage.
- [x] Source reconfiguration uses its listener for loaded entries, without the deprecated reload warning; options still apply in place.
- [x] Full offline suite: 470 passed; all 21 integration modules have 100% measured statement/branch coverage; lint and formatting clean.
- [x] Independent full-series review and compatibility follow-up approved at a9c98dd; exact-head verification complete. No release, push or deployment.
