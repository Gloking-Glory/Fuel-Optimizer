# Fuel Optimizer USA

A Django REST API that calculates a driving route across the United States and recommends fuel stops to reduce total refueling cost while keeping the vehicle within its fuel capacity and range.

**Live API:** [https://fuel-optimizer-usa.vercel.app/]

**Health Check:** [https://fuel-optimizer-usa.vercel.app/api/v1/health_check/?format=json]

**Repository:** [https://github.com/Gloking-Glory/Fuel-Optimizer]

## Overview

Fuel Optimizer helps plan fuel-efficient road trips by combining route calculation, fuel station data, and fuel stop optimization.

Given an origin and destination in the United States, the API:

1. Resolves the locations into geographic coordinates.
2. Calculates a driving route and retrieves its distance, duration, and geometry.
3. Loads fuel station records containing prices and geographic coordinates.
4. Identifies stations located close to the calculated route.
5. Determines feasible refueling stops based on the vehicle's fuel capacity and remaining fuel.
6. Selects fuel purchases based on station prices and the distance to subsequent stations.
7. Returns the route, recommended stops, fuel purchases, and estimated total fuel cost.

The application is built with Django and Django REST Framework. It uses external services for geocoding and routing, while fuel station matching and fuel optimization are performed locally.

## Features

- US city and address geocoding
- Driving route calculation through Valhalla
- Fuel station data loading and validation
- Geospatial matching of fuel stations to a route
- Fuel stop optimization based on vehicle capacity and fuel efficiency
- Fuel price and purchase cost calculations
- Structured REST API responses
- Error handling for invalid inputs, provider failures, missing station data, and infeasible fuel plans
- Health-check endpoint for deployment monitoring
- Automated tests using pytest, pytest-django, and respx

## Technology Stack

- Python
- Django
- Django REST Framework
- HTTPX
- Shapely
- PyProj
- pytest
- pytest-django
- respx

## Fuel and Vehicle Assumptions

The optimization uses the following vehicle configuration:

| Parameter | Value |
|---|--- : |
| Fuel tank capacity | 50 gallons |
| Fuel efficiency | 10 miles per gallon |
| Starting fuel | 25 gallons |
| Starting tank level | Half full |
| Maximum full-tank range | 500 miles |
| Fuel station route tolerance | 5 miles |

The vehicle begins the journey with half a tank of fuel. Fuel purchases are made as needed to continue the route, with station prices and future reachability considered when selecting refueling stops.

The vehicle does not need to arrive at the destination with a full tank. Fuel remaining at the destination is calculated from the route distance and the fuel purchased along the way.

## External Services

### Mapbox Geocoding

Mapbox is used to resolve origin and destination addresses into coordinates.

The API restricts user-location geocoding to the United States.

A valid Mapbox access token is required for geocoding requests.

### Valhalla Routing

Valhalla is used to calculate driving routes between the resolved coordinates.

The routing service provides route distance, duration, and geometry. Route geometry is represented as longitude and latitude coordinate pairs.

The default routing service URL is:

`https://valhalla1.openstreetmap.de`

This is a public routing service, so availability and response times depend on the provider.

## Fuel Station Data

The project uses a fuel station dataset containing station details and retail fuel prices.

The original CSV dataset is located at:

`data/fuel_stations.csv`

The CSV contains the following required columns:

- `OPIS Truckstop ID`
- `Truckstop Name`
- `Address`
- `City`
- `State`
- `Rack ID`
- `Retail Price`

The loader validates the dataset, skips records without valid station IDs or prices, and retains one record per station ID.

### Geocoded Station Dataset

The fuel optimization API uses a separate pre-geocoded station dataset:

`data/fuel_stations_geocoded.json`

This dataset contains station information together with latitude and longitude coordinates. The API loads this dataset at request time to match fuel stations to the calculated route.

The original CSV and the geocoded JSON file serve different purposes:

- `FUEL_STATIONS_FILE` points to the original CSV.
- `FUEL_STATIONS_COORDINATES_FILE` points to the JSON dataset used by the optimization API.

The CSV alone does not provide the coordinates required by the runtime route-matching process. Ensure the geocoded JSON dataset is available in the local or deployed environment before making fuel optimization requests.

If the runtime dataset is missing or invalid, the API returns `503 Service Unavailable`.

## API Documentation

### Base URL

Local development:

`http://127.0.0.1:8000`

Production:

`https://fuel-optimizer-usa.vercel.app`

### Health Check

**GET** `/api/v1/health_check/`

Checks whether the Django API is responding.

Example:

```bash
curl "https://fuel-optimizer-usa.vercel.app/api/v1/health_check/?format=json"
```

Successful response:

```json
{
  "status": "healthy",
  "service": "spotter-fuel-optimizer"
}
```

The endpoint returns HTTP `200 OK` when the application is responding.

The health check verifies application availability. It does not verify that the geocoding provider, routing provider, or fuel station dataset is ready to process an optimization request.

### Fuel Optimization

**POST** `/api/v1/fuel-optimization/`

Calculates a route and returns a fuel stop plan.

#### Request

Content-Type: `application/json`

```json
{
  "origin": "Dallas, TX",
  "destination": "Los Angeles, CA"
}
```

Both fields are required and accept city names or address strings.

#### Example cURL Request

```bash
curl -X POST \
  "https://fuel-optimizer-usa.vercel.app/api/v1/fuel-optimization/" \
  -H "Content-Type: application/json" \
  -d '{
    "origin": "Dallas, TX",
    "destination": "Los Angeles, CA"
  }'
```

#### Successful Response

The response includes the resolved input locations, route details, fuel calculations, and recommended stops.

```json
{
  "origin": "Dallas, TX",
  "destination": "Los Angeles, CA",
  "route": {
    "distance_miles": 1435.0,
    "duration_seconds": 78000.0,
    "geometry": [
      [-97.7431, 32.7767],
      [-98.0, 31.0]
    ]
  },
  "fuel": {
    "starting_gallons": "25",
    "ending_gallons": "10",
    "total_cost": "120.00"
  },
  "stops": [
    {
      "station_id": "123",
      "name": "Example Truck Stop",
      "address": "123 Main Street",
      "city": "Example City",
      "state": "TX",
      "price_per_gallon": "3.50",
      "route_position_miles": 400.0,
      "distance_to_route_miles": 1.2,
      "gallons_to_purchase": "20",
      "fuel_cost": "70.00"
    }
  ]
}
```

*The values above are illustrative and do not represent a live optimization result.*

#### Response Fields

| Field | Description |
| --- | --- |
| `origin` | Submitted origin location |
| `destination` | Submitted destination location |
| `route.distance_miles` | Total driving route distance in miles |
| `route.duration_seconds` | Estimated route duration in seconds |
| `route.geometry` | Route coordinates in `[longitude, latitude]` order |
| `fuel.starting_gallons` | Fuel available at the start |
| `fuel.ending_gallons` | Estimated fuel remaining at the destination |
| `fuel.total_cost` | Total cost of fuel purchased during the trip |
| `stops` | Recommended refueling stops |

Each stop includes station identification and location details, price per gallon, position along the route, distance from the route, gallons to purchase, and fuel cost.

### Error Responses

| HTTP Status | Meaning |
| --- | --- |
| `400 Bad Request` | Invalid request or location could not be resolved |
| `422 Unprocessable Entity` | No feasible fuel optimization plan could be calculated |
| `502 Bad Gateway` | Geocoding or routing provider failed |
| `503 Service Unavailable` | Fuel station dataset is missing or invalid |

Error responses contain an `error` field describing the issue. Serializer validation errors are returned as field-specific validation details.

## Local Development

### Requirements

- Python
- pip
- A Mapbox access token
- Access to a Valhalla routing service
- The fuel station CSV dataset
- The geocoded station JSON dataset for successful optimization requests

The project was developed and tested with Python 3.15.2 and Django 6.1.4.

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

Example configuration:

```env
DEBUG=True
SECRET_KEY=replace-this-with-a-local-secret
ALLOWED_HOSTS=localhost,127.0.0.1

ROUTING_API_BASE_URL=https://valhalla1.openstreetmap.de
ROUTING_API_TIMEOUT_SECONDS=15

FUEL_STATIONS_FILE=data/fuel_stations.csv
FUEL_STATIONS_COORDINATES_FILE=data/fuel_stations_geocoded.json

FUEL_TANK_CAPACITY_GALLONS=50
FUEL_EFFICIENCY_MPG=10
FUEL_INITIAL_GALLONS=25

FUEL_STATION_ROUTE_TOLERANCE_MILES=5

GEOCODING_API_BASE_URL=https://api.mapbox.com/search/geocode/v6
GEOCODING_API_TOKEN=replace-with-your-mapbox-token
GEOCODING_API_TIMEOUT_SECONDS=10
```

Replace the placeholder secret and Mapbox token with valid local values.

Do not commit `.env` files or real API credentials to source control.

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

## Testing

The project uses pytest, pytest-django, and respx to test application behavior and mock external HTTP requests.

Run the full test suite:

```bash
python -m pytest
```

Run Django system checks:

```bash
python manage.py check
```

Run a specific test module:

```bash
python -m pytest spotter_fuel_optimizer/tests/test_fuel_optimization_api.py
```

Tests cover fuel station data loading, geocoding, route calculation, station matching, fuel optimization, API responses, health checks, validation, and provider or dataset error handling.

External provider calls are mocked in service tests so tests do not depend on live geocoding or routing services.

## Deployment

The API is deployed on Vercel:

**Application:** [https://fuel-optimizer-usa.vercel.app/]

**Health Check:** [https://fuel-optimizer-usa.vercel.app/api/v1/health_check/?format=json]

The deployed health-check endpoint has been verified to return a healthy response.

For fuel optimization to work in deployment, ensure the production environment has the required configuration, Mapbox credentials, and access to the geocoded station dataset.

## Author

### Glory Ayanwola

[LinkedIn](https://linkedin.com/in/ayanwola-glory) · [GitHub](https://github.com/Gloking-Glory)
