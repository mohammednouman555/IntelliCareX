# IntelliCareX

IntelliCareX is a multi-hospital healthcare operations and intelligence platform designed to improve hospital resource management, operational visibility, demand forecasting, and emergency response.

The platform combines hospital management workflows, AI-powered analytics, explainable decision support, Digital Twin capabilities, multi-hospital simulation, and network surge resilience into a unified system.

## Technology Stack

### Backend
- Python
- FastAPI
- SQLAlchemy
- Alembic
- PostgreSQL
- Pydantic

### Frontend
- React
- TypeScript
- Vite
- HTML5
- CSS3

### AI and Analytics
- Demand forecasting
- Workforce optimization
- Explainable AI
- Decision support
- Scenario analysis
- Digital Twin simulation

## Core Features

### 1. Hospital Operations Management
- Patient management
- Department management
- Staff management
- Bed management
- Appointment scheduling
- Patient admissions
- Hospital operational dashboards

### 2. Multi-Hospital Management
- Support for multiple hospitals.
- Hospital-specific operational data.
- Hospital-scoped access control.
- Cross-hospital resource visibility for authorized administrators.
- Hospital-level operational monitoring.

### 3. Resource Management
- Medical equipment inventory.
- Supplies and consumables inventory.
- Pharmacy stock management.
- Resource quantity tracking.
- Resource availability and operational status.
- Backend-persisted resource records.

### 4. Appointment and Workforce Management
- Appointment scheduling and validation.
- Appointment overlap prevention.
- Staff shift management.
- Staff leave management.
- Workforce availability monitoring.

### 5. AI-Powered Forecasting
- Hospital demand forecasting.
- Workforce demand analysis.
- Operational trend analysis.
- Forecasting-based decision support.

### 6. Explainable AI and Decision Support
- Explainable AI capabilities.
- Operational recommendations.
- Decision-support services.
- Analytical insights for hospital operations.

### 7. Digital Twin and Scenario Analysis
- Digital representation of hospital operations.
- Scenario creation and comparison.
- Operational impact analysis.
- Simulation-oriented decision support.

### 8. Multi-Hospital Simulation
- Persisted simulation clock.
- Simulation event processing.
- Patient and appointment generation.
- Admission and bed-state updates.
- Staff shift simulation.
- Hospital-specific simulation runs.
- Event idempotency and replay support.

### 9. Network Surge Resilience
- Multi-hospital surge management.
- Network-level resource coordination.
- Surge decision tracking.
- Recovery monitoring.
- Operational resilience support.

### 10. FHIR Integration
- FHIR-oriented patient integration capabilities.

## Project Structure

```text
IntelliCareX/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── main.py
│   │
│   ├── tests/
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── ...
│   │
│   ├── package.json
│   └── vite.config.ts
│
├── docs/
│   ├── simulation.md
│   └── network-surge-resilience.md
│
├── alembic.ini
├── .env.example
├── .gitignore
└── README.md
```

## Development Setup

### Prerequisites

Install the following:

- Python 3.12 or compatible version.
- Node.js and npm.
- PostgreSQL.
- Git.

### 1. Clone the Repository

```bash
git clone https://github.com/mohammednouman555/IntelliCareX.git
cd IntelliCareX
```

### 2. Configure Environment Variables

Create a local environment file using the example:

```bash
copy .env.example .env
```

On Linux/macOS:

```bash
cp .env.example .env
```

Update the database connection, application secret, and other required configuration values.

Never commit `.env` or expose database credentials and application secrets.

### 3. Set Up the Backend

From the project root:

```powershell
cd backend

python -m venv .venv

.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
```

Start the backend:

```powershell
uvicorn app.main:app --reload
```

The backend development server normally runs at:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

### 4. Set Up the Frontend

Open another terminal:

```powershell
cd frontend

npm install

npm run dev
```

The Vite development server normally runs at:

```text
http://localhost:5173
```

### 5. Frontend Commands

Run these commands from the `frontend` directory:

```bash
npm run dev
```

Start the development server.

```bash
npm run build
```

Create a production build.

```bash
npm run lint
```

Run frontend linting.

TypeScript validation:

```bash
npx tsc --noEmit
```

## Database and Migrations

IntelliCareX uses PostgreSQL for persistent application data and Alembic for database schema migrations.

Important guidelines:

- Configure the intended development or test database before running the application.
- Do not point development or automated tests at a production database.
- Review migrations before applying them.
- Take appropriate backups before modifying important databases.
- Do not run database reset or seed scripts against an existing operational database.
- Database-writing tests should use an isolated test database.

The application has a separate test database configuration. Keep test and development database credentials separate.

## Authentication and Authorization

IntelliCareX uses authenticated API requests and role-based access control.

Supported application roles include:

- `Admin`
- `HospitalAdmin`
- `Doctor`
- `Nurse`
- `Receptionist`

Authorization principles:

- `Admin` has global administrative access.
- Hospital-scoped roles are restricted to their assigned hospital.
- Operational records are validated against hospital ownership.
- Cross-hospital relationships are restricted.
- Department, patient, doctor, bed, and admission assignments undergo relationship validation.

Hospital authorization must be derived from the authenticated user context rather than trusting arbitrary hospital identifiers supplied by clients.

## Testing and Validation

The backend includes unit and integration tests covering important application services and workflows.

Run backend tests from the project root:

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path

.\backend\.venv\Scripts\python.exe -m pytest .\backend\tests -v
```

Run frontend TypeScript validation:

```powershell
cd frontend

npx tsc --noEmit
```

Run the frontend production build:

```powershell
npm run build
```

Database integration tests require the appropriate test database configuration.

## Simulation and Network Surge Documentation

Additional technical documentation:

- [Simulation Documentation](docs/simulation.md)
- [Network Surge Resilience Documentation](docs/network-surge-resilience.md)

These documents describe module-specific behavior, implementation details, and known limitations.

## Current Development Considerations

- IntelliCareX is a portfolio-scale development project, not a certified clinical or production hospital information system.
- AI forecasts and decision-support outputs should be treated as analytical assistance, not autonomous clinical decisions.
- Simulation workers require appropriate external process supervision and restart configuration.
- Database migrations should be reviewed and applied deliberately.
- Operational and test data must remain appropriately isolated.
- Authentication, authorization, and hospital-level data isolation must be maintained across new features.

## Project Objective

The objective of IntelliCareX is to demonstrate how modern backend engineering, frontend development, database architecture, AI analytics, simulation, and distributed hospital resource coordination can work together to support intelligent healthcare operations.

The project emphasizes modular architecture, secure multi-hospital data management, operational intelligence, and extensible system design.
