"""S1-05: the dashboard is at a glance, with no charts, and shows the disclaimer.

Spec: code/specs/features/S1-05-dashboard.md
Scenarios: Emulated telemetry shows the latest values at a glance;
           The dashboard shows the medical disclaimer
"""

from healthify.components.card import device_card


def _rendered() -> str:
    return str(device_card())


def test_dashboard_card_has_no_charts():
    assert "LineChart" not in _rendered()


def test_dashboard_card_shows_disclaimer_and_link():
    rendered = _rendered()
    assert "not medical advice" in rendered
    assert "/disclaimer" in rendered
