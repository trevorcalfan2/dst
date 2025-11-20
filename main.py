# main.py
"""
Flight Scraper - Main Execution File
Scrapes flight data from airport arrivals page and maintains a persistent
JSON board where 'final' flights (landed/cancelled) are not re-updated.
"""

from datetime import datetime, timedelta
import json
import time
from typing import Dict, List

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

from flight_selectors import FlightSelectors
from chrome_profile import ensure_wa_profile

# ============ CONFIGURATION ============

USE_CUSTOM_DATE_TIME = 0  # 0 = today full day, 1 = custom date/time

# Custom settings (only used if USE_CUSTOM_DATE_TIME = 1)
CUSTOM_DAYS_AGO = 0      # 0=today, 1=yesterday, 2=2 days ago, etc.
CUSTOM_FROM_HOUR = 0     # 0-23
CUSTOM_TO_HOUR = 23      # 0-23

# Scraping settings
SCRAPE_LIMIT = 200       # Number of flights to scrape (high to get almost all)
INCLUDE_CHILD_FLIGHTS = True  # Include code-share flights or not

# JSON file where we persist our "board"
JSON_PATH = "flights_state.json"
# =======================================


class FlightStore:
    """
    Persistent in-memory store for flights across multiple scrapes.

    - Keeps ALL flights (first seen + updates).
    - Marks flights with is_final=True when their status is "final"
      (e.g. Landed / Landed Late / Cancelled).
    - Once is_final=True, the flight is never overwritten again.
    """

    def __init__(self):
        # key -> flight dict
        self.flights: Dict[str, Dict] = {}

    def make_key(self, flight: Dict) -> str:
        """
        Build a stable key for the flight.

        Here we use:
            <flight_number>-<scheduled_time>-<origin_code>
        to distinguish same number at different times/origins.
        """
        num = flight.get("flight_number", "UNKNOWN")
        sched = flight.get("scheduled_time", "").strip()
        origin_code = flight.get("origin_code", "").strip()
        return f"{num}-{sched}-{origin_code}"

    def load_from_file(self, path: str):
        """Optional: load previous state from disk at startup."""
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            flights = data.get("flights", [])
            self.flights = {self.make_key(f): f for f in flights}
            print(f"📥 Loaded {len(self.flights)} flights from {path}")
        except FileNotFoundError:
            print(f"ℹ️ No existing JSON found at {path}, starting fresh.")
        except Exception as e:
            print(f"⚠️ Error loading JSON file: {e}")

    def update_from_scrape(self, scraped_flights: List[Dict], is_final_fn):
        """
        Merge new scrape results into global flights dict.

        Rules:
        - All flights are present in self.flights (board).
        - If an existing flight is already final (is_final=True),
          we ignore later updates for it.
        - Otherwise, we overwrite with newest data and update timestamps.
        """
        now = datetime.utcnow().isoformat()

        for f in scraped_flights:
            key = self.make_key(f)
            existing = self.flights.get(key)

            # If we already have this flight and it's final, skip updating it
            if existing and existing.get("is_final"):
                continue

            status = f.get("status", "")
            is_final = is_final_fn(status)

            # Tag metadata
            f["is_final"] = is_final
            f["last_seen_at"] = now

            self.flights[key] = f

    def to_json_dict(self) -> Dict:
        return {
            "total_flights": len(self.flights),
            "flights": list(self.flights.values()),
        }

    def save_to_file(self, path: str):
        data = self.to_json_dict()
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        print(f"💾 Store saved to {path} ({data['total_flights']} flights)")


class FlightScraper:
    def __init__(self, url: str):
        self.url = url
        self.driver = None
        self.flights: List[Dict] = []

        # Final statuses: if status contains any of these words, we treat it as final.
        self.FINAL_STATUS_KEYWORDS = ("landed", "cancelled")

    # ---------- STATUS HELPERS ----------

    def is_final_status(self, status: str) -> bool:
        """Return True if the status means the flight will not change anymore."""
        if not status:
            return False
        s = status.lower()
        return any(word in s for word in self.FINAL_STATUS_KEYWORDS)

    # ---------- DRIVER SETUP ----------

    def setup_driver(self):
        """Initialize Chrome WebDriver using the WA profile in ./profiles."""
        options = Options()
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
        )

        # Asegura que el perfil WA existe en ./profiles y devuelve su ruta
        profile_dir = ensure_wa_profile()
        options.add_argument(f"--user-data-dir={profile_dir}")
        print(f"🧩 Using WA Chrome profile at: {profile_dir}")

        # IMPORTANTE: ningún Chrome normal debe estar usando ese perfil al mismo tiempo
        self.driver = webdriver.Chrome(options=options)
        print("✅ Browser initialized with WA profile")

    # ---------- FILTER HANDLING ----------

    def select_date_days_ago(self, days_ago: int):
        """Select date: 0=today, 1=yesterday, etc."""
        target_date = datetime.now() - timedelta(days=days_ago)
        date_value = target_date.strftime("%Y%m%d")

        date_select_el = self.driver.find_element(By.ID, FlightSelectors.DATE_SELECT_ID)
        select_obj = Select(date_select_el)
        select_obj.select_by_value(date_value)

        print(f"✓ Date selected: {target_date.strftime('%a, %b %d')} ({date_value})")

    def select_time_range(self, from_hour: int, to_hour: int):
        """Select time range (0-23)"""
        from_time_el = self.driver.find_element(By.ID, FlightSelectors.FROM_TIME_SELECT_ID)
        to_time_el = self.driver.find_element(By.ID, FlightSelectors.TO_TIME_SELECT_ID)

        from_select = Select(from_time_el)
        to_select = Select(to_time_el)

        from_select.select_by_value(str(from_hour))
        to_select.select_by_value(str(to_hour))

        print(f"✓ Time range: {from_hour:02d}:00 - {to_hour:02d}:59")

    def click_go_button(self):
        """Click the GO button to apply filters"""
        go_button = self.driver.find_element(By.ID, FlightSelectors.GO_BUTTON_ID)
        go_button.click()
        print("✓ GO button clicked!")

    def expand_show_more_if_present(self, wait: WebDriverWait):
        """Wait for 'Show More Flights' footer and click it, if it exists"""
        try:
            wait.until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, FlightSelectors.SHOW_MORE_FOOTER)
                )
            )
            button = wait.until(
                EC.element_to_be_clickable(
                    (By.CSS_SELECTOR, FlightSelectors.SHOW_MORE_BUTTON)
                )
            )
            print("✓ 'Show More Flights' button found, clicking...")
            button.click()

            # Be generous: give time for extra rows to load
            time.sleep(3)
            print("✓ Extra flights loaded after 'Show More Flights'")
        except TimeoutException:
            print("ℹ️ No 'Show More Flights' footer/button found (or already expanded)")

    def apply_date_time_filters(
        self,
        use_custom: int,
        days_ago: int = 0,
        from_hour: int = 0,
        to_hour: int = 23,
    ):
        """
        1) Wait for filters
        2) Pick selectors for time/date
        3) Click GO
        4) Wait for table to reload
        5) Wait for 'Show More Flights' and click
        """
        wait = WebDriverWait(self.driver, 30)

        # 1) Wait for filter select to be present
        wait.until(
            EC.presence_of_element_located((By.ID, FlightSelectors.DATE_SELECT_ID))
        )

        # If there is already a table, we use it to detect staleness after GO.
        old_table = None
        try:
            old_table = self.driver.find_element(By.CSS_SELECTOR, FlightSelectors.TABLE)
        except Exception:
            pass

        # 2) Pick date/time (your config)
        if use_custom == 0:
            print("\n=== Using default: Today, full day ===")
            self.select_date_days_ago(0)
            self.select_time_range(0, 23)
        else:
            print(
                f"\n=== Using custom: {days_ago} days ago, "
                f"{from_hour:02d}:00-{to_hour:02d}:59 ==="
            )
            self.select_date_days_ago(days_ago)
            self.select_time_range(from_hour, to_hour)

        # Be gentle between selecting filters and pressing GO
        time.sleep(1.5)

        # 3) Click GO
        self.click_go_button()

        # 4) Wait for the old table to go stale (page reload / new results)
        if old_table is not None:
            try:
                wait.until(EC.staleness_of(old_table))
            except TimeoutException:
                print("⚠️ Old table did not become stale (maybe first load), continuing...")

        # Now wait for a new table + at least one flight row
        wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, FlightSelectors.TABLE))
        )
        wait.until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, FlightSelectors.FIRST_FLIGHT_ANCHOR)
            )
        )
        print("✅ New table and at least one flight row are visible after GO")

        # 5) Try to click "Show More Flights" once it's there
        self.expand_show_more_if_present(wait)

        # Small extra buffer before scraping
        time.sleep(2)

    # ---------- ROW / FLIGHT EXTRACTION ----------

    def extract_flight_data(self, row):
        """Extract all data from a single flight row (<tr>)"""
        try:
            tds = row.find_elements(By.TAG_NAME, "td")
            if not tds:
                return None  # header / weird row

            flight_data: Dict = {}

            # Flight number + detail URL
            try:
                flight_cell = tds[0]
                flight_link = flight_cell.find_element(By.TAG_NAME, "a")
                flight_data["flight_number"] = flight_link.text.strip()
                flight_data["flight_detail_url"] = flight_link.get_attribute("href")
            except Exception:
                return None  # if no flight number, ignore

            # Origin: city + code
            try:
                origin_cell = tds[1]
                try:
                    origin_city_el = origin_cell.find_element(
                        By.CSS_SELECTOR, "span.hidden-xs"
                    )
                    flight_data["origin_city"] = origin_city_el.text.strip()
                except Exception:
                    flight_data["origin_city"] = "N/A"

                origin_text = origin_cell.text.strip()
                parts = origin_text.split()
                flight_data["origin_code"] = parts[-1] if parts else "N/A"
            except Exception:
                flight_data["origin_city"] = "N/A"
                flight_data["origin_code"] = "N/A"

            # Airline
            try:
                airline_cell = tds[2]
                airline_link = airline_cell.find_element(By.TAG_NAME, "a")
                flight_data["airline"] = airline_link.text.strip()
            except Exception:
                flight_data["airline"] = "N/A"

            # Times
            flight_data["scheduled_time"] = tds[3].text.strip() if len(tds) > 3 else ""
            flight_data["arrival_time"] = tds[4].text.strip() if len(tds) > 4 else ""

            # Status
            try:
                status_cell = tds[5]
                status_div = status_cell.find_element(By.CSS_SELECTOR, "div.statusLabel")
                flight_data["status"] = status_div.text.strip()
                flight_data["status_class"] = status_div.get_attribute("class")
            except Exception:
                flight_data["status"] = "N/A"
                flight_data["status_class"] = "N/A"

            # Track URL
            try:
                track_cell = tds[6]
                track_span = track_cell.find_element(
                    By.CSS_SELECTOR, "span[data-lazy-link]"
                )
                relative_url = track_span.get_attribute("data-lazy-link")
                flight_data["track_url"] = (
                    f"https://www.airportia.com{relative_url}" if relative_url else None
                )
            except Exception:
                flight_data["track_url"] = None

            # Row type (parent / child / normal)
            row_class = row.get_attribute("class") or ""
            if "flightsTable-parentFlight" in row_class:
                flight_data["row_type"] = "parent"
            elif "flightsTable-childFlight" in row_class:
                flight_data["row_type"] = "child"
            else:
                flight_data["row_type"] = "normal"

            return flight_data

        except Exception as e:
            print(f"⚠️  Error extracting row: {e}")
            return None

    def scrape_flights(
        self,
        limit: int = 200,
        include_child_flights: bool = True,
    ) -> List[Dict]:
        """
        Scrape a fresh snapshot from the page (all flights that match filters).
        No "final" filtering here; that is handled by FlightStore.
        """
        print("\n🚀 Starting scraper (snapshot)...")
        print(f"📊 Limit: {limit} flights")
        print("=" * 100)

        self.flights = []
        try:
            wait = WebDriverWait(self.driver, 30)
            wait.until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, FlightSelectors.FIRST_FLIGHT_ANCHOR)
                )
            )

            table_body = self.driver.find_element(
                By.CSS_SELECTOR, FlightSelectors.TABLE_BODY
            )
            all_rows = table_body.find_elements(By.TAG_NAME, "tr")

            print(f"📋 Found {len(all_rows)} raw <tr> rows in tbody\n")

            count = 0

            for row in all_rows:
                if count >= limit:
                    break

                row_class = row.get_attribute("class") or ""

                # Skip header
                if row.find_elements(By.TAG_NAME, "th"):
                    continue

                # Skip ads
                if "flightsTable-adWrapper" in row_class:
                    continue

                # Skip child flights if not requested
                if not include_child_flights and "flightsTable-childFlight" in row_class:
                    continue

                flight = self.extract_flight_data(row)
                if not flight:
                    continue

                self.flights.append(flight)
                count += 1

            print("=" * 100)
            print(f"✅ Scraped {len(self.flights)} flights (snapshot).")
            print("=" * 100)
            return self.flights

        except Exception as e:
            print(f"❌ Error while scraping table: {e}")
            return []

    def close(self):
        """Close browser"""
        if self.driver:
            self.driver.quit()
            print("\n👋 Browser closed")


# ---------- HIGH LEVEL FLOW (for an endpoint / loop) ----------

store = FlightStore()
scraper = FlightScraper(FlightSelectors.AIRPORT_URL)


def init_once():
    """
    First run:
    - Setup driver, open page
    - Load previous JSON if exists
    - Apply filters once (today full day or custom)
    - Scrape snapshot
    - Fill store (all flights)
    """
    scraper.setup_driver()
    scraper.driver.get(FlightSelectors.AIRPORT_URL)
    time.sleep(3)

    store.load_from_file(JSON_PATH)

    scraper.apply_date_time_filters(
        use_custom=USE_CUSTOM_DATE_TIME,
        days_ago=CUSTOM_DAYS_AGO,
        from_hour=CUSTOM_FROM_HOUR,
        to_hour=CUSTOM_TO_HOUR,
    )

    flights = scraper.scrape_flights(
        limit=SCRAPE_LIMIT,
        include_child_flights=INCLUDE_CHILD_FLIGHTS,
    )
    store.update_from_scrape(flights, scraper.is_final_status)
    store.save_to_file(JSON_PATH)


def update_and_get_json() -> Dict:
    """
    Subsequent calls (think: your endpoint / cron):

    - Re-apply filters (date/time) again.
    - Scrape snapshot
    - Merge into store (non-final flights updated, final flights frozen)
    - Save JSON
    - Return JSON dict
    """
    print("\n🔁 Updating board from fresh snapshot...")

    scraper.apply_date_time_filters(
        use_custom=USE_CUSTOM_DATE_TIME,
        days_ago=CUSTOM_DAYS_AGO,
        from_hour=CUSTOM_FROM_HOUR,
        to_hour=CUSTOM_TO_HOUR,
    )

    flights = scraper.scrape_flights(
        limit=SCRAPE_LIMIT,
        include_child_flights=INCLUDE_CHILD_FLIGHTS,
    )

    store.update_from_scrape(flights, scraper.is_final_status)
    store.save_to_file(JSON_PATH)

    return store.to_json_dict()


def main():
    try:
        # First run
        init_once()

        # Demo: update the board a few times
        for i in range(100):
            print(f"\n=== Update cycle {i+1} ===")
            data = update_and_get_json()
            print(f"Total flights in board: {data['total_flights']}")
            print("Sleeping before next cycle...\n")
            time.sleep(60)  # ajusta este intervalo como quieras (segundos)

    except KeyboardInterrupt:
        print("\n⚠️  Interrupted by user")
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        scraper.close()


if __name__ == "__main__":
    main()
