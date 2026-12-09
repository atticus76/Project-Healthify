# S1-05: Dashboard (at a glance)

**Status:** Draft. Implemented on the user's explicit override before approval (decided 2026-12-09), the same way S1-03 was.
**Requirements:** FR-07 (summary of the user's data), FR-03 (disclaimer)
**User story:** US-03 Dashboard
**Owner:** Mohammad1789 (original dashboard), atticus76 (this change)

## Decision (decided 2026-12-09)

The dashboard **opens at a glance**: it shows the latest value of each metric. A switch lets the user change to the existing live charts and back (toggle added 2026-12-09, at the user's request).
Trend charts (by day or week, with date ranges) belong to **S2-05 Reports & analytics**. Multi-day trends also depend on stored history, which S3-04 adds; `telemetry_snapshots` keeps only the latest sync.

The nine live emulator charts (which reset every 10 refreshes) are kept unchanged behind the switch. They show the current session, not trends.

## Behaviour

- **View switch:** an "At a glance / Charts" control on the telemetry card. Defaults to At a glance on every page load (`DashboardState.show_charts`, not saved).
- **Emulated data (At a glance):** a grid of tiles, one per numeric metric (steps, heart rate, resting heart rate, HRV, daily HRV, active-zone minutes, calories, distance, SpO2). Each tile shows the metric's label, its latest value, and its unit. The "SIMULATED FITBIT DATA" badge stays as the source label.
- **Google data:** unchanged. It shows the connection badge, the last sync time, and one line per metric.
- **No device:** unchanged. It shows the "Connect a Device" prompt.
- **Disclaimer (FR-03):** the telemetry card always shows a one-line "not medical advice" note that links to `/disclaimer`.
- **Refresh:** unchanged. The hidden auto-refresh button keeps updating the values.
- Distance is shown in km, not the raw millimetres.

## Acceptance scenarios

```gherkin
Scenario: Emulated telemetry shows the latest values at a glance
  Given the telemetry emulator has generated a reading
  When I view the dashboard
  Then I see one tile per metric with its label, latest value and unit
  And the charts are hidden

Scenario: Switch between at-a-glance and charts
  Given I am viewing emulated telemetry at a glance
  When I choose "Charts"
  Then I see the live chart for each metric
  When I choose "At a glance"
  Then I see the tiles again

Scenario: The dashboard shows the medical disclaimer
  Given I am on the dashboard
  Then I see that Healthify does not give medical advice
  And a link to the full disclaimer
```

## Tasks

1. ✅ Test `latest_readings` (backend) and the dashboard card (frontend) from the scenarios. Watch them fail.
2. ✅ Add `telemetry_emulator.latest_readings(data)`, which returns `{label, value, unit}` per metric.
3. ✅ Add `TelemetryState.readings`, the tiles, and the disclaimer line in `device_card`.
4. ✅ Add `DashboardState.show_charts` and the view switch; keep the existing chart code as is.
5. ☐ Teammate review. Then move the status to Approved and update the roadmap.

## Out of scope

- Trend charts (S2-05), stored history and day-over-day deltas (S3-04).
- Removing the now-unused chart-point state in `TelemetryState`. It's left in place to keep this change small.
