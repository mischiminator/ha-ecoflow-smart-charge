# Platinum rules — unofficial custom-integration assessment

Assessed on **December 6, 2026** against the official 54-rule list (20 Bronze, 10 Silver, 21 Gold, 3 Platinum). This is a repository self-assessment, **not an official Home Assistant tier or certification**. No core tier is added to manifest.json. These implementation changes are included from v1.2.0; earlier installed versions require an explicit update.

## Result

| Tier | Met | N/A | Not met / Unknown |
|---|---:|---:|---:|
| Bronze | 15 | 5 | 0 |
| Silver | 9 | 1 | 0 |
| Gold | 17 | 4 | 0 |
| Platinum | 1 | 2 | 0 |

All **42 applicable rules are Met**, with **12 rule-specific exceptions** below. These are not blanket custom-integration exemptions. Core-only details are adapted explicitly: repository user docs, local brand assets, translations/en.json and a repository-wide strict mypy CI gate. No unused authentication, discovery, network client or automatic physical-device ownership is introduced.

## Rule evidence

Python paths below are under `custom_components/ecoflow_smart_charge/`; test names refer to `tests/ha/` unless otherwise qualified. The linked upstream page is the rule definition, including its Exceptions section.

### Bronze

| Rule | Result | Evidence / exception |
|---|---|---|
| [action-setup](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/action-setup.md) | Met | `__init__.py:async_setup` registers once and rejects missing/wrong-domain/unloaded entries; `test_review_services.py` covers permissions/targets. |
| [appropriate-polling](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/appropriate-polling.md) | Met | `__init__.py:tick`, `reader.py:refresh`: minute local safety checks, quarter-hour plans, hourly successful Tibber fetch cache; daily statistics. |
| [brands](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/brands.md) | Met | `brand/icon.png` inside the integration; HACS validation has no brands ignore (custom-repository adaptation). |
| [common-modules](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/common-modules.md) | Met | `entity.py:RuntimeEntity` is shared; no DataUpdateCoordinator subclass exists to move. Existing runtime/reader separation is retained. |
| [config-flow](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/config-flow.md) | Met | `config_flow.py`: UI selectors and translated field descriptions, separate data/options; no name field. HA Rename owns labels; legacy titles/data survive. |
| [config-flow-test-coverage](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/config-flow-test-coverage.md) | Met | `tests/ha/test_platinum_flows.py` exercises setup/reconfigure error → correction → completion on the same flow and explicitly asserts the intentional None config-entry unique_id contract; stable battery IDs enforce ownership. Existing suites cover duplicates, options and pending recovery. |
| [dependency-transparency](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/dependency-transparency.md) | N/A | No external requirements/vendor client in manifest.json; only stdlib and HA-provided modules. The rule explicitly exempts integrations with no external requirements. |
| [docs-actions](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-actions.md) | Met | `docs/usage.md` → Action and automation examples; `services.yaml` documents the entry target. Only recalculate is provided. |
| [docs-conditions](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-conditions.md) | N/A | No custom condition platform/types are provided. Generic HA state conditions are not integration-provided conditions (rule exception). |
| [docs-high-level-description](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-high-level-description.md) | Met | README opening describes price-based grid charging, solar planning and estimates. |
| [docs-installation-instructions](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-installation-instructions.md) | Met | README → prerequisites and numbered Marketplace/HACS setup, with the supported-version distinction. |
| [docs-removal-instructions](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-removal-instructions.md) | Met | README → safe removal: stop, confirm restoration, retain unresolved journals, remove entry/repository/cards/references. |
| [docs-triggers](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-triggers.md) | N/A | No custom trigger platform/types are provided. Internal subscriptions are not user-facing custom triggers (rule exception). |
| [entity-event-setup](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/entity-event-setup.md) | Met | `entity.py:async_added_to_hass` and `sensor.py:PVEnergySensor.async_added_to_hass` register lifecycle-bound subscriptions with async_on_remove. |
| [entity-unique-id](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/entity-unique-id.md) | Met | `entity.py:RuntimeEntity` uses immutable entry_id plus stable keys; the historical threshold key is retained. |
| [has-entity-name](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/has-entity-name.md) | Met | `entity.py:RuntimeEntity._attr_has_entity_name = True`; every platform inherits it. |
| [runtime-data](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/runtime-data.md) | Met | `runtime.py:SmartChargeConfigEntry = ConfigEntry[Runtime]`; setup, platforms, diagnostics and options consumers use the typed alias. |
| [test-before-configure](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/test-before-configure.md) | N/A | Helper-style local calculation over already configured HA providers: no owned connection to test (rule exception). Selection/state/unit validation still runs before entry creation. |
| [test-before-setup](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/test-before-setup.md) | N/A | No owned transport connection; local calculation/helper exception. Journal and overlap checks run at setup, while passive startup preserves recovery/status access before sources/Recorder are ready. |
| [unique-config-entry](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/unique-config-entry.md) | Met | `config_flow.py:source_conflict` and setup enforce physical battery ownership using stable device IDs and legacy reserve IDs; rename regressions remain. |

### Silver

| Rule | Result | Evidence / exception |
|---|---|---|
| [action-exceptions](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/action-exceptions.md) | Met | `runtime.py:async_request` wraps every entity/domain action. Invalid input → translated ServiceValidationError; operational/command failures → HomeAssistantError; pending readback is not failure. |
| [config-entry-unloading](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/config-entry-unloading.md) | Met | `__init__.py:async_unload_entry` / `runtime.py:async_close` cancel resources only when safe; failed unload keeps restore-only draining and retry timers. Lifecycle regression suites cover this. |
| [docs-configuration-parameters](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-configuration-parameters.md) | Met | README and `docs/usage.md` explain Simple/Advanced, policies, defaults, units/bounds, Shadow/Active and permission. |
| [docs-installation-parameters](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-installation-parameters.md) | Met | `docs/usage.md` → six setup fields, including Tibber home-key source and optional PV energy. |
| [entity-unavailable](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/entity-unavailable.md) | Met | `sensor.py:PlanSensor.available` and PVEnergySensor.available reflect source loss; status/reason and local recovery controls stay usable; tests cover source loss/recovery. |
| [integration-owner](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/integration-owner.md) | Met | manifest codeowner @mischiminator; owner-authored PRs #15–19 and merged #19 on 2026-12-06 establish current activity. See owner evidence below; support-response SLA is not asserted. |
| [log-when-unavailable](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/log-when-unavailable.md) | Met | `reader.py:refresh` logs the first outage and the recovery once each at INFO, not every changed source detail; `test_platinum_entity_health.py` verifies transitions. |
| [parallel-updates](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/parallel-updates.md) | Met | Every platform declares PARALLEL_UPDATES: sensor/binary_sensor 0, control platforms 1. Runtime serializes shared entry work. |
| [reauthentication-flow](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/reauthentication-flow.md) | N/A | No credentials, account login or owned authentication. EcoFlow/Tibber source integrations own reauthentication (rule exception). |
| [test-coverage](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/test-coverage.md) | Met | Fresh branch+statement coverage: all 22 modules 100%; 1,600 executable statements and 486 branches, no missed statements/branches. See verification below. |

### Gold

| Rule | Result | Evidence / exception |
|---|---|---|
| [devices](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/devices.md) | Met | `entity.py:device_info`: one stable SERVICE device, entry label, truthful project manufacturer, virtual controller model and integration software version. |
| [diagnostics](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/diagnostics.md) | Met | `diagnostics.py` allowlists mode/status/recovery phase/counts; no raw mappings, history, account IDs, tokens or serials. HA diagnostics tests cover it. |
| [discovery](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/discovery.md) | N/A | No discoverable endpoint belongs to this local helper; it selects existing provider entries/devices. Physical discovery belongs to the source integrations (rule exception). |
| [discovery-update-info](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/discovery-update-info.md) | N/A | No discovery protocol or stored host/address to rediscover (same explicit no-discoverable-device exception); source edits use reconfigure. |
| [docs-data-update](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-data-update.md) | Met | README and `docs/usage.md` document minute safety, quarter-hour planning, event-driven updates, hourly successful price fetches and learning cadence. |
| [docs-examples](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-examples.md) | Met | `docs/usage.md` contains targeted recalculate/button actions and an ordinary HA automation notifying on recovery_blocked; placeholders must be replaced. |
| [docs-known-limitations](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-known-limitations.md) | Met | README and `docs/usage.md` cover synchronized systems, provider/unit expectations, learning gaps, estimates, explicit battery selection and recovery constraints. |
| [docs-supported-devices](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-supported-devices.md) | Met | README and `docs/usage.md` describe the STREAM source protocol/family and capacity matching; unknown-model capacity fallback is not arbitrary-device certification. |
| [docs-supported-functions](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-supported-functions.md) | Met | `docs/usage.md` inventories controls, all planning/diagnostic sensors, optional PV energy and binary sensors, with meanings/default-disable behavior. |
| [docs-troubleshooting](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-troubleshooting.md) | Met | README reason table and `docs/usage.md` Repairs, source checks, debug logs, redacted diagnostic download, support and safe removal. |
| [docs-use-cases](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/docs-use-cases.md) | Met | README explains solar-first cheap-window charging and command-free Shadow evaluation; documentation gives an actionable recovery-notification use case. |
| [dynamic-devices](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/dynamic-devices.md) | N/A | Explicit single-fixed-device-per-entry exception: this integration owns one virtual controller, not the physical EcoFlow devices. New physical batteries require intentional reconfiguration. |
| [entity-category](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/entity-category.md) | Met | Config controls use CONFIG; recalculate/internal diagnostics use DIAGNOSTIC. Tests inspect native metadata and registry behavior. |
| [entity-device-class](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/entity-device-class.md) | Met | Energy outputs/capacity use ENERGY with kWh; timestamps use TIMESTAMP; solar/marker days use DATE and native date values. No misleading price/battery classes. |
| [entity-disabled-by-default](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/entity-disabled-by-default.md) | Met | Rarely needed full_marker_day and avoided_price_ct are disabled on first registration. Card dependencies remain enabled; existing registry choices are preserved. |
| [entity-translations](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/entity-translations.md) | Met | Runtime English/German entity strings and stable translation_key on each platform; `test_release_alignment.py` checks the registry surface. |
| [exception-translations](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/exception-translations.md) | Met | `runtime.py:async_request` and setup errors use translation_domain/key; EN/DE exception strings exist; caught internal parser exceptions remain internal. |
| [icon-translations](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/icon-translations.md) | Met | Custom/state-based icons are defined in icons.json by translation keys; no hardcoded Python icon properties. This was exempt before icons were added. |
| [reconfiguration-flow](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/reconfiguration-flow.md) | Met | `config_flow.py:async_step_reconfigure`: source prefills, validation, ownership check, journal guard and listener-owned reload; tests preserve legacy labels and controller identity. |
| [repair-issues](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/repair-issues.md) | Met | `issues.py` creates translated issues with entry-scoped IDs and explicit removal cleanup for blocked journal, pending Shadow recovery and conflicting ownership. The supported older-HA API does not provide native config_entry_id issue linking; no automatic native hide-on-disable behavior is claimed. No reset action, journal deletion or automatic reserve changes. |
| [stale-devices](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/stale-devices.md) | N/A | Explicit single-fixed-device-per-entry exception: the sole controller device follows entry lifetime. Never delete or reparent ecoflow_cloud source devices. |

### Platinum

| Rule | Result | Evidence / exception |
|---|---|---|
| [async-dependency](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/async-dependency.md) | N/A | No external I/O dependency/client (rule exception). Recorder’s documented executor and local bundled-file I/O are not a synchronous vendor library. |
| [inject-websession](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/inject-websession.md) | N/A | No outbound HTTP client/request in this integration (rule exception). HA service calls and serving the bundled frontend do not require an unused HTTP session. |
| [strict-typing](https://raw.githubusercontent.com/home-assistant/contributors.home-assistant.io/main/src/content/docs/core/quality-scale/strict-typing.md) | Met | `pyproject.toml` strict mypy scope is the entire integration; `python -m mypy --strict` and matching CI cover all 22 modules. No exclusions or global error suppressions. |

## Owner evidence and correction to the initial audit

The initial audit conservatively left integration-owner Unknown because there were no support issues. The live rule actually requires a listed owner and review of whether that owner is active; it does not demand an existing support-ticket response history. The manifest lists @mischiminator. Public reads show five recent owner-authored PRs (#15–19); #19 was merged December 6, 2026 at 11:46:43 UTC. The issue endpoint returned 19 PRs and zero actual issues. This supports current owner activity, **not** a fabricated support history or future responsiveness guarantee. Continued owner activity remains a maintenance obligation.

## Reproduce the offline verification

Use Python 3.14.7 and the pinned test/lint dependencies. No live HA or device endpoint is used; pytest disables IP sockets.

```sh
python -m pytest -q -p no:cacheprovider --cov=custom_components.ecoflow_smart_charge --cov-branch --cov-report=term-missing
python -m mypy --strict
python -m ruff check .
python -m ruff format --check .
```

Observed functional checkpoint: **501 tests passed**, all 22 Python modules at **100% statement and branch coverage**, **1,600 statements / 486 branches**. Strict mypy passed all 22 modules; Ruff lint/format passed. The official hassfest container also validated the read-only checkout with zero invalid integrations (image digest `sha256:fde7847abc1fcbd73ca89b69b11b2d0335111fd001d6e5c03770d4a098ebd761`, networking disabled). Tests include simulated transport failures and preserve journal/stop-setting behavior; they are not physical battery tests. Later verification-only tests may increase the test count without changing this checkpoint.

## Independent review

Independent code review approved the implementation at `e0a9ea2125a4090457ae621421453177050a78cf`. The separate rule review identified two explicit checklist gaps and one wording correction. Follow-up review at `34780422031bc88f6b3e7168cc07c665cdf7582d` confirmed all three closed: created-entry identity assertions, INFO-level transition logging and the older-HA entry-scoped repair wording. It independently ran 71 focused tests and confirmed **42 Met / 12 N/A / 0 Not met / 0 Unknown**. The complete historical reports and closure addendum are retained outside the source checkout.

## Limits

No official tier is awarded to custom integrations. Publication is separate from deployment: this assessment does not establish a Home Assistant update/restart or any physical reserve commands. Real-device operation, future support responsiveness, and current-branch remote HACS/hassfest jobs are not established by offline pytest/mypy. Review the diff and validate the integration in a real installation before a release. The assessment compared against v1.1.1; the reviewed implementation is included from v1.2.0.
