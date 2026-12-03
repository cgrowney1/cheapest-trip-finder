"""Cheapest Trip Finder: a Drafter website that shows the cheapest live flights for a trip.

The first page is the trip form, so visitors can search right away (no sign-up or key needed).
A "How this site works" page explains every step and lists the cities that can be typed by name.
The user types where they are flying from and to (a city name like Philadelphia, or a
3-letter airport code like PHL), where they are staying (it can be a different place than the
airport, like flying into Denver but staying in Breckenridge), picks their dates from
calendars, and makes a few choices. The site shows live flight prices from the Ignav flight
API. The trip total page then links to a live Booking.com search for the place to stay, with
the place and dates already filled in.
Flights are live. The places to stay shown on the results and trip total pages are made-up
EXAMPLES, not real hotels or real prices.

Advanced techniques used (not covered in class, so documented here):
- sorted(items, key=helper) sorts a list by whatever number the helper function returns.
  sorted(a_dictionary) gives the dictionary's keys in order.
- try / except catches an error so the site can keep working instead of crashing. It is used
  around the live flight lookup, because that can fail (no internet, wrong key, and so on).
- "import requests" is written inside a function (instead of at the top of the file) so that the
  site still starts if requests is missing. The requests library sends the question to Ignav
  over the internet (requests.post) and gives back its answer (response.json()).
- dict.get(key, default) reads a value from a dictionary and gives the default if it is missing.
  Ignav's answer is JSON, which Python turns into dictionaries and lists.
- "value or default" gives back value, unless value is missing (None), empty ("", [], {}), or 0;
  then it gives back default. For example, itinerary.get("outbound") or {} gives an empty
  dictionary when Ignav sent no outbound part, and segment.get("duration_minutes") or 0 gives 0.
- "if value:" (with no comparison) treats None, "", 0, and empty lists or dictionaries as False
  and anything else as True. For example, "if carrier:" means "if Ignav gave a carrier name".
- list[:10] (slicing) keeps only the first 10 items of a list.
- letter.isalnum() is True when a letter is a letter (accented ones too, like the u with dots
  in Zurich) or a digit. text.endswith("+") checks the last character, and text.rstrip("+")
  removes + signs from the end. They turn a place name into link-safe text, like
  "Breckenridge, CO" into Breckenridge+CO. (No %XX codes are used, because Drafter does not
  accept a web address with a % sign in it.)
- Link(text, web_address, external=True, target="_blank") is a Drafter link to another
  website. external=True tells Drafter the address is outside this site (it cannot always
  tell by itself, for example with a long Booking.com address). target="_blank" opens that
  website in a new browser tab, so the visitor does not lose this site. It is used for the
  Booking.com hotel search.
- Styling: set_website_style("pico") picks one of Drafter's ready-made themes for the whole
  site. A few parts also get Drafter "style_" keywords, like style_background_color="...",
  which change one CSS property of one component (for example the box around the cheapest
  flight). bold(...) makes text bold.
- hide_debug_information() is a Drafter function that hides the box Drafter can show at the
  bottom of each page with the State in it. It is called inside try / except so that nothing
  breaks if a version of Drafter does not have it. This keeps the page tidy for visitors.
- A Cloudflare Worker (a tiny program on Cloudflare's servers, written in JavaScript, not in this
  file) sits between this site and Ignav, because a web browser will not let this page call
  Ignav directly. The Worker also adds the site's Ignav API key, which is saved as a secret in
  Cloudflare. The key is never in this file, so it stays private even though the code is public.
"""
from dataclasses import dataclass
from drafter import *
from bakery import assert_equal

# Keep the call that came with your project template if it looks different from this one.
set_site_information(
    author="Connor Growney",
    description="Enter a trip and see the cheapest live flights, then search for a place to stay.",
    sources=[Link("Drafter documentation", "https://drafter-edu.github.io/drafter/"),
             Link("Ignav flight API documentation", "https://ignav.com/docs"),
             Link("Claude AI (conversation uploaded to the repository)",
                  "https://github.com/cgrowney1/cheapest-trip-finder/blob/main/"
                  "claude-conversation.md.pdf")],
    planning=Link("planning.pdf", "https://cgrowney1.github.io/cheapest-trip-finder/planning.pdf"),
    links=["https://github.com/cgrowney1/cheapest-trip-finder"],
)
set_website_style("pico")

try:
    hide_debug_information()
except Exception:
    pass

# Global constants (they never change while the site runs).
# The site sends its flight questions to this Cloudflare Worker, which adds the site's secret
# Ignav key and passes them on to Ignav.
WORKER_URL = "https://withered-wood-9da2.connorgrowney1.workers.dev"
FLIGHTS_URL = WORKER_URL + "/api/fares"
BOOKING_SEARCH_URL = "https://www.booking.com/searchresults.html"
MAX_FLIGHTS_SHOWN = 10
# Symbols that are kept as they are in a web link (letters and digits are always kept).
LINK_SYMBOLS_KEPT = "-_.~"
DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
ONE_WAY_NOTE = " (one way: 1 night shown)"
SORT_CHEAPEST = "cheapest first"
SORT_FASTEST = "fastest first"
SORT_CHOICES = [SORT_CHEAPEST, SORT_FASTEST]
# Cities a visitor can type by name, with their main airport code.
AIRPORT_CITIES = {
    "ATL": "Atlanta", "AUS": "Austin", "BNA": "Nashville", "BOS": "Boston",
    "BWI": "Baltimore", "CDG": "Paris", "CLT": "Charlotte", "CUN": "Cancun",
    "DCA": "Washington DC", "DEN": "Denver", "DFW": "Dallas", "DTW": "Detroit",
    "DUB": "Dublin", "EWR": "Newark", "FCO": "Rome", "HNL": "Honolulu",
    "JFK": "New York", "LAS": "Las Vegas", "LAX": "Los Angeles", "LHR": "London",
    "MCO": "Orlando", "MIA": "Miami", "MSP": "Minneapolis", "ORD": "Chicago",
    "PHL": "Philadelphia", "PHX": "Phoenix", "PIT": "Pittsburgh", "SAN": "San Diego",
    "SEA": "Seattle", "SFO": "San Francisco", "SLC": "Salt Lake City", "TPA": "Tampa",
}
# Colors for the two kinds of boxes: dark text on a light background so they stay readable.
NOTICE_TEXT_COLOR = "darkred"
NOTICE_BACKGROUND = "mistyrose"
HIGHLIGHT_TEXT_COLOR = "black"
HIGHLIGHT_BACKGROUND = "aliceblue"


@dataclass
class Flight:
    """One flight option found by a search."""
    price: float
    currency: str
    airline: str
    duration_minutes: int
    stops: int
    depart_time: str
    arrive_time: str


@dataclass
class ExampleStay:
    """One EXAMPLE place to stay. These are made-up examples, not real hotels or live prices."""
    name: str
    price_per_night: int
    rating: float


@dataclass
class FlightSearch:
    """What a flight lookup found: the flights, a message, and how it went.

    status is "ok" (the lookup worked) or "failed" (the lookup did not work).
    The message explains a problem and is "" when status is "ok".
    """
    flights: list[Flight]
    message: str
    status: str


@dataclass
class State:
    """Everything the site remembers between pages."""
    origin: str
    destination: str
    stay_location: str
    depart_date: str
    return_date: str
    nonstop_only: bool
    sort_by: str
    flights: list[Flight]
    error_message: str


# ---------------------------------------------------------------------------
# Helpers for checking the form
# ---------------------------------------------------------------------------

def is_leap_year(year: int) -> bool:
    """Return True if the given year is a leap year."""
    return (year % 4 == 0 and year % 100 != 0) or year % 400 == 0


def days_in_month(year: int, month: int) -> int:
    """Return how many days are in the given month (1 to 12) of the given year."""
    if month == 2 and is_leap_year(year):
        return 29
    return DAYS_IN_MONTH[month - 1]


def is_valid_date(text: str) -> bool:
    """Return True if text is a real date written like 2026-12-20 (how the calendar sends it)."""
    parts = text.split("-")
    if len(parts) != 3:
        return False
    for part in parts:
        if not part.isdigit():
            return False
    if len(parts[0]) != 4 or len(parts[1]) != 2 or len(parts[2]) != 2:
        return False
    year = int(parts[0])
    month = int(parts[1])
    day = int(parts[2])
    if month < 1 or month > 12:
        return False
    return day >= 1 and day <= days_in_month(year, month)


def date_to_day_number(text: str) -> int:
    """Turn a valid date like 2026-12-20 into a day count so two dates can be compared."""
    parts = text.split("-")
    year = int(parts[0])
    month = int(parts[1])
    day = int(parts[2])
    earlier_years = year - 1
    total = earlier_years * 365 + earlier_years // 4 - earlier_years // 100 + earlier_years // 400
    for earlier_month in range(1, month):
        total += days_in_month(year, earlier_month)
    return total + day


def pretty_date(text: str) -> str:
    """Turn a valid date like 2026-12-20 into Dec 20, 2026 (other text is returned unchanged)."""
    if not is_valid_date(text):
        return text
    parts = text.split("-")
    return MONTH_NAMES[int(parts[1]) - 1] + " " + str(int(parts[2])) + ", " + parts[0]


def count_nights(depart_date: str, return_date: str) -> int:
    """Return the nights between two valid dates, or 0 when there is no return date."""
    if return_date == "":
        return 0
    return date_to_day_number(return_date) - date_to_day_number(depart_date)


def is_valid_airport(code: str) -> bool:
    """Return True if code is exactly 3 letters, like PHL."""
    return len(code) == 3 and code.isalpha()


def city_to_code(text: str) -> str:
    """Return the airport code for a city name we know (any capitals), or "" if we do not."""
    wanted = text.strip().lower()
    for code in AIRPORT_CITIES:
        if AIRPORT_CITIES[code].lower() == wanted:
            return code
    return ""


def to_airport_code(text: str) -> str:
    """Turn what the visitor typed (a city like Philadelphia, or a code like phl) into an
    airport code. Text that is neither is returned trimmed, so the form can show it again."""
    cleaned = text.strip()
    code = city_to_code(cleaned)
    if code != "":
        return code
    if is_valid_airport(cleaned):
        return cleaned.upper()
    return cleaned


def describe_airport(code: str) -> str:
    """Return a code with its city, like Philadelphia (PHL), or just the code if it is unknown."""
    if code in AIRPORT_CITIES:
        return AIRPORT_CITIES[code] + " (" + code + ")"
    return code


def check_input(origin: str, destination: str, depart_date: str, return_date: str) -> str:
    """Return a message describing the first problem with the form, or "" if it is fine."""
    if not is_valid_airport(origin):
        return ("We could not find the airport you are flying from. Type a city like "
                "Philadelphia, or a 3-letter airport code like PHL.")
    if not is_valid_airport(destination):
        return ("We could not find the airport you are flying to. Type a city like "
                "Denver, or a 3-letter airport code like DEN.")
    if origin == destination:
        return "You are flying from and to the same airport. Please pick two different places."
    if not is_valid_date(depart_date):
        return "Please pick a departure date from the calendar."
    if return_date != "" and not is_valid_date(return_date):
        return "Please pick a return date from the calendar, or leave it blank for a one-way trip."
    if return_date != "" and date_to_day_number(return_date) < date_to_day_number(depart_date):
        return "Your return date is before your departure date. Please pick a later return date."
    return ""


def is_checked(value: object) -> bool:
    """Return True if a CheckBox value means checked (it may arrive as True or as "True")."""
    return str(value).lower() == "true"


# ---------------------------------------------------------------------------
# Places to stay: a live Booking.com search with the place and dates filled in
# ---------------------------------------------------------------------------

def stay_place(stay_location: str, destination: str) -> str:
    """Return where to look for a place to stay: the typed place, or the arrival airport."""
    if stay_location != "":
        return stay_location
    return destination + " airport"


def make_example_stays(place: str) -> list[ExampleStay]:
    """Return made-up EXAMPLE stays near a place, so the page has something to show.

    These are not real hotels and not live prices.
    """
    return [ExampleStay("Budget Inn near " + place, 79, 3.8),
            ExampleStay("Hostel near " + place, 45, 4.0),
            ExampleStay("Hotel near " + place, 129, 4.3),
            ExampleStay("Resort near " + place, 219, 4.6)]


def encode_for_link(text: str) -> str:
    """Make text safe to put in a web link: letters (accented ones too), digits, and - _ . ~
    stay, and spaces and other symbols become + (never two in a row, never at the ends)."""
    encoded = ""
    for letter in text.strip():
        if letter.isalnum() or letter in LINK_SYMBOLS_KEPT:
            encoded += letter
        elif encoded != "" and not encoded.endswith("+"):
            encoded += "+"
    return encoded.rstrip("+")


def booking_link(place: str, check_in: str, check_out: str) -> str:
    """Return a Booking.com search link for a place, with the dates filled in if there are any."""
    link = BOOKING_SEARCH_URL + "?ss=" + encode_for_link(place)
    if check_out != "":
        link += "&checkin=" + check_in + "&checkout=" + check_out
    return link + "&group_adults=1&no_rooms=1&order=price"


# ---------------------------------------------------------------------------
# Live flights from the Ignav API
# ---------------------------------------------------------------------------

def clock_from_timestamp(text: str) -> str:
    """Turn a time like 2026-12-20T08:05:00 into 08:05 (other text is returned unchanged)."""
    if "T" in text and len(text) >= 16:
        return text[11:16]
    return text


def leg_airline(leg: dict) -> str:
    """Return the airline name of a flight leg from Ignav's answer."""
    carrier = leg.get("carrier")
    if carrier:
        return carrier
    segments = leg.get("segments", [])
    if len(segments) > 0 and segments[0].get("operating_carrier_name"):
        return segments[0]["operating_carrier_name"]
    return "Unknown airline"


def leg_minutes(leg: dict) -> int:
    """Return the travel time of a leg, adding up its parts if Ignav gave no total."""
    total = leg.get("duration_minutes")
    if total:
        return int(total)
    minutes = 0
    for segment in leg.get("segments", []):
        minutes += int(segment.get("duration_minutes") or 0)
    return minutes


def flight_from_itinerary(itinerary: dict) -> Flight:
    """Turn one itinerary from Ignav's answer into a Flight (it must have at least 1 segment)."""
    outbound = itinerary["outbound"]
    segments = outbound["segments"]
    price = itinerary["price"]
    return Flight(float(price["amount"]), price.get("currency", "USD"), leg_airline(outbound),
                  leg_minutes(outbound), len(segments) - 1,
                  clock_from_timestamp(segments[0].get("departure_time_local", "")),
                  clock_from_timestamp(segments[-1].get("arrival_time_local", "")))


def parse_itineraries(itineraries: list[dict]) -> list[Flight]:
    """Turn Ignav's list of itineraries into Flights, skipping any with no flight parts."""
    flights = []
    for itinerary in itineraries:
        outbound = itinerary.get("outbound") or {}
        if len(outbound.get("segments", [])) > 0:
            flights.append(flight_from_itinerary(itinerary))
    return flights


def request_live_flights(origin: str, destination: str, depart_date: str, return_date: str,
                         nonstop_only: bool) -> FlightSearch:
    """Ask Ignav (through the Worker, which adds the key) for real flight prices and describe
    how it went.

    Not unit tested: it needs the internet.
    """
    import requests
    body = {"origin": origin, "destination": destination, "departure_date": depart_date}
    endpoint = FLIGHTS_URL + "/one-way"
    if return_date != "":
        body["return_date"] = return_date
        endpoint = FLIGHTS_URL + "/round-trip"
    if nonstop_only:
        body["max_stops"] = 0
    response = requests.post(endpoint, json=body, timeout=30)
    if response.status_code == 401 or response.status_code == 403:
        return FlightSearch([], "The flight service is not set up right now. Please try again "
                            "later.", "failed")
    if response.status_code != 200:
        return FlightSearch([], "The flight service is busy right now (error "
                            + str(response.status_code) + "). Please try again in a moment.",
                            "failed")
    return FlightSearch(parse_itineraries(response.json().get("itineraries", [])), "", "ok")


def find_flights(origin: str, destination: str, depart_date: str, return_date: str,
                 nonstop_only: bool) -> FlightSearch:
    """Get live flights. If the lookup fails, say so politely (there are never made-up flights).

    Not unit tested: it needs the internet.
    """
    try:
        return request_live_flights(origin, destination, depart_date, return_date, nonstop_only)
    except Exception:
        return FlightSearch([], "We could not reach the flight service. Check your internet "
                            "connection and try again.", "failed")


# ---------------------------------------------------------------------------
# Helpers for sorting, filtering, and showing results
# ---------------------------------------------------------------------------

def flight_price(flight: Flight) -> float:
    """Return a flight's price (used to sort flights)."""
    return flight.price


def flight_duration(flight: Flight) -> int:
    """Return a flight's travel time in minutes (used to sort flights)."""
    return flight.duration_minutes


def stay_price(stay: ExampleStay) -> int:
    """Return an example stay's price per night (used to sort stays)."""
    return stay.price_per_night


def only_nonstop(flights: list[Flight]) -> list[Flight]:
    """Return only the flights with no stops."""
    nonstop = []
    for flight in flights:
        if flight.stops == 0:
            nonstop.append(flight)
    return nonstop


def sort_flights(flights: list[Flight], sort_by: str) -> list[Flight]:
    """Return the flights fastest first, or (for anything else) cheapest first."""
    if sort_by == SORT_FASTEST:
        return sorted(flights, key=flight_duration)
    return sorted(flights, key=flight_price)


def find_cheapest_flight(flights: list[Flight]) -> Flight:
    """Return the cheapest flight in a list that has at least one flight."""
    cheapest = flights[0]
    for flight in flights:
        if flight.price < cheapest.price:
            cheapest = flight
    return cheapest


def format_money(amount: float) -> str:
    """Show an amount in whole dollars, like $215."""
    return "$" + str(int(round(amount)))


def describe_stops(stops: int) -> str:
    """Return Nonstop, 1 stop, or 2 stops."""
    if stops == 0:
        return "Nonstop"
    if stops == 1:
        return "1 stop"
    return str(stops) + " stops"


def describe_duration(minutes: int) -> str:
    """Turn minutes into text like 5h 30m."""
    return str(minutes // 60) + "h " + str(minutes % 60) + "m"


def stay_nights(state: State) -> int:
    """Return how many nights to price for the stay (at least 1)."""
    nights = count_nights(state.depart_date, state.return_date)
    if nights < 1:
        return 1
    return nights


def one_way_note(state: State) -> str:
    """Return a note saying 1 night is shown for a one way trip, or "" for a round trip."""
    if state.return_date == "":
        return ONE_WAY_NOTE
    return ""


def cheapest_stay(stays: list[ExampleStay]) -> ExampleStay:
    """Return the stay with the lowest price per night."""
    cheapest = stays[0]
    for stay in stays:
        if stay.price_per_night < cheapest.price_per_night:
            cheapest = stay
    return cheapest


def trip_type(state: State) -> str:
    """Return "round trip" or "one way" for the saved search."""
    if state.return_date == "":
        return "one way"
    return "round trip"


def trip_summary(state: State) -> str:
    """Return the trip type and dates in words, like Round trip, Dec 20, 2026 to Dec 27, 2026."""
    if state.return_date == "":
        return "One way, leaving " + pretty_date(state.depart_date)
    return ("Round trip, " + pretty_date(state.depart_date) + " to "
            + pretty_date(state.return_date))


def route_title(state: State) -> str:
    """Return the trip's airports in words, like Philadelphia (PHL) to Denver (DEN)."""
    return describe_airport(state.origin) + " to " + describe_airport(state.destination)


def flight_rows(flights: list[Flight]) -> list[list]:
    """Return one table row per flight: the price, the flight in words, and a button.

    Only 3 columns, so the table still fits on a phone screen.
    """
    rows = []
    for position in range(len(flights)):
        flight = flights[position]
        rows.append([format_money(flight.price),
                     flight.airline + ", " + describe_stops(flight.stops) + ", "
                     + describe_duration(flight.duration_minutes),
                     Button("See times", flight_details, [Argument("flight_number", position)])])
    return rows


def airport_rows() -> list[list[str]]:
    """Return one table row per city that can be typed by name: the city and its airport code."""
    rows = []
    for code in sorted(AIRPORT_CITIES):
        rows.append([AIRPORT_CITIES[code], code])
    return rows


def notice(message: str) -> Div:
    """Return a message in a red box, used to tell the visitor what to fix."""
    return Div(bold(message), style_color=NOTICE_TEXT_COLOR,
               style_background_color=NOTICE_BACKGROUND, style_border="1px solid crimson",
               style_border_radius="8px", style_padding="12px", style_margin_bottom="16px")


def highlight(content: PageContent) -> Div:
    """Return content in a light blue box, used for the most important answer on a page."""
    return Div(content, style_color=HIGHLIGHT_TEXT_COLOR,
               style_background_color=HIGHLIGHT_BACKGROUND, style_border="1px solid steelblue",
               style_border_radius="8px", style_padding="12px", style_margin_bottom="16px")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@route
def index(state: State) -> Page:
    """Show the trip form, filled in with the user's last search and any problem to fix."""
    content = [
        Header("Cheapest Trip Finder", 1),
        "Find the cheapest flight for your trip and see what a place to stay could cost. "
        "Fill in your trip, then click Find cheapest flights.",
        LineBreak(),
    ]
    if state.error_message != "":
        content.append(notice(state.error_message))
        state.error_message = ""
    content.extend([
        "Flying from (a city like Philadelphia, or an airport code like PHL):",
        TextBox("origin", state.origin),
        "Flying to (a city like Denver, or an airport code like DEN):",
        TextBox("destination", state.destination),
        "Where will you stay? (optional, like Breckenridge, CO. Leave blank to stay near "
        "the airport you land at):",
        TextBox("stay_location", state.stay_location),
        "Departure date:",
        DateInput("depart_date", state.depart_date),
        "Return date (leave blank for a one-way trip):",
        DateInput("return_date", state.return_date),
        CheckBox("nonstop_only", state.nonstop_only),
        "Nonstop flights only",
        LineBreak(),
        "Show flights:",
        SelectBox("sort_by", SORT_CHOICES, state.sort_by),
        Button("Find cheapest flights", search_trip),
        LineBreak(),
        Link("How does this site work?", how_it_works),
    ])
    return Page(state, content)


@route
def how_it_works(state: State) -> Page:
    """Explain how to use the site, step by step, and list the cities that can be typed."""
    return Page(state, [
        Header("How Cheapest Trip Finder works", 1),
        NumberedList([
            "Type where you are flying from and to. You can type a city, like Philadelphia, "
            "or a 3-letter airport code, like PHL.",
            "Pick your dates from the calendars. Leave the return date blank for a "
            "one-way trip.",
            "Click Find cheapest flights. The cheapest flight is shown first in a blue box, "
            "then up to 10 flights.",
            "Click See times on any flight to see when it leaves and when it lands.",
            "Click See my trip total to add the cheapest flight and a place to stay "
            "together, then open real hotel prices on Booking.com.",
        ]),
        Header("Cities you can type by name", 2),
        "Every airport has a 3-letter code. You can type any of these cities instead of "
        "its code. For other airports, type the code (search the web for the city's name "
        "and \"airport code\").",
        Table(airport_rows(), header=["City", "Airport code"]),
        Button("Back to the main page", index),
    ])


@route
def search_trip(state: State, origin: str, destination: str, stay_location: str,
                depart_date: str, return_date: str, nonstop_only: bool, sort_by: str) -> Page:
    """Check the form, find live flights, save them in the state, and show the results.

    If something needs fixing, the form is shown again with a message and the typed answers.
    """
    state.origin = to_airport_code(origin)
    state.destination = to_airport_code(destination)
    state.stay_location = stay_location.strip()
    state.depart_date = depart_date.strip()
    state.return_date = return_date.strip()
    state.nonstop_only = is_checked(nonstop_only)
    state.sort_by = sort_by
    state.flights = []
    problem = check_input(state.origin, state.destination, state.depart_date, state.return_date)
    if problem != "":
        state.error_message = problem
        return index(state)
    search = find_flights(state.origin, state.destination, state.depart_date, state.return_date,
                          state.nonstop_only)
    if search.status == "failed":
        state.error_message = search.message
        return index(state)
    flights = search.flights
    if state.nonstop_only:
        flights = only_nonstop(flights)
    state.flights = sort_flights(flights, state.sort_by)[:MAX_FLIGHTS_SHOWN]
    if len(state.flights) == 0:
        state.error_message = ("No flights were found for that trip. Try other dates, or "
                               "turn off Nonstop flights only.")
        return index(state)
    state.error_message = ""
    return results(state)


@route
def results(state: State) -> Page:
    """Show the cheapest flight, a table of flights, and places to stay."""
    if len(state.flights) == 0:
        return no_results_page(state)
    cheapest_flight = find_cheapest_flight(state.flights)
    content = [
        Header(route_title(state), 1),
        trip_summary(state) + ". Live prices from Ignav, for 1 adult.",
        highlight(bold("Cheapest flight: " + format_money(cheapest_flight.price) + " on "
                       + cheapest_flight.airline + ", "
                       + describe_stops(cheapest_flight.stops))),
        Header("Flights, " + state.sort_by, 2),
        Table(flight_rows(state.flights),
              header=["Price", "Flight", "Times"]),
    ]
    place = stay_place(state.stay_location, state.destination)
    nights = stay_nights(state)
    content.append(Header("Places to stay near " + place, 2))
    for stay in sorted(make_example_stays(place), key=stay_price):
        content.append(stay.name + " - $" + str(stay.price_per_night) + "/night - about $"
                       + str(stay.price_per_night * nights) + " for " + str(nights)
                       + " night(s)" + one_way_note(state) + " - rating " + str(stay.rating))
        content.append(LineBreak())
    content.append(LineBreak())
    content.append(Button("See my trip total", trip_total))
    content.append(Button("Start a new search", index))
    return Page(state, content)


@route
def flight_details(state: State, flight_number: int) -> Page:
    """Show when one flight from the list leaves and lands (flight_number is its place)."""
    position = int(flight_number)
    if position < 0 or position >= len(state.flights):
        state.error_message = "That flight could not be found. Please pick one from the list."
        return error_page(state)
    flight = state.flights[position]
    content = [
        Header("Your " + flight.airline + " flight", 1),
        "Price: " + format_money(flight.price) + " " + flight.currency + " for the "
        + trip_type(state) + ", for 1 adult",
        LineBreak(),
        "Stops: " + describe_stops(flight.stops),
        LineBreak(),
        "Travel time: " + describe_duration(flight.duration_minutes),
        LineBreak(),
        "Leaves " + describe_airport(state.origin) + " at " + flight.depart_time + " on "
        + pretty_date(state.depart_date),
        LineBreak(),
        "Lands in " + describe_airport(state.destination) + " at " + flight.arrive_time,
        LineBreak(),
    ]
    if state.return_date != "":
        content.append("These times are for the flight there. The flight home is included "
                       "in the price.")
        content.append(LineBreak())
    content.append(Button("Back to all flights", results))
    content.append(Button("Start a new search", index))
    return Page(state, content)


@route
def trip_total(state: State) -> Page:
    """Show the cheapest flight plus the cheapest stay, added up into a trip total."""
    if len(state.flights) == 0:
        return no_results_page(state)
    place = stay_place(state.stay_location, state.destination)
    nights = stay_nights(state)
    flight = find_cheapest_flight(state.flights)
    stay = cheapest_stay(make_example_stays(place))
    stay_total = stay.price_per_night * nights
    return Page(state, [
        Header("Your trip total", 1),
        route_title(state) + ", staying near " + place + ". " + trip_summary(state) + ".",
        LineBreak(),
        "Cheapest flight: " + format_money(flight.price) + " on " + flight.airline,
        LineBreak(),
        "Cheapest place to stay: " + stay.name + ", $" + str(stay.price_per_night) + "/night x "
        + str(nights) + " night(s) = $" + str(stay_total) + one_way_note(state),
        highlight(Header("Total: " + format_money(flight.price + stay_total), 2)),
        "See real hotel prices for your dates: ",
        Link("Search hotels near " + place + " on Booking.com",
             booking_link(place, state.depart_date, state.return_date),
             external=True, target="_blank"),
        " (opens in a new tab)",
        LineBreak(),
        LineBreak(),
        Button("Back to all flights", results),
        Button("Start a new search", index),
    ])


@route
def no_results_page(state: State) -> Page:
    """Explain that there are no flights yet, and offer a way to search."""
    return Page(state, [
        Header("No flights yet", 1),
        "You have not searched for a trip yet. Fill in your trip to see flights.",
        LineBreak(),
        Button("Plan a trip", index),
    ])


@route
def error_page(state: State) -> Page:
    """Show what went wrong and buttons to get back."""
    return Page(state, [
        Header("Something went wrong", 1),
        notice(state.error_message),
        Button("Back to all flights", results),
        Button("Start a new search", index),
    ])


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

DELTA_FLIGHT = Flight(215.0, "USD", "Delta", 300, 0, "08:05", "10:05")
UNITED_FLIGHT = Flight(180.0, "USD", "United", 420, 1, "06:00", "13:00")

# is_leap_year
assert_equal(is_leap_year(2024), True)
assert_equal(is_leap_year(2026), False)
assert_equal(is_leap_year(1900), False)
assert_equal(is_leap_year(2000), True)

# days_in_month
assert_equal(days_in_month(2024, 2), 29)
assert_equal(days_in_month(2026, 2), 28)
assert_equal(days_in_month(2026, 4), 30)
assert_equal(days_in_month(2026, 12), 31)

# is_valid_date
assert_equal(is_valid_date("2026-12-20"), True)
assert_equal(is_valid_date("2024-02-29"), True)
assert_equal(is_valid_date("2026-02-29"), False)
assert_equal(is_valid_date("2026-13-01"), False)
assert_equal(is_valid_date("2026-1-05"), False)
assert_equal(is_valid_date("hello"), False)
assert_equal(is_valid_date(""), False)

# date_to_day_number and count_nights
assert_equal(date_to_day_number("2026-12-21") - date_to_day_number("2026-12-20"), 1)
assert_equal(count_nights("2026-12-20", "2026-12-27"), 7)
assert_equal(count_nights("2026-12-30", "2027-01-02"), 3)
assert_equal(count_nights("2024-02-28", "2024-03-01"), 2)
assert_equal(count_nights("2026-12-20", ""), 0)

# pretty_date
assert_equal(pretty_date("2026-12-20"), "Dec 20, 2026")
assert_equal(pretty_date("2027-01-05"), "Jan 5, 2027")
assert_equal(pretty_date(""), "")
assert_equal(pretty_date("soon"), "soon")

# is_valid_airport
assert_equal(is_valid_airport("PHL"), True)
assert_equal(is_valid_airport("PH1"), False)
assert_equal(is_valid_airport("PHLX"), False)
assert_equal(is_valid_airport(""), False)

# city_to_code
assert_equal(city_to_code("Philadelphia"), "PHL")
assert_equal(city_to_code("  new york "), "JFK")
assert_equal(city_to_code("Smallville"), "")
assert_equal(city_to_code(""), "")

# to_airport_code
assert_equal(to_airport_code("Denver"), "DEN")
assert_equal(to_airport_code(" phl "), "PHL")
assert_equal(to_airport_code("BOI"), "BOI")
assert_equal(to_airport_code(" Smallville "), "Smallville")
assert_equal(to_airport_code(""), "")

# describe_airport
assert_equal(describe_airport("PHL"), "Philadelphia (PHL)")
assert_equal(describe_airport("BOI"), "BOI")

# check_input
assert_equal(check_input("PHL", "DEN", "2026-12-20", "2026-12-27"), "")
assert_equal(check_input("PHL", "DEN", "2026-12-20", ""), "")
assert_equal(check_input("Smallville", "DEN", "2026-12-20", ""),
             "We could not find the airport you are flying from. Type a city like "
             "Philadelphia, or a 3-letter airport code like PHL.")
assert_equal(check_input("PHL", "", "2026-12-20", ""),
             "We could not find the airport you are flying to. Type a city like "
             "Denver, or a 3-letter airport code like DEN.")
assert_equal(check_input("PHL", "PHL", "2026-12-20", ""),
             "You are flying from and to the same airport. Please pick two different places.")
assert_equal(check_input("PHL", "DEN", "", ""), "Please pick a departure date from the calendar.")
assert_equal(check_input("PHL", "DEN", "2026-12-20", "soon"),
             "Please pick a return date from the calendar, or leave it blank for a one-way trip.")
assert_equal(check_input("PHL", "DEN", "2026-12-20", "2026-12-19"),
             "Your return date is before your departure date. Please pick a later return date.")

# is_checked
assert_equal(is_checked(True), True)
assert_equal(is_checked("True"), True)
assert_equal(is_checked(False), False)
assert_equal(is_checked(""), False)

# stay_place
assert_equal(stay_place("Breckenridge, CO", "DEN"), "Breckenridge, CO")
assert_equal(stay_place("", "DEN"), "DEN airport")

# make_example_stays and cheapest_stay
assert_equal(len(make_example_stays("Denver")), 4)
assert_equal(make_example_stays("Denver")[0], ExampleStay("Budget Inn near Denver", 79, 3.8))
assert_equal(cheapest_stay(make_example_stays("Denver")),
             ExampleStay("Hostel near Denver", 45, 4.0))

# encode_for_link
assert_equal(encode_for_link("Denver"), "Denver")
assert_equal(encode_for_link("Breckenridge, CO"), "Breckenridge+CO")
assert_equal(encode_for_link("a/b&c"), "a+b+c")
assert_equal(encode_for_link("a\tb"), "a+b")
assert_equal(encode_for_link("Zürich"), "Zürich")
assert_equal(encode_for_link(" St. Louis! "), "St.+Louis")
assert_equal(encode_for_link(""), "")

# booking_link
assert_equal(booking_link("Denver", "2026-12-20", "2026-12-27"),
             "https://www.booking.com/searchresults.html?ss=Denver&checkin=2026-12-20"
             "&checkout=2026-12-27&group_adults=1&no_rooms=1&order=price")
assert_equal(booking_link("DEN airport", "2026-12-20", ""),
             "https://www.booking.com/searchresults.html?ss=DEN+airport"
             "&group_adults=1&no_rooms=1&order=price")
# Drafter refuses a link with a % sign in it, so the link must never have one.
assert_equal("%" in booking_link("Zürich, 100% fun & sun", "2026-12-20", "2026-12-27"), False)

# clock_from_timestamp
assert_equal(clock_from_timestamp("2026-12-20T08:05:00"), "08:05")
assert_equal(clock_from_timestamp("08:05"), "08:05")
assert_equal(clock_from_timestamp(""), "")

# leg_airline
assert_equal(leg_airline({"carrier": "Delta"}), "Delta")
assert_equal(leg_airline({"segments": [{"operating_carrier_name": "United"}]}), "United")
assert_equal(leg_airline({}), "Unknown airline")

# leg_minutes
assert_equal(leg_minutes({"duration_minutes": 300}), 300)
assert_equal(leg_minutes({"segments": [{"duration_minutes": 60}, {"duration_minutes": 90}]}), 150)
assert_equal(leg_minutes({}), 0)

# flight_from_itinerary and parse_itineraries
SAMPLE_ITINERARY = {
    "price": {"amount": 215, "currency": "USD"},
    "outbound": {"carrier": "Delta", "duration_minutes": 300,
                 "segments": [{"departure_time_local": "2026-12-20T08:05:00",
                               "arrival_time_local": "2026-12-20T10:05:00"}]},
}
assert_equal(flight_from_itinerary(SAMPLE_ITINERARY), DELTA_FLIGHT)
assert_equal(parse_itineraries([SAMPLE_ITINERARY, {"price": {"amount": 99}, "outbound": {}}]),
             [DELTA_FLIGHT])
assert_equal(parse_itineraries([]), [])

# flight_price, flight_duration, stay_price
assert_equal(flight_price(DELTA_FLIGHT), 215.0)
assert_equal(flight_duration(DELTA_FLIGHT), 300)
assert_equal(stay_price(ExampleStay("Hostel near Denver", 45, 4.0)), 45)

# only_nonstop, sort_flights, find_cheapest_flight
assert_equal(only_nonstop([DELTA_FLIGHT, UNITED_FLIGHT]), [DELTA_FLIGHT])
assert_equal(only_nonstop([]), [])
assert_equal(sort_flights([DELTA_FLIGHT, UNITED_FLIGHT], SORT_CHEAPEST),
             [UNITED_FLIGHT, DELTA_FLIGHT])
assert_equal(sort_flights([UNITED_FLIGHT, DELTA_FLIGHT], SORT_FASTEST),
             [DELTA_FLIGHT, UNITED_FLIGHT])
assert_equal(find_cheapest_flight([DELTA_FLIGHT, UNITED_FLIGHT]), UNITED_FLIGHT)
assert_equal(find_cheapest_flight([DELTA_FLIGHT]), DELTA_FLIGHT)

# format_money, describe_stops, describe_duration
assert_equal(format_money(215.4), "$215")
assert_equal(format_money(99.0), "$99")
assert_equal(describe_stops(0), "Nonstop")
assert_equal(describe_stops(1), "1 stop")
assert_equal(describe_stops(2), "2 stops")
assert_equal(describe_duration(330), "5h 30m")
assert_equal(describe_duration(45), "0h 45m")

# stay_nights, one_way_note, trip_type, trip_summary, route_title
ROUND_TRIP_STATE = State("PHL", "DEN", "", "2026-12-20", "2026-12-23", False,
                         SORT_CHEAPEST, [], "")
ONE_WAY_STATE = State("PHL", "BOI", "", "2026-12-20", "", False, SORT_CHEAPEST,
                      [], "")
assert_equal(stay_nights(ROUND_TRIP_STATE), 3)
assert_equal(stay_nights(ONE_WAY_STATE), 1)
assert_equal(one_way_note(ROUND_TRIP_STATE), "")
assert_equal(one_way_note(ONE_WAY_STATE), " (one way: 1 night shown)")
assert_equal(trip_type(ROUND_TRIP_STATE), "round trip")
assert_equal(trip_type(ONE_WAY_STATE), "one way")
assert_equal(trip_summary(ROUND_TRIP_STATE), "Round trip, Dec 20, 2026 to Dec 23, 2026")
assert_equal(trip_summary(ONE_WAY_STATE), "One way, leaving Dec 20, 2026")
assert_equal(route_title(ROUND_TRIP_STATE), "Philadelphia (PHL) to Denver (DEN)")
assert_equal(route_title(ONE_WAY_STATE), "Philadelphia (PHL) to BOI")

# flight_rows
assert_equal(flight_rows([DELTA_FLIGHT, UNITED_FLIGHT]), [
    ["$215", "Delta, Nonstop, 5h 0m",
     Button("See times", flight_details, [Argument("flight_number", 0)])],
    ["$180", "United, 1 stop, 7h 0m",
     Button("See times", flight_details, [Argument("flight_number", 1)])],
])
assert_equal(flight_rows([]), [])

# airport_rows
assert_equal(len(airport_rows()), len(AIRPORT_CITIES))
assert_equal(airport_rows()[0], ["Atlanta", "ATL"])
assert_equal(airport_rows()[-1], ["Tampa", "TPA"])

# notice and highlight
assert_equal(notice("Fix this."),
             Div(bold("Fix this."), style_color="darkred", style_background_color="mistyrose",
                 style_border="1px solid crimson", style_border_radius="8px",
                 style_padding="12px", style_margin_bottom="16px"))
assert_equal(highlight("Total"),
             Div("Total", style_color="black", style_background_color="aliceblue",
                 style_border="1px solid steelblue", style_border_radius="8px",
                 style_padding="12px", style_margin_bottom="16px"))

# Route: how_it_works
assert_equal(
    how_it_works(State("", "", "", "", "", False, SORT_CHEAPEST, [], "")),
    Page(State("", "", "", "", "", False, SORT_CHEAPEST, [], ""), [
        Header("How Cheapest Trip Finder works", 1),
        NumberedList([
            "Type where you are flying from and to. You can type a city, like Philadelphia, "
            "or a 3-letter airport code, like PHL.",
            "Pick your dates from the calendars. Leave the return date blank for a "
            "one-way trip.",
            "Click Find cheapest flights. The cheapest flight is shown first in a blue box, "
            "then up to 10 flights.",
            "Click See times on any flight to see when it leaves and when it lands.",
            "Click See my trip total to add the cheapest flight and a place to stay "
            "together, then open real hotel prices on Booking.com.",
        ]),
        Header("Cities you can type by name", 2),
        "Every airport has a 3-letter code. You can type any of these cities instead of "
        "its code. For other airports, type the code (search the web for the city's name "
        "and \"airport code\").",
        Table(airport_rows(), header=["City", "Airport code"]),
        Button("Back to the main page", index),
    ]))

def expected_form(state: State, problem: str) -> Page:
    """Build the trip form page the tests expect for a state, with an optional problem box.

    Used only by the tests below.
    """
    content = [
        Header("Cheapest Trip Finder", 1),
        "Find the cheapest flight for your trip and see what a place to stay could cost. "
        "Fill in your trip, then click Find cheapest flights.",
        LineBreak(),
    ]
    if problem != "":
        content.append(notice(problem))
    content.extend([
        "Flying from (a city like Philadelphia, or an airport code like PHL):",
        TextBox("origin", state.origin),
        "Flying to (a city like Denver, or an airport code like DEN):",
        TextBox("destination", state.destination),
        "Where will you stay? (optional, like Breckenridge, CO. Leave blank to stay near "
        "the airport you land at):",
        TextBox("stay_location", state.stay_location),
        "Departure date:",
        DateInput("depart_date", state.depart_date),
        "Return date (leave blank for a one-way trip):",
        DateInput("return_date", state.return_date),
        CheckBox("nonstop_only", state.nonstop_only),
        "Nonstop flights only",
        LineBreak(),
        "Show flights:",
        SelectBox("sort_by", SORT_CHOICES, state.sort_by),
        Button("Find cheapest flights", search_trip),
        LineBreak(),
        Link("How does this site work?", how_it_works),
    ])
    return Page(state, content)


# Route: index with nothing typed yet shows an empty form
assert_equal(index(State("", "", "", "", "", False, SORT_CHEAPEST, [], "")),
             expected_form(State("", "", "", "", "", False, SORT_CHEAPEST, [], ""), ""))

# Route: index shows the last search, filled in
assert_equal(
    index(State("PHL", "DEN", "Breckenridge, CO", "2026-12-20", "2026-12-27",
                      True, SORT_FASTEST, [], "")),
    expected_form(State("PHL", "DEN", "Breckenridge, CO", "2026-12-20", "2026-12-27",
                        True, SORT_FASTEST, [], ""), ""))

# Route: index shows a problem once, at the top, then clears it
assert_equal(
    index(State("PHL", "PHL", "", "2026-12-20", "", False, SORT_CHEAPEST, [],
                      "Fix this.")),
    expected_form(State("PHL", "PHL", "", "2026-12-20", "", False, SORT_CHEAPEST,
                        [], ""), "Fix this."))

# Route: search_trip with a form problem shows the form again with the answers kept
assert_equal(
    search_trip(State("", "", "", "", "", False, SORT_CHEAPEST, [], ""),
                " philadelphia ", "phl", "", "2026-12-20", "", False, SORT_CHEAPEST),
    expected_form(State("PHL", "PHL", "", "2026-12-20", "", False, SORT_CHEAPEST,
                        [], ""),
                  "You are flying from and to the same airport. Please pick two different "
                  "places."))
assert_equal(
    search_trip(State("", "", "", "", "", False, SORT_CHEAPEST, [], ""),
                "Smallville", "Denver", "Breckenridge, CO", "", "", True, SORT_FASTEST),
    expected_form(State("Smallville", "DEN", "Breckenridge, CO", "", "", True,
                        SORT_FASTEST, [], ""),
                  "We could not find the airport you are flying from. Type a city like "
                  "Philadelphia, or a 3-letter airport code like PHL."))
assert_equal(
    search_trip(State("", "", "", "", "", False, SORT_CHEAPEST, [], ""),
                "PHL", "DEN", "", "2026-12-20", "2026-12-01", False, SORT_CHEAPEST),
    expected_form(State("PHL", "DEN", "", "2026-12-20", "2026-12-01", False,
                        SORT_CHEAPEST, [], ""),
                  "Your return date is before your departure date. Please pick a later "
                  "return date."))

# Route: no_results_page
assert_equal(
    no_results_page(State("", "", "", "", "", False, SORT_CHEAPEST, [], "")),
    Page(State("", "", "", "", "", False, SORT_CHEAPEST, [], ""), [
        Header("No flights yet", 1),
        "You have not searched for a trip yet. Fill in your trip to see flights.",
        LineBreak(),
        Button("Plan a trip", index),
    ]))

# Route: error_page
assert_equal(
    error_page(State("", "", "", "", "", False, SORT_CHEAPEST, [], "Oops.")),
    Page(State("", "", "", "", "", False, SORT_CHEAPEST, [], "Oops."), [
        Header("Something went wrong", 1),
        notice("Oops."),
        Button("Back to all flights", results),
        Button("Start a new search", index),
    ]))

# Route: results with no flights shows the empty state
assert_equal(results(State("", "", "", "", "", False, SORT_CHEAPEST, [], "")),
             no_results_page(State("", "", "", "", "", False, SORT_CHEAPEST, [], "")))

# Route: results for a round trip with two flights, staying in Breckenridge for 3 nights
assert_equal(
    results(State("PHL", "DEN", "Breckenridge, CO", "2026-12-20", "2026-12-23",
                  False, SORT_CHEAPEST, [UNITED_FLIGHT, DELTA_FLIGHT], "")),
    Page(State("PHL", "DEN", "Breckenridge, CO", "2026-12-20", "2026-12-23",
               False, SORT_CHEAPEST, [UNITED_FLIGHT, DELTA_FLIGHT], ""), [
        Header("Philadelphia (PHL) to Denver (DEN)", 1),
        "Round trip, Dec 20, 2026 to Dec 23, 2026. Live prices from Ignav, for 1 adult.",
        highlight(bold("Cheapest flight: $180 on United, 1 stop")),
        Header("Flights, cheapest first", 2),
        Table([["$180", "United, 1 stop, 7h 0m",
                Button("See times", flight_details, [Argument("flight_number", 0)])],
               ["$215", "Delta, Nonstop, 5h 0m",
                Button("See times", flight_details, [Argument("flight_number", 1)])]],
              header=["Price", "Flight", "Times"]),
        Header("Places to stay near Breckenridge, CO", 2),
        "Hostel near Breckenridge, CO - $45/night - about $135 for 3 night(s) - rating 4.0",
        LineBreak(),
        "Budget Inn near Breckenridge, CO - $79/night - about $237 for 3 night(s) - rating 3.8",
        LineBreak(),
        "Hotel near Breckenridge, CO - $129/night - about $387 for 3 night(s) - rating 4.3",
        LineBreak(),
        "Resort near Breckenridge, CO - $219/night - about $657 for 3 night(s) - rating 4.6",
        LineBreak(),
        LineBreak(),
        Button("See my trip total", trip_total),
        Button("Start a new search", index),
    ]))

# Route: results for a one way trip shows the one way note
assert_equal(
    results(State("PHL", "BOI", "", "2026-12-20", "", True, SORT_FASTEST,
                  [DELTA_FLIGHT], "")),
    Page(State("PHL", "BOI", "", "2026-12-20", "", True, SORT_FASTEST,
               [DELTA_FLIGHT], ""), [
        Header("Philadelphia (PHL) to BOI", 1),
        "One way, leaving Dec 20, 2026. Live prices from Ignav, for 1 adult.",
        highlight(bold("Cheapest flight: $215 on Delta, Nonstop")),
        Header("Flights, fastest first", 2),
        Table([["$215", "Delta, Nonstop, 5h 0m",
                Button("See times", flight_details, [Argument("flight_number", 0)])]],
              header=["Price", "Flight", "Times"]),
        Header("Places to stay near BOI airport", 2),
        "Hostel near BOI airport - $45/night - about $45 for 1 night(s) (one way: 1 night shown)"
        " - rating 4.0",
        LineBreak(),
        "Budget Inn near BOI airport - $79/night - about $79 for 1 night(s)"
        " (one way: 1 night shown) - rating 3.8",
        LineBreak(),
        "Hotel near BOI airport - $129/night - about $129 for 1 night(s) (one way: 1 night shown)"
        " - rating 4.3",
        LineBreak(),
        "Resort near BOI airport - $219/night - about $219 for 1 night(s) (one way: 1 night shown)"
        " - rating 4.6",
        LineBreak(),
        LineBreak(),
        Button("See my trip total", trip_total),
        Button("Start a new search", index),
    ]))

# Route: flight_details for the second flight of a round trip
assert_equal(
    flight_details(State("PHL", "DEN", "", "2026-12-20", "2026-12-27", False,
                         SORT_CHEAPEST, [DELTA_FLIGHT, UNITED_FLIGHT], ""), 1),
    Page(State("PHL", "DEN", "", "2026-12-20", "2026-12-27", False, SORT_CHEAPEST,
               [DELTA_FLIGHT, UNITED_FLIGHT], ""), [
        Header("Your United flight", 1),
        "Price: $180 USD for the round trip, for 1 adult",
        LineBreak(),
        "Stops: 1 stop",
        LineBreak(),
        "Travel time: 7h 0m",
        LineBreak(),
        "Leaves Philadelphia (PHL) at 06:00 on Dec 20, 2026",
        LineBreak(),
        "Lands in Denver (DEN) at 13:00",
        LineBreak(),
        "These times are for the flight there. The flight home is included in the price.",
        LineBreak(),
        Button("Back to all flights", results),
        Button("Start a new search", index),
    ]))

# Route: flight_details for a one way trip has no note about the flight home
assert_equal(
    flight_details(State("PHL", "DEN", "", "2026-12-20", "", False, SORT_CHEAPEST,
                         [DELTA_FLIGHT], ""), 0),
    Page(State("PHL", "DEN", "", "2026-12-20", "", False, SORT_CHEAPEST,
               [DELTA_FLIGHT], ""), [
        Header("Your Delta flight", 1),
        "Price: $215 USD for the one way, for 1 adult",
        LineBreak(),
        "Stops: Nonstop",
        LineBreak(),
        "Travel time: 5h 0m",
        LineBreak(),
        "Leaves Philadelphia (PHL) at 08:05 on Dec 20, 2026",
        LineBreak(),
        "Lands in Denver (DEN) at 10:05",
        LineBreak(),
        Button("Back to all flights", results),
        Button("Start a new search", index),
    ]))

# Route: flight_details with a flight number that is not in the list
assert_equal(
    flight_details(State("PHL", "DEN", "", "2026-12-20", "", False, SORT_CHEAPEST,
                         [DELTA_FLIGHT], ""), 5),
    error_page(State("PHL", "DEN", "", "2026-12-20", "", False, SORT_CHEAPEST,
                     [DELTA_FLIGHT],
                     "That flight could not be found. Please pick one from the list.")))

# Route: trip_total with no flights shows the empty state
assert_equal(trip_total(State("", "", "", "", "", False, SORT_CHEAPEST, [], "")),
             no_results_page(State("", "", "", "", "", False, SORT_CHEAPEST, [], "")))

# Route: trip_total for a one way trip, staying near the arrival airport
assert_equal(
    trip_total(State("PHL", "DEN", "", "2026-12-20", "", False, SORT_CHEAPEST,
                     [DELTA_FLIGHT, UNITED_FLIGHT], "")),
    Page(State("PHL", "DEN", "", "2026-12-20", "", False, SORT_CHEAPEST,
               [DELTA_FLIGHT, UNITED_FLIGHT], ""), [
        Header("Your trip total", 1),
        "Philadelphia (PHL) to Denver (DEN), staying near DEN airport. "
        "One way, leaving Dec 20, 2026.",
        LineBreak(),
        "Cheapest flight: $180 on United",
        LineBreak(),
        "Cheapest place to stay: Hostel near DEN airport, $45/night x 1 night(s) = $45"
        " (one way: 1 night shown)",
        highlight(Header("Total: $225", 2)),
        "See real hotel prices for your dates: ",
        Link("Search hotels near DEN airport on Booking.com",
             "https://www.booking.com/searchresults.html?ss=DEN+airport&group_adults=1"
             "&no_rooms=1&order=price", external=True, target="_blank"),
        " (opens in a new tab)",
        LineBreak(),
        LineBreak(),
        Button("Back to all flights", results),
        Button("Start a new search", index),
    ]))

# Route: trip_total for a round trip, staying in Breckenridge for 3 nights
assert_equal(
    trip_total(State("PHL", "DEN", "Breckenridge, CO", "2026-12-20", "2026-12-23",
                     False, SORT_CHEAPEST, [DELTA_FLIGHT], "")),
    Page(State("PHL", "DEN", "Breckenridge, CO", "2026-12-20", "2026-12-23",
               False, SORT_CHEAPEST, [DELTA_FLIGHT], ""), [
        Header("Your trip total", 1),
        "Philadelphia (PHL) to Denver (DEN), staying near Breckenridge, CO. "
        "Round trip, Dec 20, 2026 to Dec 23, 2026.",
        LineBreak(),
        "Cheapest flight: $215 on Delta",
        LineBreak(),
        "Cheapest place to stay: Hostel near Breckenridge, CO, $45/night x 3 night(s) = $135",
        highlight(Header("Total: $350", 2)),
        "See real hotel prices for your dates: ",
        Link("Search hotels near Breckenridge, CO on Booking.com",
             "https://www.booking.com/searchresults.html?ss=Breckenridge+CO"
             "&checkin=2026-12-20&checkout=2026-12-23&group_adults=1&no_rooms=1&order=price",
             external=True, target="_blank"),
        " (opens in a new tab)",
        LineBreak(),
        LineBreak(),
        Button("Back to all flights", results),
        Button("Start a new search", index),
    ]))


start_server(State("", "", "", "", "", False, SORT_CHEAPEST, [], ""))
