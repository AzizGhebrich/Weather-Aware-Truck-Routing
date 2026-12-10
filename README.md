# Weather-Aware Truck Routing

React + Django app that compares three truck routes on **weather risk, load weight and travel time**, and recommends the safest one.

- 3 route options from a routing API
- Weather checkpoints every **10 / 25 / 50 miles**, using the forecast for the truck's **estimated arrival time** at each checkpoint
- Risk levels from the brief's wind / rain / snow thresholds and load rules
- Recommendation: fewest Severe miles → fewest High miles → lowest average risk → shortest time
- Map with all routes, risk-coloured checkpoints (ETA, weather, reason in the popup), route summaries
- Weather heatmap along the trip corridor with a **0–48 h forecast slider** (with play/pause)
- Changing the checkpoint spacing (10 / 25 / 50 mi) re-plans the current trip at once, keeping the selected route and slider hour
- Each checkpoint dot has a hover summary and a detail card: overall risk, mile, ETA, forecast hour, and the level of wind, rain, snow and the load rule on their own. Clicking a dot highlights its row in the table, and clicking a row opens the dot on the map

## Run locally

Requirements: **Python 3.12+**, **Node 20+**.

### Backend (http://127.0.0.1:8000)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env
python manage.py runserver
```

### Frontend (http://localhost:5173)

```powershell
cd frontend
npm install
npm run dev
```

Vite forwards `/api` to Django, so no CORS setup is needed.

### Tests and lint

```powershell
cd backend; pytest; ruff check .; black --check .
cd frontend; npm test; npm run lint; npm run build
```

## External APIs (all free, no key)

| Need | Service | Notes |
|---|---|---|
| Place suggestions | Photon (komoot, OpenStreetMap) | Suggests cities, counties and states while typing; tolerates typos ("colombus" → Columbus, Ohio). Called through the backend after a 250 ms pause in typing, North America box + `GEOCODE_COUNTRY_CODES` filter, cached 24 h. If it is down, the inputs still accept free text (`PHOTON_URL`) |
| Geocoding | OpenStreetMap Nominatim | 1 request/s policy; results cached 24 h; limited to US/Canada (`GEOCODE_COUNTRY_CODES`) |
| Routing | OSRM public server | Asked for 3 alternatives. It usually returns 1–2, so the backend asks again through a detour waypoint to the left/right of the trip midpoint until it has 3 distinct routes. Cached 1 h |
| Weather | Open-Meteo | Hourly wind (mph), rain (in) and snowfall (in). All points are fetched in batched calls of 100 locations. Cached 30 min |

## API

`POST /api/routes/plan`

```json
{ "origin": "Chicago, IL", "destination": "Denver, CO",
  "departure": "2026-12-10T08:00:00Z", "load_lb": 35000, "interval_miles": 25 }
```

`origin_point` / `destination_point` (`{"lat": 39.96, "lon": -83.0}`) are optional. The frontend sends them when the user picks a suggestion, so the trip uses that exact place and skips geocoding.

Returns `routes[]` (geometry, summary, checkpoints with ETA, weather, level and reasons), `recommended_id`, `recommendation_reason`, `heatmap` (`points`, `cell_deg`, `hours`, `levels[hour][point]`) and `warnings`. Errors: 400 with a `detail` message or per-field messages; 502 when an external service fails; 503 when the free weather API rate limit is reached.

`GET /api/places/suggest?q=colum` returns `{"results": [{label, detail, kind, lat, lon}], "available": true}`: up to six cities, counties or states from Photon. Queries under two letters return nothing; when Photon is down it answers `available: false` with no results, never an error.

## Code layout

```
backend/
  config/                 settings (env-driven), urls
  routing/
    domain/               pure logic, no Django, no I/O
      risk.py             thresholds + load rules
      checkpoints.py      polyline sampling + ETA
      recommend.py        route summary + ranking + explanation
      heatmap.py          corridor grid
      geo.py              haversine, interpolation, simplification
    services/             thin API clients (timeouts, retries, caching)
      places.py  geocoding.py  directions.py  weather.py  http.py
    planner.py            use case: glues services to the domain
    serializers.py  views.py  urls.py
    tests/                domain, geometry, geocoding, routing (fake OSRM), planner and endpoint tests
frontend/src/
  api/client.ts           typed fetch client
  hooks/useTripPlan.ts    request state, cancels stale requests
  components/             RouteForm, PlaceInput, TripPlaces, RouteList, CheckpointTable, CheckpointDetails, RiskBadge,
                          MapView, HeatmapLayer, HeatmapControls (Radix UI primitives + lucide icons)
  constants/risk.ts       level labels/colours
  utils/format.ts
docs/
  Technical_Guide.pdf     architecture, features, APIs and tests, explained simply
  build_technical_guide.py  rebuilds the PDF (see "Technical guide" below)
```

## Technical guide (PDF)

[docs/Technical_Guide.pdf](docs/Technical_Guide.pdf) explains the architecture, each feature, the APIs and the tests in plain words. To rebuild it after a change:

```powershell
python -m venv docs\.venv
docs\.venv\Scripts\pip install -r docs\requirements.txt
docs\.venv\Scripts\python.exe docs\build_technical_guide.py
```

The text lives in the script. Test counts and timings are written by hand, so update them when the tests change. It uses the Segoe UI and Consolas fonts from Windows; elsewhere, set `FONT_DIR` to a folder holding those font files.

## Assumptions

- **Place names**: a single name ("Columbus") must match a city, town, county or state; the best-known one wins (Columbus, Ohio). A misspelt name is reported as not found instead of matching a street or shop (Nominatim matches "Colombus" to a street in Québec). Details like "350 5th Ave, New York" may match an address or landmark. The sidebar shows the places actually matched.
- **Band edges.** Each band includes its lower bound (wind 35.0 mph = High). The brief's rain/snow table overlaps at the edges (0.25, 0.50, 1.0, 2.0), so each edge value goes to the higher band. No Travel is strictly above 1.00 in/hr rain and 3.0 in/hr snow.
- **Checkpoint level** = worst of wind, rain, snow and the load rule. Load rules only raise a level.
- **Segment miles.** Each checkpoint covers the route from the midpoint with the previous checkpoint to the midpoint with the next one, so Severe/High miles add up to the route length.
- **No Travel ranking.** The brief does not rank No Travel. A route with any No Travel miles is ranked after every route without them.
- **ETA.** The provider's total duration is spread evenly over the distance (constant average speed). OSRM's public server has a car profile; set `TRUCK_DURATION_FACTOR` (e.g. 1.15) to approximate truck speed.
- **Forecast hour.** Each checkpoint uses the hourly forecast closest to its ETA.
- **Heatmap.** Weather-only risk (no load rule), starting at the departure hour for 49 hourly frames (0–48 h). The grid covers a 30-mile buffer around the routes, capped at 300 points. Low cells are left transparent.
- **Departure** must be within the next 7 days, and the trip must end within Open-Meteo's 15-day forecast range.

## Performance choices

- One batched weather call per 100 points. Route and heatmap weather are fetched in parallel.
- Route geometry is simplified on the server (Douglas-Peucker, about 50 m) before it is sent.
- The map uses canvas rendering (`preferCanvas`) and memoised route and marker components.
- The heatmap draws one rectangle per grid cell, filled with the exact colour of its risk level, so it always matches the legend. (A blurred `leaflet.heat` layer was tried first, but its blur never reaches a cell's full intensity, so No Travel showed as orange.) The cells sit on their own canvas pane, which CSS blurs slightly for a smooth look.
- The cells are created once per plan. The slider only restyles the cells whose level changed: no remount, no request.

## Known limits

- The OSRM public server is a shared demo server (no truck restrictions such as bridge heights or hazmat).
- Detour alternatives can be noticeably longer than the fastest route on short trips.
- In-memory cache only (per process).
- Open-Meteo's free tier counts every location as one call (about 600 per minute). Points are snapped to a ~3.5 mile grid, de-duplicated and cached per point, so one plan uses roughly 150–400 locations and switching the checkpoint spacing only fetches points not seen yet (10 → 50 mi fetches nothing new). Open-Meteo also has hourly and daily limits (10,000 locations per day). When a limit is hit, the message says which one and how long to wait, taken from Open-Meteo's own answer (e.g. "has used up its daily request limit. Planning will work again in about 33 minutes."); long waits are not retried. After a failed spacing change, the map says it was not updated and the spacing selector goes back to what the map shows.
