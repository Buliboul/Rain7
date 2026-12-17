import io
import re
from contextlib import redirect_stdout

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Vertical
from textual.widgets import Input, Static
from textual import work, on
from core.palette import PALETTE


def palette_css(code):
    match = re.search(r"38;2;(\d+);(\d+);(\d+)m", code)
    if not match:
        raise ValueError("Invalid RGB palette code")
    red, green, blue = (int(value) for value in match.groups())
    return f"#{red:02X}{green:02X}{blue:02X}"


PRIMARY_CSS = palette_css(PALETTE["primary"])
HISTORY_CSS = palette_css(PALETTE["history"])


class Rain7App(App):
    CSS = f"""
    Screen {{ height: auto; }}
    #report {{ height: auto; color: {PRIMARY_CSS}; }}
    #interaction {{ height: auto; }}
    #navigation {{ height: 1; color: {PRIMARY_CSS}; }}
    #panel {{ height: auto; color: {PRIMARY_CSS}; }}
    #location-panel {{ height: auto; }}
    #location-panel Static {{ color: {PRIMARY_CSS}; }}
    #location-panel Input {{
        width: 24;
        height: 1;
        border: none;
        background: transparent;
        color: {PRIMARY_CSS};
    }}
    #location-panel Input:focus {{
        border: none;
    }}
    #location-panel Input>.input--cursor {{
        background: {PRIMARY_CSS};
        color: auto;
    }}
    #location-panel Input>.input--selection {{
        background: {HISTORY_CSS};
        color: auto;
    }}
    #location-error {{ height: 1; color: {PRIMARY_CSS}; }}
    #loading {{ height: 1; color: {PRIMARY_CSS}; }}
    """

    BINDINGS = [
        Binding("d", "sources", "Sources", show=False),
        Binding("l", "location", "Location", show=False),
        Binding("c", "contact", "Contact", show=False),
        Binding("s", "symbols", "Symbols", show=False),
        Binding("escape", "close_panel", "Close", show=False),
        Binding("q", "quit", "Quit", show=False),
        Binding("ctrl+c", "quit", "Quit", show=False),
    ]

    def __init__(self, rain7_module, lat, lon):
        super().__init__()
        self.rain7 = rain7_module
        self.lat = lat
        self.lon = lon
        self.data = None
        self.request_generation = 0
        self.loading_worker = None
        self.menu_index = 0
        self.active_panel = None

    def compose(self) -> ComposeResult:
        yield Static("", id="report")
        with Container(id="interaction"):
            yield Static("", id="navigation")
            yield Static("", id="panel")
            yield Vertical(id="location-panel")
        yield Static("", id="loading")

    def on_mount(self):
        self.refresh_navigation()
        self.begin_load_data(self.lat, self.lon)

    def begin_load_data(self, lat, lon):
        self.request_generation += 1
        generation = self.request_generation
        self.load_data(lat, lon, generation)

    @work(thread=True, exclusive=True, group="data")
    def load_data(self, lat, lon, generation):
        self.call_from_thread(self.show_loading)
        data = self.rain7.fetch_yr(lat, lon)
        if generation != self.request_generation:
            return
        self.call_from_thread(self.apply_data, lat, lon, data)

    def show_loading(self):
        self.query_one("#loading", Static).update("Retrieving data...")

    def apply_data(self, lat, lon, data):
        self.lat = lat
        self.lon = lon
        self.data = data
        self.query_one("#loading", Static).update("")
        self.refresh_report()

    def refresh_report(self):
        if self.data is None:
            return
        output = io.StringIO()
        with redirect_stdout(output):
            self.rain7.print_report(self.lat, self.lon, data=self.data)
        self.query_one("#report", Static).update(Text.from_ansi(output.getvalue()))

    def refresh_navigation(self):
        items = ["[S] Symbols", "[D] Sources", "[L] Location", "[C] Contact"]
        selected = self.menu_index
        text = "    ".join(
            f"[b]\\{item}[/b]" if index == selected else f"\\{item}"
            for index, item in enumerate(items)
        )
        self.query_one("#navigation", Static).update(text)

    def refresh_panel(self):
        panel = self.query_one("#panel", Static)
        location_panel = self.query_one("#location-panel", Vertical)
        location_panel.remove_children()
        if self.active_panel == "symbols":
            panel.update(
                "Symbols describe hourly precipitation patterns within each day.\n"
                "They indicate changes in intensity within a day, not between consecutive days or forecast uncertainty.\n"
                "▫   No clear pattern\n"
                "∿   Non-directional\n"
                "!?  Highly variable\n\n"
                "▴   Slight increase   △   Moderate increase   ▲   Strong increase\n"
                "▾   Slight decrease   ▽   Moderate decrease   ▼   Strong decrease\n\n"
                "∿▼  Rising then falling   ∿▲  Falling then rising"
            )
        elif self.active_panel == "sources":
            panel.update("[D] Sources\nProvider: Open-Meteo\nModel: ECMWF IFS 0.25°")
        elif self.active_panel == "contact":
            panel.update("stef.starcevic@gmail.com")
        elif self.active_panel == "location":
            panel.update("")
            location_panel.mount(
                Static("Latitude"),
                Input(value=f"{self.lat:.6f}", id="latitude"),
                Static("Longitude"),
                Input(value=f"{self.lon:.6f}", id="longitude"),
                Static("", id="location-error"),
            )
            self.query_one("#latitude", Input).focus()
        else:
            panel.update("")

    def action_symbols(self):
        self.menu_index = 0
        self.active_panel = None if self.active_panel == "symbols" else "symbols"
        self.refresh_navigation()
        self.refresh_panel()

    def action_sources(self):
        self.menu_index = 1
        self.active_panel = None if self.active_panel == "sources" else "sources"
        self.refresh_navigation()
        self.refresh_panel()

    def action_location(self):
        self.menu_index = 2
        self.active_panel = None if self.active_panel == "location" else "location"
        self.refresh_navigation()
        self.refresh_panel()

    def action_contact(self):
        self.menu_index = 3
        self.active_panel = None if self.active_panel == "contact" else "contact"
        self.refresh_navigation()
        self.refresh_panel()

    def action_close_panel(self):
        self.active_panel = None
        self.refresh_panel()

    def on_key(self, event):
        focused = self.screen.focused
        in_location_input = self.active_panel == "location" and isinstance(focused, Input)
        if event.key in ("left", "right") and not in_location_input:
            event.prevent_default()
            event.stop()
            self.menu_index = (
                (self.menu_index - 1 if event.key == "left" else self.menu_index + 1) % 4
            )
            self.active_panel = ("symbols", "sources", "location", "contact")[self.menu_index]
            self.refresh_navigation()
            self.refresh_panel()
        elif event.key in ("up", "down") and in_location_input:
            event.prevent_default()
            event.stop()
            target = "#longitude" if focused.id == "latitude" else "#latitude"
            self.query_one(target, Input).focus()

    @on(Input.Submitted)
    def submit_location(self, event):
        if event.input.id not in ("latitude", "longitude") or self.active_panel != "location":
            return
        try:
            lat = float(self.query_one("#latitude", Input).value.strip())
            lon = float(self.query_one("#longitude", Input).value.strip())
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError
        except (ValueError, OverflowError):
            self.query_one("#location-error", Static).update("Invalid coordinates")
            return

        self.lat = lat
        self.lon = lon
        self.begin_load_data(lat, lon)
        self.query_one("#location-error", Static).update("")
        self.active_panel = None
        self.refresh_panel()


def run(rain7_module, lat, lon):
    Rain7App(rain7_module, lat, lon).run(inline=True, inline_no_clear=True)
