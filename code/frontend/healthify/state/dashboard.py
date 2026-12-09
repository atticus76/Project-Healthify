import reflex as rx

class DashboardState(rx.State):
    sort_a_to_z: bool = False

    def toggle_sort(self):
        self.sort_a_to_z = not self.sort_a_to_z

    # S1-05: the dashboard opens at a glance; users can switch to the live charts.
    show_charts: bool = False

    def toggle_charts(self):
        self.show_charts = not self.show_charts

    def set_view(self, value: str | list[str]):
        self.show_charts = value == "charts"
