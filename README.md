# Fuel Optimizer USA

A Django REST API that calculates driving routes across the United States and recommends fuel stops to reduce refueling costs while respecting vehicle fuel capacity, efficiency, and range.

**Live Application:** [Fuel Optimizer USA](https://fuel-optimizer-usa.vercel.app/)

**Health Check:** [Health Check Endpoint](https://fuel-optimizer-usa.vercel.app/api/v1/health_check/?format=json)

**Repository:** [GitHub](https://github.com/Gloking-Glory/Fuel-Optimizer)

## Overview

Fuel Optimizer helps drivers plan cost-effective road trips by combining address geocoding, driving route calculation, fuel station data, and fuel stop optimization.

Given an origin and destination in the United States, the API:

1. Geocodes the origin and destination into geographic coordinates.
2. Calculates a driving route using Valhalla.
3. Retrieves route distance, duration, and geometry.
4. Loads fuel station records containing station details, prices, and geographic coordinates.
5. Identifies fuel stations located near the calculated route.
6. Evaluates feasible refueling stops based on the vehicle's fuel capacity and remaining fuel.
7. Determines fuel purchase quantities and selects suitable stations based on fuel prices and onward reachability.
8. Returns route details, recommended fuel stops, fuel purchases, estimated fuel cost, and remaining fuel.

The application uses Django and Django REST Framework. External services handle geocoding and routing, while fuel station matching and fuel optimization are performed locally.

## Features

- US city and address geocoding
- Driving route calculation through Valhalla
- Fuel station CSV data loading and validation
- Pre-geocoded fuel station dataset generation
- Resumable station geocoding preprocessing
- Geospatial matching of fuel stations to a route
- Fuel stop optimization based on vehicle capacity and fuel efficiency
- Fuel purchase quantity calculation
- Fuel price and total cost estimation
- Structured REST API responses
- API validation and error handling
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

The vehicle begins the journey with half a tank of fuel.

Fuel purchases are made as needed to continue the route, considering station prices, tank capacity, remaining fuel, and the distance to subsequent stations.

The vehicle does not need to arrive at its destination with a full tank. The remaining fuel is calculated from the starting fuel and fuel purchased during the journey, minus fuel consumed.

## External Services

### Mapbox Geocoding

Mapbox is used to resolve origin and destination addresses into geographic coordinates.

The API restricts user-location geocoding to the United States.

A valid Mapbox access token is required for geocoding requests.

The application handles geocoding errors, provider failures, malformed responses, and request timeouts.

### Valhalla Routing

Valhalla calculates driving routes between resolved geographic coordinates.

The routing service provides:

- Route distance
- Estimated route duration
- Route geometry

Route geometry is represented as coordinate pairs in `[longitude, latitude]` order.

The default routing service URL is:

`https://valhalla1.openstreetmap.de`

This is a public routing service. Availability, response times, and routing results depend on the provider.

## Fuel Station Data

The project uses a fuel station dataset containing station details and retail fuel prices.

The original CSV dataset is located at:

`fuel_optimizer/data/fuel_stations.csv`

The CSV contains the following required columns:

- `OPIS Truckstop ID`
- `Truckstop Name`
- `Address`
- `City`
- `State`
- `Rack ID`
- `Retail Price`

The station loader validates the dataset, skips records with missing station IDs or invalid prices, and retains one record per station ID.

When duplicate station IDs have different valid prices, the loader retains the cheapest valid price while preserving the station details.

### Geocoded Station Dataset

The fuel optimization API uses a separate pre-geocoded station dataset:

`fuel_optimizer/data/fuel_stations_geocoded.json`

This dataset contains fuel station details together with geographic coordinates.

The optimization API loads this dataset to match fuel stations to the calculated route. It does not geocode every station during an optimization request.

The CSV and JSON files serve different purposes:

- `FUEL_STATIONS_FILE` points to the original CSV source dataset.
- `FUEL_STATIONS_COORDINATES_FILE` points to the generated JSON dataset used by the optimization API.

The CSV does not contain the geographic coordinates required for route matching. The JSON dataset must be generated and available before the fuel optimization endpoint can successfully process requests.

If the runtime dataset is missing or invalid, the API returns `503 Service Unavailable`.

## Station Data Preprocessing

The project includes a Django management command that geocodes the fuel station dataset and generates the JSON file required by the optimization API.

### Run Preprocessing

From the project root:

```powershell
python manage.py preprocess_fuel_stations
```

The command:

1. Loads and validates the source CSV.
2. Reads any previously generated geocoded station records.
3. Reuses existing valid coordinates instead of geocoding the same stations again.
4. Geocodes stations that do not yet have coordinates.
5. Saves successful station records to the generated JSON dataset.
6. Writes unresolved station information to a separate JSON file after a completed run.

### Generated Files

Successful geocoded station data:

`fuel_optimizer/data/fuel_stations_geocoded.json`

Unresolved station information:

`fuel_optimizer/data/fuel_stations_unresolved.json`

The generated dataset contains station details, prices, latitude, and longitude.

### Resuming Preprocessing

The preprocessing command supports resuming from previously generated geocoded records.

If the command is interrupted, it saves successful records before exiting. Run the same command again to continue processing stations that have not yet been geocoded.

The command periodically saves checkpoints to reduce the amount of progress lost if preprocessing is interrupted.

Geocoding depends on the external provider's availability and response times. Some station addresses may remain unresolved because of provider failures, timeouts, or invalid address data.

The generated dataset should be checked before deployment to ensure it contains enough valid station records for route matching and optimization.

## API Documentation

### Base URLs

Local development:

`http://127.0.0.1:8000`

Production:

`https://fuel-optimizer-usa.vercel.app`

### Health Check

**GET** `/api/v1/health_check/`

Checks whether the Django application is responding.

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

The health check verifies that the application is responding and that the configured geocoded fuel station dataset can be loaded and validated.

It returns HTTP `200 OK` when both checks succeed, including the number of available station records.

If the dataset is missing or invalid, it returns `503 Service Unavailable` with an unhealthy status.

### Fuel Optimization

**POST** `/api/v1/fuel-optimization/`

Calculates a driving route and returns a fuel stop optimization plan.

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

The response includes the origin and destination, route details, fuel calculations, and recommended stops.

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

*This response is illustrative. Values and station details do not represent a live optimization result.*

#### Response Fields

| Field | Description |
| --- | --- |
| `origin` | Submitted origin location |
| `destination` | Submitted destination location |
| `route.distance_miles` | Total driving route distance in miles |
| `route.duration_seconds` | Estimated route duration in seconds |
| `route.geometry` | Route geometry as `[longitude, latitude]` coordinate pairs |
| `fuel.starting_gallons` | Fuel available at the beginning of the trip |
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
- The generated geocoded station JSON dataset for successful optimization requests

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

FUEL_STATIONS_FILE=fuel_optimizer/data/fuel_stations.csv
FUEL_STATIONS_COORDINATES_FILE=fuel_optimizer/data/fuel_stations_geocoded.json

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

### 5. Generate the Geocoded Station Dataset

```powershell
python manage.py preprocess_fuel_stations
```

This command generates the station coordinate dataset required by the optimization API.

It may take time to complete because it relies on external geocoding requests.

### 6. Start the Development Server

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

Tests cover:

- Fuel station CSV loading and validation
- Geocoding request handling and provider errors
- Route calculation and invalid route data
- Fuel station preprocessing and checkpoint behavior
- Route station matching
- Fuel stop optimization
- API success and validation responses
- API error handling for provider and dataset failures
- Health-check endpoint behavior

External provider calls are mocked in service tests so tests do not depend on live geocoding or routing services.

## Deployment

The API is deployed on Vercel.

**Application:** [Fuel Optimizer USA](https://fuel-optimizer-usa.vercel.app/)

**Health Check:** [Health Check Endpoint](https://fuel-optimizer-usa.vercel.app/api/v1/health_check/?format=json)

The deployed health-check endpoint has been verified to return a healthy response.

### Production Requirements

For fuel optimization requests to work successfully in deployment, ensure that:

- Required environment variables are configured in Vercel.
- The production Mapbox token is valid.
- The routing provider is accessible.
- The generated geocoded station dataset is included in the deployment and can be read by the application.
- The station dataset is valid and contains usable station records.

The health check confirms that the application is responding, but it does not confirm that all external services or runtime data dependencies are ready.

## Author

### Glory Ayanwola

[LinkedIn](https://linkedin.com/in/ayanwola-glory) · [GitHub](https://github.com/Gloking-Glory)
