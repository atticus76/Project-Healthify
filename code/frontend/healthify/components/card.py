import reflex as rx
from ..state.telemetry import TelemetryState
from ..state.devices import DeviceState
from backend.telemetry_emulator import DATA_TYPES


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
                    rx.cond(
                        TelemetryState.readings.length() > 0,
                        rx.grid(
                            rx.foreach(TelemetryState.readings, _reading_tile),
                            columns=rx.breakpoints(initial="2", sm="3"),
                            gap="2",
                            width="100%",
                        ),
                        rx.text("Waiting for the first reading...", size="2", color="gray"),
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