# Fuel Optimizer USA

A Django REST API that calculates driving routes across the United States and recommends fuel stops to help reduce refueling costs while respecting vehicle fuel capacity, fuel efficiency, and available station locations.

**Live Application:** https://fuel-optimizer-usa.vercel.app/

**Health Check:** https://fuel-optimizer-usa.vercel.app/api/v1/health_check/?format=json

**Repository:** https://github.com/Gloking-Glory/Fuel-Optimizer

**Current development branch:** `develop`

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Implementation Decisions](#implementation-decisions)
- [Fuel and Vehicle Assumptions](#fuel-and-vehicle-assumptions)
- [Fuel Station Dataset](#fuel-station-dataset)
- [Route and Fuel Optimization](#route-and-fuel-optimization)
- [External Services](#external-services)
- [API Reference](#api-reference)
- [Local Development](#local-development)
- [Testing](#testing)
- [Deployment](#deployment)
- [Limitations and Future Considerations](#limitations-and-future-considerations)
- [Author](#author)

## Overview

Fuel Optimizer helps drivers plan cost-conscious journeys by combining address geocoding, driving route calculation, fuel station data, geographic route matching, and fuel stop optimization.

Given an origin and destination in the United States, the API:

1. Resolves the submitted locations into geographic coordinates.
2. Requests a driving route from a routing provider.
3. Retrieves the route distance, estimated duration, and geometry.
4. Loads the available fuel station dataset.
5. Identifies stations located within a configured distance of the route.
6. Evaluates stations based on their position along the route, fuel price, vehicle range, and remaining fuel.
7. Calculates fuel quantities required at selected stops.
8. Returns route information, recommended stops, fuel purchases, estimated fuel cost, and ending fuel.

The application separates external provider integrations from local route matching and fuel optimization logic.

Geocoding and routing require external HTTP services. Station loading, spatial matching, and fuel calculations are handled by the Django application.

## Features

- US address and city geocoding through Mapbox
- Driving route calculation through Valhalla
- Route distance, duration, and GeoJSON geometry extraction
- Fuel station CSV loading and validation
- Geocoded station dataset loading with integrity checks
- Geographic station-to-route matching using Shapely and a spatial index
- Configurable fuel tank capacity and fuel efficiency
- Fuel stop selection based on reachability and station prices
- Fuel purchase quantity and cost calculation
- Remaining fuel calculation at the destination
- REST API request validation
- Structured error handling for provider, dataset, and optimization failures
- Health endpoint with runtime station dataset validation
- Automated unit and API tests using pytest, pytest-django, and respx

## Technology Stack

| Technology | Purpose |
| --- | --- |
| Python | Application language |
| Django | Backend framework |
| Django REST Framework | API views, request validation, and responses |
| HTTPX | External HTTP requests |
| Mapbox Geocoding API | Address-to-coordinate resolution |
| Valhalla | Driving route calculation |
| Shapely | Route geometry and spatial operations |
| PyProj | Geographic coordinate projection |
| STRtree | Spatial indexing of fuel stations |
| Decimal | Fuel quantity and price calculations |
| pytest | Automated test runner |
| pytest-django | Django testing integration |
| respx | Mocking HTTPX requests in tests |

## System Architecture

The application follows a service-oriented structure within a Django REST API.

```text
Client
  |
  | POST /api/v1/fuel-optimization/
  v
Django REST API View
  |
  |-- Validate request
  |
  |-- Geocode origin and destination
  |       |
  |       v
  |    Mapbox API
  |
  |-- Calculate driving route
  |       |
  |       v
  |    Valhalla API
  |
  |-- Load geocoded fuel station dataset
  |
  |-- Match stations to route
  |       |
  |       v
  |    Shapely + PyProj + STRtree
  |
  |-- Optimize fuel stops
  |
  v
JSON Response
```

### Project Structure

```text
Fuel-Optimizer/
├── fuel_optimizer/
│   ├── data/
│   │   ├── fuel_stations.csv
│   │   └── fuel_stations_geocoded.json
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
│
├── spotter_fuel_optimizer/
│   ├── serializers.py
│   ├── views.py
│   ├── urls.py
│   ├── services/
│   │   ├── fuel_station_loader.py
│   │   ├── geocoded_station_loader.py
│   │   ├── geocoding_service.py
│   │   ├── route_service.py
│   │   ├── fuel_station_route_matcher.py
│   │   └── fuel_optimizer.py
│   └── tests/
│       ├── test_fuel_optimization_api.py
│       ├── test_fuel_optimizer.py
│       ├── test_fuel_station_loader.py
│       ├── test_fuel_station_route_matcher.py
│       ├── test_geocoded_station_loader.py
│       ├── test_geocoding_service.py
│       ├── test_route_service.py
│       └── test_views.py
│
├── .env.example
├── .gitignore
├── manage.py
├── pytest.ini
├── requirements.txt
└── README.md
```

### Service Responsibilities

**`fuel_station_loader.py`**

Loads the source station CSV, validates required fields, parses fuel prices, skips unusable records, and handles repeated station IDs in the source data.

**`geocoded_station_loader.py`**

Loads the JSON station dataset used at runtime. Validates station identity, required details, fuel prices, coordinates, and uniqueness of station IDs.

**`geocoding_service.py`**

Resolves user-submitted origin and destination locations through Mapbox. Handles provider timeouts, HTTP failures, retries, malformed responses, and invalid coordinates.

**`route_service.py`**

Requests a driving route from Valhalla. Validates input coordinates and provider responses, extracts route geometry, and converts the provider's distance from meters to miles.

**`fuel_station_route_matcher.py`**

Projects route geometry and station coordinates into a suitable UTM coordinate system, builds a spatial index, identifies stations within the configured route tolerance, and calculates their position along the route.

**`fuel_optimizer.py`**

Evaluates fuel availability and station reachability, selects refueling stops using a cost-aware strategy, calculates fuel quantities and costs, and returns the estimated ending fuel.

**`views.py`**

Coordinates the application services, validates incoming requests, translates service errors into HTTP responses, and formats the final API result.

## Implementation Decisions

### Stateless API

The application does not store route requests, optimization plans, or fuel stop results in a database.

Each optimization request runs through the service pipeline and returns its result directly.

The Django project's default SQLite configuration remains available for Django's built-in components, but the fuel optimization flow does not depend on database records.

### Separate Source and Runtime Station Data

The original CSV contains station details and prices but does not provide the geographic coordinates required for route matching.

The application therefore uses two distinct files:

- `fuel_stations.csv` — source station records
- `fuel_stations_geocoded.json` — runtime station records containing coordinates

The API does not geocode the full station dataset on every request. It loads the prepared JSON dataset instead.

### Duplicate Station IDs

The runtime station loader rejects duplicate station IDs rather than silently accepting an ambiguous dataset.

During dataset preparation, source records with conflicting duplicate IDs were excluded from the final geocoded output instead of arbitrarily selecting a record whose name, price, or other details might not reliably represent the station.

The current runtime dataset contains unique station IDs.

### External Routing and Local Optimization

Valhalla is responsible for determining the driving route. The application does not implement its own road network or route-finding algorithm.

Once the route is returned, station matching and fuel optimization operate locally on the route and available station data.

### Explicit Validation and Error Handling

External provider responses are not assumed to be valid simply because the HTTP request succeeds.

The application validates:

- Required request fields
- Geographic coordinate ranges
- Provider response structure
- Route distance and duration
- Route geometry and coordinate pairs
- Fuel station identity and data integrity
- Fuel price and vehicle fuel constraints

Failures are translated into appropriate API error responses instead of exposing raw provider responses or unhandled exceptions to clients.

## Fuel and Vehicle Assumptions

The optimizer uses the following default vehicle configuration:

| Parameter | Default |
| --- | --- :|
| Fuel tank capacity | 50 gallons |
| Fuel efficiency | 10 miles per gallon |
| Starting fuel | 25 gallons |
| Initial tank level | 50% |
| Maximum full-tank range | 500 miles |
| Fuel station route tolerance | 5 miles |

These values are configurable through environment variables.

The vehicle begins the journey with half a tank of fuel. Fuel is purchased as needed to continue the route, subject to station reachability and tank capacity.

The vehicle is not required to arrive at its destination with a full tank. Ending fuel is calculated from the starting fuel, fuel purchased, and fuel consumed during the journey.

Fuel consumption is modeled as a constant rate. The current implementation does not dynamically adjust fuel efficiency based on traffic, terrain, weather, load, or driving behavior.

## Fuel Station Dataset

### Source Dataset

The project includes the assessment's source station data:

`fuel_optimizer/data/fuel_stations.csv`

The source CSV contains the following columns:

| Column | Description |
| --- | --- |
| `OPIS Truckstop ID` | Station identifier |
| `Truckstop Name` | Station name |
| `Address` | Street or location description |
| `City` | Station city |
| `State` | US state |
| `Rack ID` | Source rack identifier |
| `Retail Price` | Source fuel price per gallon |

The source dataset contains approximately 8,151 station records.

### Runtime Dataset

The application uses:

`fuel_optimizer/data/fuel_stations_geocoded.json`

This file contains the station records with geographic coordinates needed for route matching.

Each runtime record includes:

```json
{
  "station_id": "72289",
  "name": "SUNOCO",
  "address": "SR-12 & FM-1136",
  "city": "Orange",
  "state": "TX",
  "rack_id": "example-rack",
  "price_per_gallon": "2.899",
  "latitude": 30.0,
  "longitude": -93.7
}
```

The values above illustrate the data structure; the coordinate values are not a verified location for that station.

### Dataset Preparation Outcome

The prepared dataset was audited to address duplicate station IDs and invalid runtime records.

Current dataset statistics:

| Metric | Result |
| --- | --- :|
| Source station records | 8,151 |
| Geocoded runtime records | 487 |
| Unique runtime station IDs | 487 |
| Duplicate runtime IDs | 0 |
| Approximate coordinate coverage | 6% |

Ambiguous duplicate source station IDs were excluded from the runtime dataset rather than choosing potentially conflicting records arbitrarily.

The final JSON is committed in the current development branch so the application can load it without requiring a full geocoding run during startup or API requests.

### Dataset Integrity

The runtime loader verifies that the dataset:

- Exists and is readable
- Contains a non-empty list of station records
- Includes required station fields
- Has valid positive fuel prices
- Has valid latitude and longitude values
- Does not contain duplicate station IDs

A missing or invalid runtime dataset causes the health endpoint to return an unhealthy response and the optimization endpoint to return `503 Service Unavailable`.

### Data Limitations

Only a small portion of the original station dataset has usable geographic coordinates in the current runtime file.

A route may therefore have no suitable fuel station even when fuel stations exist in reality.

Station coordinates are derived from address geocoding and may represent an address location rather than the exact station entrance or truck-accessible point.

The current runtime JSON is a prepared dataset snapshot. The repository does not include the full original geocoding and duplicate-audit workflow used to create the final snapshot.

Before regenerating or redistributing geocoded data, confirm that the data provider's terms permit the intended storage and use.

## Route and Fuel Optimization

### Route Calculation

The route service sends origin and destination coordinates to Valhalla using its OSRM-compatible response format with GeoJSON geometry.

The route service extracts:

- Distance in meters, converted to miles
- Duration in seconds
- Geometry as `[longitude, latitude]` coordinate pairs

Route geometry is validated before it is passed to the station matching service.

### Station Matching

The station matcher uses the returned route geometry and station coordinates.

It:

1. Projects the geographic coordinates into a suitable UTM coordinate system.
2. Builds a line representation of the route.
3. Builds an STRtree spatial index over station locations.
4. Queries stations within the configured route tolerance.
5. Calculates each matched station's distance from the route.
6. Calculates its position along the route.
7. Sorts matches by route position.

The default route tolerance is 5 miles.

This represents straight-line distance from the route geometry, not the additional driving distance required to enter and leave a station.

### Fuel Stop Selection

The optimizer evaluates the route using the configured tank capacity, fuel efficiency, starting fuel, station positions, and station prices.

The general process is:

1. Determine whether the remaining fuel can reach the destination.
2. If not, identify stations that can be reached before fuel runs out.
3. Select a reachable station along the route.
4. Calculate fuel remaining upon arrival.
5. Evaluate whether the destination or a cheaper reachable station can be reached with the available fuel.
6. Calculate the fuel quantity needed for the next target.
7. Ensure the required purchase does not exceed tank capacity.
8. Calculate the purchase cost and update remaining fuel.
9. Continue until the destination is reached or no feasible stop is available.

The selection strategy considers station prices and onward reachability, but it is a heuristic rather than a guaranteed globally optimal solution across every possible combination of stations.

If no feasible fuel plan can be calculated, the optimizer raises an error that is returned as HTTP `422 Unprocessable Entity`.

## External Services

### Mapbox Geocoding

Mapbox resolves origin and destination strings into geographic coordinates.

Configured endpoint:

`https://api.mapbox.com/search/geocode/v6`

A valid Mapbox access token is required.

User-submitted location strings are geocoded with a US country restriction. The application is intended for US route planning.

The geocoding service includes:

- Request timeout handling
- Retry handling for transient provider failures
- Provider response validation
- Coordinate range and finite-number validation
- Error handling for unresolved locations

### Valhalla Routing

Valhalla calculates driving routes between resolved geographic coordinates.

Default endpoint:

`https://valhalla1.openstreetmap.de`

The routing service provides the route distance, duration, and geometry used by the optimizer.

The default endpoint is a public routing service. Its availability, response times, and route limits are outside the application's control.

Long-distance requests may be rejected by the public provider with errors such as `DistanceExceeded`. The application returns a routing provider error rather than attempting to silently construct an inaccurate route from arbitrary segments.

For production use, a provider with suitable route-length limits, service guarantees, and usage terms should be selected.

## API Reference

### Base URLs

Local development:

`http://127.0.0.1:8000`

Production:

`https://fuel-optimizer-usa.vercel.app`

### Health Check

**GET** `/api/v1/health_check/`

Checks whether the application is responding and whether the configured runtime station dataset can be loaded and validated.

Example:

```bash
curl "https://fuel-optimizer-usa.vercel.app/api/v1/health_check/?format=json"
```

Successful response:

```json
{
  "status": "healthy",
  "service": "spotter-fuel-optimizer",
  "checks": {
    "station_dataset": "available"
  },
  "station_count": 487
}
```

Returns HTTP `200 OK` when the application and station dataset checks succeed.

If the station dataset is missing or invalid:

```json
{
  "status": "unhealthy",
  "service": "spotter-fuel-optimizer",
  "checks": {
    "station_dataset": "failed"
  }
}
```

The endpoint returns HTTP `503 Service Unavailable`.

The health check does not perform live geocoding or route calculation. It does not guarantee that external providers are available or that every route has suitable fuel stations.

### Fuel Optimization

**POST** `/api/v1/fuel-optimization/`

Calculates a driving route and returns a fuel stop plan.

#### Request

Content-Type: `application/json`

```json
{
  "origin": "Houston, TX, USA",
  "destination": "Baton Rouge, LA, USA"
}
```

Both fields are required.

The API accepts location strings up to 255 characters and trims surrounding whitespace.

#### Example cURL Request

```bash
curl -X POST \
  "https://fuel-optimizer-usa.vercel.app/api/v1/fuel-optimization/" \
  -H "Content-Type: application/json" \
  -d '{
    "origin": "Houston, TX, USA",
    "destination": "Baton Rouge, LA, USA"
  }'
```

#### Successful Response

The response includes the submitted locations, route details, fuel calculations, and selected stops.

```json
{
  "origin": "Houston, TX, USA",
  "destination": "Baton Rouge, LA, USA",
  "route": {
    "distance_miles": 268.50748255189694,
    "duration_seconds": 14566.878,
    "geometry": [
      [-95.36, 29.76],
      [-94.5, 30.0],
      [-91.14, 30.45]
    ]
  },
  "fuel": {
    "starting_gallons": "25",
    "ending_gallons": "0",
    "total_cost": "5.3653191917949298636"
  },
  "stops": [
    {
      "station_id": "72289",
      "name": "SUNOCO",
      "address": "SR-12 & FM-1136",
      "city": "Orange",
      "state": "TX",
      "price_per_gallon": "2.899",
      "route_position_miles": 99.6580085341579,
      "distance_to_route_miles": 4.289639363023124,
      "gallons_to_purchase": "1.8507482551896964",
      "fuel_cost": "5.3653191917949298636"
    }
  ]
}
```

The response structure and fuel stop values are based on a successful local Houston–Baton Rouge integration test. Route geometry above is abbreviated for documentation and does not represent the complete provider response.

#### Response Fields

| Field | Description |
|---|---|
| `origin` | Submitted origin string |
| `destination` | Submitted destination string |
| `route.distance_miles` | Total driving route distance |
| `route.duration_seconds` | Estimated route duration |
| `route.geometry` | Route geometry as `[longitude, latitude]` coordinate pairs |
| `fuel.starting_gallons` | Fuel available at the start of the journey |
| `fuel.ending_gallons` | Estimated fuel remaining at the destination |
| `fuel.total_cost` | Total cost of fuel purchased during the route |
| `stops` | Selected refueling stops |

Each stop contains:

| Field | Description |
|---|---|
| `station_id` | Station identifier |
| `name` | Station name |
| `address` | Station address |
| `city` | Station city |
| `state` | US state |
| `price_per_gallon` | Fuel price per gallon |
| `route_position_miles` | Position along the calculated route |
| `distance_to_route_miles` | Straight-line distance from the route |
| `gallons_to_purchase` | Fuel quantity purchased at the stop |
| `fuel_cost` | Cost of the purchase |

Fuel quantities and costs are serialized as decimal strings to preserve calculation precision.

#### Error Responses

| HTTP Status | Meaning |
|---|---|
| `400 Bad Request` | Invalid request or location could not be resolved |
| `422 Unprocessable Entity` | No feasible fuel optimization plan could be calculated |
| `502 Bad Gateway` | Geocoding or routing provider failed |
| `503 Service Unavailable` | Fuel station dataset is missing or invalid |

Serializer validation errors are returned as field-specific error details.

Provider and optimization failures are returned as JSON with an `error` field.

## Local Development

### Requirements

- Python 3.15.2 (development and testing environment)
- pip
- Mapbox access token
- Access to a Valhalla routing service
- The source fuel station CSV
- The runtime geocoded station JSON

The project uses Django 6.1.4. Django is pinned in `requirements.txt`; other dependencies are not all pinned to exact versions.

### 1. Clone the Repository

```bash
git clone https://github.com/Gloking-Glory/Fuel-Optimizer.git
cd Fuel-Optimizer
```

### 2. Create a Virtual Environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

macOS or Linux:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project root using `.env.example` as a reference.

Example:

```env
DEBUG=True
SECRET_KEY=replace-this-with-a-local-secret
ALLOWED_HOSTS=localhost,127.0.0.1

ROUTING_API_BASE_URL=https://valhalla1.openstreetmap.de
ROUTING_API_TIMEOUT_SECONDS=15

FUEL_STATIONS_FILE=fuel_optimizer/data/fuel_stations.csv
FUEL_STATIONS_COORDINATES_FILE=fuel_optimizer/data/fuel_stations_geocoded.json

FUEL_TANK_CAPACITY_GALLONS=50
FUEL_EFFICIENCY_MPG=10
FUEL_INITIAL_GALLONS=25

FUEL_STATION_ROUTE_TOLERANCE_MILES=5

GEOCODING_API_BASE_URL=https://api.mapbox.com/search/geocode/v6
GEOCODING_API_TOKEN=replace-with-your-mapbox-token
GEOCODING_API_TIMEOUT_SECONDS=20
```

Replace the placeholder secret and Mapbox token with valid values.

Do not commit `.env` files or API credentials.

### Environment Variables

| Variable | Purpose | Default |
|---|---|---|
| `DEBUG` | Enables Django debug mode | `False` |
| `SECRET_KEY` | Django secret key | Required |
| `ALLOWED_HOSTS` | Allowed Django hostnames | Localhost values in debug mode |
| `ROUTING_API_BASE_URL` | Valhalla routing endpoint | Public Valhalla URL |
| `ROUTING_API_TIMEOUT_SECONDS` | Routing request timeout | 15 |
| `FUEL_STATIONS_FILE` | Source CSV path | Project source CSV |
| `FUEL_STATIONS_COORDINATES_FILE` | Runtime geocoded JSON path | Project geocoded JSON |
| `FUEL_TANK_CAPACITY_GALLONS` | Vehicle tank capacity | 50 |
| `FUEL_EFFICIENCY_MPG` | Fuel efficiency | 10 |
| `FUEL_INITIAL_GALLONS` | Starting fuel | 25 |
| `FUEL_STATION_ROUTE_TOLERANCE_MILES` | Station distance from route | 5 |
| `GEOCODING_API_BASE_URL` | Mapbox geocoding endpoint | Mapbox Geocoding v6 |
| `GEOCODING_API_TOKEN` | Mapbox access token | Empty |
| `GEOCODING_API_TIMEOUT_SECONDS` | Geocoding request timeout | 20 |

### 5. Start the Development Server

```bash
python manage.py runserver
```

The API will be available at:

`http://127.0.0.1:8000`

Health check:

`http://127.0.0.1:8000/api/v1/health_check/`

Fuel optimization:

`http://127.0.0.1:8000/api/v1/fuel-optimization/`

### 6. Test the API

Windows PowerShell:

```powershell
$body = @{
    origin = "Houston, TX, USA"
    destination = "Baton Rouge, LA, USA"
} | ConvertTo-Json

Invoke-RestMethod `
    -Uri "http://127.0.0.1:8000/api/v1/fuel-optimization/" `
    -Method POST `
    -ContentType "application/json" `
    -Body $body
```

A successful response should contain route details, fuel calculations, and a list of selected stops.

## Testing

The project uses pytest, pytest-django, and respx.

### Run the Full Test Suite

```bash
python -m pytest
```

The test suite currently contains **128 tests**, covering the API, fuel optimizer, station loaders, route matching, geocoding, route calculation, and views.

### Run Django System Checks

```bash
python manage.py check
```

Expected output:

```text
System check identified no issues (0 silenced).
```

### Run a Specific Test Module

```bash
python -m pytest spotter_fuel_optimizer/tests/test_route_service.py
```

### Test Coverage

Automated tests cover:

- Fuel station CSV validation and loading
- Geocoded station JSON integrity
- Duplicate station ID rejection
- Geocoding success, provider failures, retries, and malformed responses
- Route service request format and response parsing
- Routing provider timeouts and HTTP failures
- Invalid route geometry and coordinate values
- Station-to-route spatial matching
- Fuel reachability and stop selection
- Fuel purchase quantities and cost calculations
- API request validation
- API success and error responses
- Health-check behavior and dataset availability

External HTTP services are mocked in service tests. The test suite does not depend on live Mapbox or Valhalla requests.

Use `python -m pytest` as the project test command. The tests are organized in a pytest-compatible test directory, so Django's default `python manage.py test` command does not discover the complete suite.

## Deployment

The API is deployed on Vercel.

**Application:** https://fuel-optimizer-usa.vercel.app/

**Health Check:** https://fuel-optimizer-usa.vercel.app/api/v1/health_check/?format=json

### Production Configuration

Configure the following in the deployment environment:

- `DEBUG=False`
- A secure Django `SECRET_KEY`
- `ALLOWED_HOSTS` containing the deployment hostname
- A valid Mapbox geocoding token
- The routing provider URL and timeout
- Vehicle fuel settings
- The runtime geocoded station JSON path

The runtime station dataset must be included in the deployment or otherwise provided at the configured path.

The application requires the geocoded dataset to be available at runtime. The source CSV alone is not sufficient for route matching.

The Django settings enable production security options when debug mode is disabled, including HTTPS redirect, secure session and CSRF cookies, and content-type protection.

### Deployment Verification

After deployment, verify:

1. The health endpoint returns HTTP 200.
2. The health response reports the station dataset as available.
3. The reported station count matches the deployed runtime dataset.
4. A valid short-to-medium route request succeeds.
5. A route requiring a fuel stop returns a valid stop and fuel calculation.
6. Invalid requests return appropriate validation errors.
7. Provider failures are handled without exposing unhandled exceptions.

A successful health check confirms application and dataset availability, not full external provider readiness or geographic station coverage.

## Limitations and Future Considerations

### Limited Station Coverage

The current geocoded dataset contains 487 stations out of approximately 8,151 source records.

Routes in areas with limited geocoded coverage may not have a feasible fuel stop plan, even if suitable real-world stations exist.

Expanding geographic coverage requires a reliable and legally usable source of station coordinates and a repeatable data preparation process.

### Station Coordinates and Detours

Station matching uses a 5-mile straight-line tolerance from the route.

The application does not calculate a separate driving detour to each station. A station within the configured tolerance may require more driving distance than the straight-line distance suggests, and access restrictions for trucks are not currently modeled.

### Fuel Prices

Fuel prices are read from the supplied dataset and are not retrieved live during route optimization.

Prices may become outdated and may not reflect the price available when a driver reaches the station.

### Fuel Consumption Model

Fuel efficiency is constant at the configured MPG value.

The current model does not account for changing fuel consumption due to:

- Vehicle load
- Terrain and elevation
- Traffic and congestion
- Weather conditions
- Speed and driving behavior
- Idle time

### Optimization Strategy

The current fuel-stop selection is a cost-aware heuristic.

It considers station prices, reachability, remaining fuel, and tank capacity, but it does not guarantee the globally lowest possible fuel cost across all feasible station combinations.

### Routing Provider Limits

The default public Valhalla service can reject long routes because of provider-side distance limits.

A provider failure is returned as an API error. The application does not automatically split a route into arbitrary segments and combine them into a potentially inaccurate journey.

For production-scale use, consider a routing provider or self-hosted routing service with suitable limits and operational guarantees.

### Data Licensing and Reproducibility

The runtime station JSON is a prepared data snapshot included in the current branch.

The full geocoding and duplicate-audit preparation workflow is not included in the merged application branch. Recreating the dataset requires a separate preprocessing workflow and a valid source of station coordinates.

Confirm the applicable source-data and geocoding-provider terms before using or redistributing the data beyond the assessment context.

### Production Improvements

Potential future improvements include:

- Expanding and validating station coordinate coverage
- Automating a repeatable dataset preparation pipeline
- Adding data freshness and provenance tracking
- Modeling actual station driving detours
- Incorporating truck access and vehicle-specific constraints
- Improving route provider resilience and long-route support
- Evaluating globally optimal fuel stop algorithms
- Adding integration monitoring and operational metrics
- Adding broader live-provider and deployment smoke tests

These are future considerations and are not represented as implemented features.

## Author

### Glory Ayanwola

- GitHub: [https://github.com/Gloking-Glory)
- LinkedIn: [https://linkedin.com/in/ayanwola-glory)
