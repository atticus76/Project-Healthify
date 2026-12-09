"""S1-05: the dashboard shows the latest value of each metric.

Spec: code/specs/features/S1-05-dashboard.md
Scenario: Emulated telemetry shows the latest values at a glance
"""

from backend.telemetry_emulator import generate_fitbit_data, latest_readings

EXPECTED_LABELS = [
    "Steps", "Heart rate", "Resting HR", "HRV", "Daily HRV",
    "Zone minutes", "Calories", "Distance", "SpO2",
]


def test_one_reading_per_metric_with_label_value_and_unit():
    readings = latest_readings(generate_fitbit_data("Medium"))
    assert [r["label"] for r in readings] == EXPECTED_LABELS
    for reading in readings:
        assert reading["value"] not in ("", None)
        assert set(reading) == {"label", "value", "unit"}


def test_distance_is_shown_in_km():
    data = generate_fitbit_data("Medium")
    data["distance"]["dataPoints"][0]["distance"]["distanceMillimeters"] = 2_500_000
    distance = next(r for r in latest_readings(data) if r["label"] == "Distance")
    assert (distance["value"], distance["unit"]) == ("2.50", "km")


def test_missing_metric_shows_a_dash():
    data = generate_fitbit_data("Medium")
    data["steps"]["dataPoints"] = []
    steps = next(r for r in latest_readings(data) if r["label"] == "Steps")
    assert steps["value"] == "—"
