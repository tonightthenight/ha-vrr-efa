"""Constants for the VRR EFA integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "vrr_efa"

BASE_URL: Final = "https://openservice.vrr.de/openservice"
API_VERSION: Final = "11.0.6.72"
TIMEZONE: Final = "Europe/Berlin"

ATTRIBUTION: Final = (
    "Fahrplanauskünfte werden durch den Verkehrsverbund Rhein-Ruhr (VRR) "
    "zur Verfügung gestellt. Alle Angaben ohne Gewähr."
)

# Config entry types
CONF_ENTRY_TYPE: Final = "entry_type"
ENTRY_TYPE_DEPARTURES: Final = "departures"
ENTRY_TYPE_CONNECTION: Final = "connection"

# Config keys
CONF_STOP_ID: Final = "stop_id"
CONF_STOP_NAME: Final = "stop_name"
CONF_ORIGIN_ID: Final = "origin_id"
CONF_ORIGIN_NAME: Final = "origin_name"
CONF_DESTINATION_ID: Final = "destination_id"
CONF_DESTINATION_NAME: Final = "destination_name"
CONF_SEARCH: Final = "search"
CONF_SELECTION: Final = "selection"

# Option keys
CONF_LIMIT: Final = "limit"
CONF_LINES: Final = "lines"
CONF_PRODUCTS: Final = "products"
CONF_OFFSET: Final = "offset"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_MAX_CHANGES: Final = "max_changes"
CONF_WALK_TIME: Final = "walk_time"

DEFAULT_LIMIT_DEPARTURES: Final = 10
DEFAULT_LIMIT_CONNECTIONS: Final = 3
DEFAULT_OFFSET: Final = 0
DEFAULT_SCAN_DEPARTURES: Final = 120
DEFAULT_SCAN_CONNECTION: Final = 300
MIN_SCAN_INTERVAL: Final = 60
DEFAULT_MAX_CHANGES: Final = 9
MAX_WALK_TIME: Final = 60

# Lovelace card shipped with the integration.
CARD_URL: Final = "/vrr_efa/vrr-efa-card.js"
CARD_FILE: Final = "frontend/vrr-efa-card.js"

REQUEST_TIMEOUT: Final = timedelta(seconds=20)

# EFA product classes, grouped into user-selectable transport types.
PRODUCT_GROUPS: Final[dict[str, tuple[int, ...]]] = {
    "train": (0, 13, 14, 15, 16),  # Zug, Regionalzug, Fernverkehr (IC/ICE)
    "suburban": (1,),  # S-Bahn
    "subway": (2, 3),  # U-Bahn, Stadtbahn
    "tram": (4,),  # Straßenbahn
    "bus": (5, 6, 7, 10, 11, 17, 19),  # Bus, Schnellbus, AST, SEV, Bürgerbus
    "other": (8, 9, 12, 18),  # Seilbahn, Schiff, Sonstige
}
ALL_PRODUCTS: Final = list(PRODUCT_GROUPS)
FOOTPATH_CLASSES: Final = (97, 98, 99, 100, 107)
