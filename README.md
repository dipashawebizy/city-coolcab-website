# City Coolcab — Cab Booking Platform

A web-based cab booking platform designed to simplify airport transfers, local travel, and outstation journeys. The project combines a responsive booking interface with a Django backend and third-party cab service API integration.

## Overview

City Coolcab provides customers with a straightforward way to explore cab services, check fares, and submit booking or travel enquiries.

The platform supports three primary booking categories:

- **Airport Transfers** — Cab services for airport pickup and drop.
- **Local Travel** — In-city cab bookings.
- **Outstation Travel** — Intercity and long-distance journeys.

## Tech Stack

### Frontend
- HTML5
- CSS3
- JavaScript

### Backend
- Python
- Django
- Django REST Framework

### Integrations & Data
- Third-party cab service API (Pronto)
- Excel-based enquiry/submission logging
- OpenAPI documentation (JSON and YAML)

## Project Structure

```text
coolcab/
│
├── backend/
│   ├── apps/
│   │   ├── authentication/
│   │   └── bookings/
│   │
│   ├── config/
│   ├── services/
│   │   ├── excel_logger.py
│   │   ├── middleware.py
│   │   └── pronto_client.py
│   │
│   ├── data/
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env.example
│   └──
│
├── openapi (1)/
│   └── openapi/
│       ├── consumer-app-api.json
│       └── consumer-app-api.yaml
│
├── index 2.html
└── .gitignore
```

## Getting Started

### Prerequisites

Make sure you have the following installed:

- Python 3.10+
- pip
- Git

### 1. Clone the repository

```bash
git clone https://github.com/dipashawebizy/city-coolcab-website.git
cd city-coolcab
```

### 2. Set up the backend environment

```bash
cd backend

python -m venv venv
```

Activate the virtual environment:

**Windows:**
```bash
venv\Scripts\activate
```

**macOS/Linux:**
```bash
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file inside the `backend/` directory using `.env.example` as a reference.

Add the required API credentials and configuration values.

Do not commit your `.env` file or expose secret credentials publicly.

### 5. Run database migrations

```bash
python manage.py migrate
```

### 6. Start the Django development server

```bash
python manage.py runserver
```

The backend will be available at:

`http://127.0.0.1:8000/`

### 7. Run the frontend

Open `index.html` in your browser or serve the project using a local development server.

## API Documentation

The repository includes OpenAPI specifications in both formats:

- `consumer-app-api.yaml`
- `consumer-app-api.json`

These files document the integrated cab service API and can be opened using tools such as Swagger Editor or Swagger UI.

## Environment & Security

- API credentials are configured through environment variables.
- Sensitive configuration files are excluded from version control.
- Customer submission data and local database files should not be committed to the repository.

## Project Status

The project is under development. Features and integrations may evolve as the booking workflow and backend services are refined.

## License

This project is proprietary. All rights reserved.