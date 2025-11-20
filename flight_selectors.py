# flight_selectors.py
"""
Flight Selectors - CSS Selectors for Flight Table Scraping
"""

class FlightSelectors:
    # Airport URL
    AIRPORT_URL = "https://www.airportia.com/peru/las-palmas-airport/"

    # Date/Time Filter Controls (matching the HTML you pasted)
    DATE_SELECT_ID = "airport_arrivals_date_range_date"
    FROM_TIME_SELECT_ID = "airport_arrivals_date_range_from_time"
    TO_TIME_SELECT_ID = "airport_arrivals_date_range_to_time"
    GO_BUTTON_ID = "airport_arrivals_go"

    # Main container
    CONTAINER = "#airport-flights-container"

    # Table (arrivals)
    TABLE = "table.flightsTable.flightsTable--airportArrivals"
    TABLE_BODY = "table.flightsTable.flightsTable--airportArrivals tbody"

    # First flight anchor – used to confirm rows are loaded
    FIRST_FLIGHT_ANCHOR = (
        "table.flightsTable.flightsTable--airportArrivals "
        "tbody tr td.flightsTable-number a"
    )

    # "Show more flights" footer/button
    SHOW_MORE_FOOTER = "div.showMore-footer"
    SHOW_MORE_BUTTON = "div.showMore-footer div.showMore-button"

    # Row types
    STRIPE_ROW = "tr.flightsTable--stripe"
    PARENT_ROW = "tr.flightsTable-parentFlight"
    CHILD_ROW = "tr.flightsTable-childFlight"
    AD_ROW = "tr.flightsTable-adWrapper"  # EXCLUDE THIS

    # Data fields (within a row)
    FLIGHT_NUMBER_CELL = "td.flightsTable-number"
    FLIGHT_NUMBER = "td.flightsTable-number a"

    ORIGIN_CELL = "td:nth-child(2)"
    ORIGIN_CITY = "td:nth-child(2) span.hidden-xs"
    ORIGIN_LINK = "td:nth-child(2) a"

    AIRLINE_CELL = "td.flightsTable-airline"
    AIRLINE = "td.flightsTable-airline a"

    SCHEDULED_CELL = "td:nth-child(4)"
    ARRIVAL_CELL = "td.hidden-xs:nth-child(5)"

    STATUS_CELL = "td:nth-child(6)"
    STATUS = "td:nth-child(6) div.statusLabel"

    TRACK_CELL = "td.flightsTable-track"
    TRACK_LINK = "td.flightsTable-track span[data-lazy-link]"

    # Status classes
    STATUS_LANDED = "statusLabel--landed"
    STATUS_DELAYED = "statusLabel--delayed"
    STATUS_CANCELLED = "statusLabel--cancelled"

    # Code-share count
    CHILD_COUNT = "a.flightsTable-childrenCount"
