# Configuration, entities and examples

EcoFlow Smart Charge creates **one virtual controller device per integration entry**. It reads explicitly selected EcoFlow Cloud, Forecast.Solar, Tibber Prices and Home Assistant entities. It does not own those integrations' physical devices, accounts or credentials.

## Setup fields

| Field | What to select / where to find it |
|---|---|
| EcoFlow batteries | Between 1 and 10 batteries in the same synchronized system, already set up in EcoFlow Cloud. Never select one battery in two controllers. |
| EcoFlow Smart Meter | The EcoFlow device that exposes net grid energy for the household served by these batteries. |
| Forecast.Solar entry | The configured entry for the relevant solar installation, with full-day, remaining-today and tomorrow forecasts. |
| Tibber Prices entry | The configured entry exposing the current interval price and best-price window. Tibber itself must also provide `tibber.get_prices`. |
| Existing PV energy meter | Optional energy sensor with Wh/kWh statistics for the same installation. Leave empty to create the integration's PV energy sensor from the batteries' PV power. |
| Tibber home | Choose the suggested home, or copy its key from the `prices` map returned by `tibber.get_prices` in Developer tools → Actions. It must match your selected current-price/window sources. |

New entries use the title EcoFlow Smart Charge; customize it with Home Assistant Rename rather than a setup name field. Existing labels are retained. Unambiguous selections are suggested; check them before submitting. Sources must be enabled and available, with valid units. The integration stores source selections separately from changeable options. Use **Reconfigure** for sources and **Configure** for options. Reconfiguration cannot change sources while a session or recovery journal is pending. Source changes reload the entry; options apply in place.

## Options and bounds

The main README explains Simple/Advanced and the economic policies. The complete numerical bounds are:

| Advanced setting | Default | Accepted values |
|---|---|---|
| Minimum price advantage | 20% | 0–100% |
| Charge price ceiling | 32 ct/kWh | −100–1000 ct/kWh |
| Minimum net saving | 3 ct/kWh | 0–1000 ct/kWh |
| Total efficiency | 0.85 | 0.01–1, as a fraction |
| Wear cost | 2 ct/kWh | 0–100 ct/kWh |
| Fallback capacity per battery | 1.92 kWh | 0.01–100 kWh |

Settings mode is `simple` or `advanced`; new installations use Simple. Simple's policy is `save_more` (1 ct/kWh), `balanced` (3, default) or `protect_battery` (6), and its additional percentage threshold is zero. Saved Advanced values are retained. The other technical limits still apply.

Controller mode is `shadow` (default, no commands) or `active`. Price charging permission is initially off. Active requires Self-powered on every selected battery. A policy or settings-mode change does not enable charging. Turning permission off requests restoration; moving to Shadow can leave recovery pending, and Shadow itself never sends reserve commands.

## Supported devices and limitations

- Supported source protocol: EcoFlow Cloud's STREAM entity mapping, with the required SOC, backup reserve, Self-powered, charge/discharge energy and PV power entities. A unique system-load master is optional; individual-command fallback is retained when it cannot be identified.
- Recognized capacity families: STREAM Ultra X, 3.84 kWh; other STREAM model prefixes, 1.92 kWh. Model matching is case-insensitive. Unknown models use the configured fallback; that is **not** a claim that arbitrary non-STREAM products support this protocol.
- DELTA/RIVER products, unrelated meter integrations, other price providers/currencies and missing/renamed provider unique-ID formats are not supported by this source resolver. Capacity recognition is not equivalent to physical-device certification.
- One entry selects one synchronized battery system. Adding a physical battery requires explicit Reconfigure consent, and available history for its energy streams; the integration does not automatically adopt new hardware or remove devices owned by other integrations.
- Only published EUR/kWh or ct/kWh prices are used. Estimates depend on history, forecasts, usable capacity, losses and wear assumptions; they are not measured savings or guarantees.
- The consumption profile needs at least three valid samples in **every** hourly bucket from the previous 14 complete local days. Missing statistics can extend learning. PV correction separately needs three accepted daily comparisons.
- Runtime decisions use existing HA states and events, a minute safety check and quarter-hour scheduling. Battery SOC availability transitions trigger immediate evaluation after startup or reconnection; routine SOC value changes remain scheduled. Successful full Tibber price fetches are cached hourly. Source outages block charging; they do not justify substituting zero for missing data.
- No separate vendor login, HTTP client, background discovery service or external credential store is created here. Repair problems in the source integrations through their own UI.

## Entity inventory

Entity IDs are assigned by Home Assistant and may differ from the examples. The keys below are stable translation/unique-ID suffixes, **not fixed entity IDs**. All entities belong to the controller's virtual service device. Configuration controls remain available during source outages so the user can stop charging or choose recovery settings.

### Controller controls

| Platform / key | Function |
|---|---|
| switch / `master` | Permit new price-charging sessions; off requests restoration. |
| select / `mode` | Shadow preview or Active guarded control. |
| select / `settings_mode` | Simple or Advanced configuration UI/effective policy. |
| select / `charging_policy` | Simple policy selection. |
| button / `recalculate` | Evaluate now through the normal safety gates. |
| number / `minimum_price_advantage` | Saved Advanced percentage threshold. Editing selects Advanced. |
| number / `charge_ceiling_ct` | Charge price ceiling. |
| number / `minimum_net_saving_ct` | Saved Advanced net-saving threshold. Editing selects Advanced. |
| number / `efficiency` | Assumed total efficiency. |
| number / `wear_cost_ct` | Wear allowance per delivered kWh. |
| number / `capacity_kwh` | Fallback capacity for unrecognized models. |

### Planning and diagnostic sensors

| Sensor key | Meaning |
|---|---|
| `status` | Runtime phase, including Shadow, charging and recovery states; stays available to explain faults. Its source-list attributes support the bundled card. |
| `reason` | Planner decision reason; `detail` identifies a blocking source and `self_powered` shows operating-mode readiness. |
| `missing_energy_kwh` | Energy missing to a full battery before the solar contribution. |
| `grid_kwh` | Planned grid contribution. |
| `target_soc` | Shared planned reserve target, not a measured battery SOC. |
| `solar_surplus_kwh` | Forecast solar contribution after demand/loss assumptions. |
| `avoided_price_ct` | Later consumption-weighted reference price; diagnostic, disabled by default on new installations. |
| `net_saving_ct` | Forecast net benefit per delivered kWh, not total measured money saved. |
| `price_advantage_percent` | Forecast percentage price advantage. |
| `pv_correction` | Learned solar-forecast multiplier. |
| `full_marker_day` | Solar day already marked full; diagnostic, disabled by default on new installations. |
| `solar_day` | The solar period used by the current plan. |
| `plan_updated` | Planning quarter-hour timestamp, rather than a timestamp for every refresh. |
| `profile_samples` | Minimum valid sample count across the 24 hourly buckets. |
| `corrected_forecast_kwh` | Corrected forecast for the relevant solar day. |
| `pv_energy` | Optional integrated PV energy sensor, created only when no existing PV meter was selected. |

Plan-dependent sensors become unavailable when their required input cannot be obtained; a missing individual result is unknown. Status/reason and stored learning/marker values remain inspectable. The PV energy sensor becomes unavailable when its power input is missing, retaining its stored total and skipping invalid intervals. Existing user-enabled/disabled entity choices are not overwritten by defaults. Card-essential diagnostics remain enabled.

### Binary sensors

| Key | Meaning |
|---|---|
| `shadow_active` | Controller is in command-free Shadow mode. |
| `recovery_pending` | A saved session or blocked journal still exists; this can also be on during an ordinary charging session. |
| `session_active` | A captured/charging session exists, rather than only restoration. |
| `sources_valid` | Current snapshot passes the validity gate. |
| `permission` | Current snapshot is valid, economically allowed and has price-charging permission. |

## Action and automation examples

The integration provides `ecoflow_smart_charge.recalculate`, with the required `config_entry_id` field. Choose the entry in Developer tools → Actions; do not copy credentials or edit `.storage`. User calls require an administrator; HA automations without a user context are supported. Standard button/entity actions use HA's normal entity permissions. Invalid inputs raise a translated validation error; action/device failures raise a translated Home Assistant error and retain the journal for recovery.

```yaml
action: ecoflow_smart_charge.recalculate
data:
  config_entry_id: REPLACE_WITH_YOUR_SELECTED_ENTRY_ID
```

To invoke the normal button instead, choose its actual entity ID:

```yaml
action: button.press
target:
  entity_id: button.YOUR_CONTROLLER_recalculate_plan
```

Optional notification on a blocked journal (replace the status entity ID):

```yaml
alias: Report blocked battery recovery
triggers:
  - trigger: state
    entity_id: sensor.YOUR_CONTROLLER_controller_status
    to: recovery_blocked
actions:
  - action: persistent_notification.create
    data:
      title: Battery recovery needs attention
      message: Open Settings > System > Repairs. Keep the recovery journal and confirm the reserve before removing the controller.
```

These are ordinary HA state triggers and actions, not custom trigger/condition platforms. Do not automate deleting journals, clearing recovery flags or switching back to Active after an unexplained fault.

## Troubleshooting and support

1. Start with the Decision reason sensor and bundled card; see the README's reason table. For an unavailable plan, restore the named source/integration instead of changing reserve targets blindly.
2. Open **Settings → System → Repairs** for blocked journals, pending recovery in Shadow or overlapping controllers. These are instructions, not automatic fixes. Keep backups and journals; ordinary temporary outages/normal restoration do not produce a new repair on every tick. Issues are scoped to each entry, retained over unload/reload and removed with that entry.
3. For logs, use **Settings → Devices & services → EcoFlow Smart Charge → Enable debug logging** where offered. Reproduce once and disable it. Alternatively set `custom_components.ecoflow_smart_charge: debug` under Home Assistant's logger configuration. A source outage is logged once, and recovery once, rather than once per poll.
4. Download the integration's diagnostics for a summary of mode, status and recovery phase. The export deliberately excludes entity mappings, histories and identifiers; state attributes/logs can still contain source entity IDs. Review anything before sharing it.
5. Report reproducible problems in this repository's GitHub Issues. Maintainer: `@mischiminator` (also declared in the manifest). Include HA/integration versions, the symptom, steps and reviewed summary diagnostics; do not post tokens, serial numbers, household histories or a raw journal/config-entry dump. Follow the README's safe-removal procedure before uninstalling.
