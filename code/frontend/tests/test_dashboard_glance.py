"""S1-05: the dashboard opens at a glance, can switch to live charts, and shows the disclaimer.

Spec: code/specs/features/S1-05-dashboard.md
Scenarios: Emulated telemetry shows the latest values at a glance;
           Switch between at-a-glance and charts;
           The dashboard shows the medical disclaimer
"""

import reflex as rx

from healthify.components.card import device_card
from healthify.state.dashboard import DashboardState


def _rendered() -> str:
    return str(device_card())


def _dashboard_state() -> DashboardState:
    browser = rx.State(_reflex_internal_init=True)
    return browser.get_substate(DashboardState.get_full_name().split(".")[1:])


def test_dashboard_opens_at_a_glance():
    assert _dashboard_state().show_charts is False


def test_toggle_switches_between_views():
    state = _dashboard_state()
    state.toggle_charts()
    assert state.show_charts is True
    state.toggle_charts()
    assert state.show_charts is False


def test_card_has_a_view_switch_and_both_views():
    rendered = _rendered()
    assert "At a glance" in rendered and "Charts" in rendered
    assert "LineChart" in rendered  # charts are still available behind the toggle


def test_dashboard_card_shows_disclaimer_and_link():
    rendered = _rendered()
    assert "not medical advice" in rendered
    assert "/disclaimer" in rendered
