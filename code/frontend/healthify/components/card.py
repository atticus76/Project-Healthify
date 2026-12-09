import reflex as rx
from ..state.telemetry import TelemetryState
from ..state.devices import DeviceState
from ..state.dashboard import DashboardState
from backend.telemetry_emulator import DATA_TYPES


def _telemetry_chart(title: str, points) -> rx.Component:
    return rx.vstack(
        rx.text(title, weight="bold", size="2"),
        rx.recharts.line_chart(
            rx.recharts.line(
                data_key="value",
                type_="monotone",
                stroke="#38a169",
                is_animation_active=False,
            ),
            rx.recharts.x_axis(
                data_key="time",
                type_="number",
                domain=[1, 10],
                ticks=list(range(1, 11)),
            ),
            rx.recharts.y_axis(),
            data=points,
            width="100%",
            height=120,
        ),
        width="100%",
        min_width="100%",
        max_width="100%",
        align="stretch",
        align_self="stretch",
        spacing="1",
    )


def _reading_tile(reading) -> rx.Component:
    return rx.vstack(
        rx.text(reading["label"], size="1", color="gray"),
        rx.text(reading["value"], weight="bold", size="5"),
        rx.text(reading["unit"], size="1"),
        spacing="0",
        align="center",
        padding="0.6em",
        border_radius="8px",
        background_color=rx.color_mode_cond("#ffffff", "#1a202c"),
        border=rx.color_mode_cond("1px solid #e2e8f0", "1px solid #4a5568"),
    )


def _glance_grid() -> rx.Component:
    return rx.cond(
        TelemetryState.readings.length() > 0,
        rx.grid(
            rx.foreach(TelemetryState.readings, _reading_tile),
            columns=rx.breakpoints(initial="2", sm="3"),
            gap="2",
            width="100%",
        ),
        rx.text("Waiting for the first reading...", size="2", color="gray"),
    )


def _view_switch() -> rx.Component:
    return rx.segmented_control.root(
        rx.segmented_control.item("At a glance", value="glance"),
        rx.segmented_control.item("Charts", value="charts"),
        value=rx.cond(DashboardState.show_charts, "charts", "glance"),
        on_change=DashboardState.set_view,
        size="1",
    )


def _disclaimer_note() -> rx.Component:
    return rx.text(
        "Healthify is not medical advice and can't detect emergencies. ",
        rx.link("Read the disclaimer", href="/disclaimer"),
        size="1",
        color="gray",
        text_align="center",
    )


_GOOGLE_BADGES = {
    "connected": ("Device Connected", "green"),
    "sync_failed": ("Sync failed", "red"),
    "reconnect_required": ("Reconnect required", "orange"),
}


def _google_status_badge() -> rx.Component:
    return rx.match(
        DeviceState.status,
        *[(key, rx.badge(label, color_scheme=color)) for key, (label, color) in _GOOGLE_BADGES.items()],
        rx.badge("Unknown", color_scheme="gray"),
    )


def _google_device_view() -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.text("Google Health", weight="bold"), _google_status_badge(), spacing="2", align="center"),
        rx.text("Account: ", rx.text.strong(DeviceState.email)),
        rx.cond(
            DeviceState.device_name != "",
            rx.text("Device: ", rx.text.strong(DeviceState.device_name)),
        ),
        rx.text("Last sync: ", DeviceState.last_sync, size="2", color="gray"),
        rx.cond(
            DeviceState.summaries.length() > 0,
            rx.vstack(
                rx.foreach(DeviceState.summaries, lambda line: rx.text(line, size="2")),
                spacing="1",
                align="start",
            ),
            rx.text("No readings synced yet.", size="2", color="gray"),
        ),
        rx.button(
            "Manage Device",
            on_click=rx.redirect("/devices"),
            size="2",
            width="160px",
            background_color=rx.color_mode_cond("#2f855a", "#276749"),
            color="white",
        ),
        align="center",
        spacing="3",
    )


def device_card() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Device Telemetry", size="6"),
            rx.cond(
                TelemetryState.enabled,
                rx.vstack(
                    rx.text("Device: ", TelemetryState.device_name, weight="bold"),
                    rx.badge("SIMULATED FITBIT DATA", color_scheme="green"),
                    rx.text(
                        "Profile: ",
                        TelemetryState.level,
                        " | ",
                        str(len(DATA_TYPES)),
                        " data types active",
                    ),
                    rx.button(
                        "View Telemetry",
                        on_click=rx.redirect("/emulator"),
                        size="2",
                        width="160px",
                        background_color=rx.color_mode_cond(
                            "#2f855a", "#276749"
                        ),
                        color="white",
                    ),
                    _view_switch(),
                    rx.cond(
                        DashboardState.show_charts,
                    rx.box(
                        _telemetry_chart("Steps", TelemetryState.steps_points),
                        _telemetry_chart("Heart rate", TelemetryState.heart_rate_points),
                        _telemetry_chart(
                            "Resting heart rate",
                            TelemetryState.resting_heart_rate_points,
                        ),
                        _telemetry_chart("Heart-rate variability", TelemetryState.hrv_points),
                        _telemetry_chart(
                            "Daily heart-rate variability",
                            TelemetryState.daily_hrv_points,
                        ),
                        _telemetry_chart(
                            "Active-zone minutes",
                            TelemetryState.zone_minutes_points,
                        ),
                        _telemetry_chart("Total calories", TelemetryState.calories_points),
                        _telemetry_chart("Distance", TelemetryState.distance_points),
                        _telemetry_chart(
                            "Oxygen saturation",
                            TelemetryState.oxygen_points,
                        ),
                        width="100%",
                        min_width="100%",
                        align="stretch",
                        align_self="stretch",
                        box_sizing="border-box",
                        contain="size",
                        min_height="390px",
                        flex="1 0 390px",
                        overflow_y="auto",
                        overflow_x="hidden",
                        padding="0.5em",
                        border_radius="8px",
                        background_color=rx.color_mode_cond("#ffffff", "#1a202c"),
                    ),
                        _glance_grid(),
                    ),
                    width="100%",
                    flex_grow=1,
                    align="stretch",
                    spacing="3",
                ),
                rx.cond(
                DeviceState.status != "disconnected",
                _google_device_view(),
                rx.vstack(
                    rx.text("Connect a device or enable simulated Fitbit telemetry."),
                    rx.button(
                        "Connect a Device",
                        on_click=rx.redirect("/devices"),
                        size="2",
                        width="160px",
                        background_color=rx.color_mode_cond(
                            "#2f855a", "#276749"
                        ),
                        color="white",
                        _hover={
                            "background_color": rx.color_mode_cond(
                                "#276749", "#1c4532"
                            ),
                        },
                    ),
                    align="center",
                    spacing="3",
                ),
                ),
            ),
            _disclaimer_note(),
            align="center",
            justify="center",
            spacing="3",
            width="100%",
            min_height="300px",
            flex_grow=1,
        ),
        width="100%",
        min_height="360px",
        display="flex",
        flex_direction="column",
        flex_grow=1,
        padding="2em",
        border_radius="12px",
        background_color=rx.color_mode_cond("#f7fafc", "#2d3748"),
        border=rx.color_mode_cond("1px solid #e2e8f0", "1px solid #4a5568"),
        box_shadow=rx.color_mode_cond(
            "0 8px 24px rgba(0, 0, 0, 0.15)",
            "0 8px 24px rgba(0, 0, 0, 0.45)",
        ),
    )