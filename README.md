# Manufacturing Data Pipeline

## Project Overview

An end-to-end data engineering project designed to automate the
extraction, transformation, validation, and loading of manufacturing
data into a centralized PostgreSQL database.

The project aims to transform fragmented operational data into
reliable, structured, and traceable information, enabling
data-driven decision-making and manufacturing performance analysis.

The pipeline will support the calculation of Overall Equipment
Effectiveness (OEE) and its three components: Availability,
Performance, and Quality.

## Business Problem

Manufacturing operations often generate large volumes of data
distributed across spreadsheets, production records, and
independent information systems.

This fragmentation increases manual processing, limits data
consistency, and delays operational decision-making. Valuable
production information may remain underutilized, resulting in
inefficient use of time and resources.

This project addresses these challenges through an automated
ETL pipeline designed to:

- Integrate manufacturing data from multiple sources.
- Reduce repetitive manual data processing.
- Improve data quality, consistency, and traceability.
- Centralize operational performance indicators.
- Support the identification of production losses and bottlenecks.
- Enable continuous improvement through reliable analytics.

## Architecture

The project follows a modular ETL architecture, separating
data ingestion, transformation, validation, storage, and
analytical consumption.

```mermaid
flowchart TD
    A[Production Data] --> D[Extract]
    B[Downtime Data] --> D
    C[Quality Data] --> D
    D --> E[Transform and Validate]
    E --> F[Load]
    F --> G[(PostgreSQL)]
    G --> H[SQL Analytics]
    H --> I[Power BI Dashboard]
```

The proposed architecture consists of five main layers:

1. **Data Sources:** Synthetic manufacturing datasets.
2. **Data Processing:** Python-based ETL and data validation.
3. **Data Storage:** Centralized PostgreSQL database.
4. **Analytics:** SQL-based manufacturing KPI calculations.
5. **Visualization:** Interactive Power BI dashboards.

Cross-cutting components include logging, automated testing,
version control, and continuous integration.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Core programming language |
| Pandas | Data extraction and transformation |
| NumPy | Numerical processing |
| PostgreSQL | Relational database management |
| SQLAlchemy | Database abstraction and connectivity |
| psycopg | PostgreSQL database driver |
| SQL | Data modeling and analytical queries |
| python-dotenv | Environment configuration |
| Pytest | Automated testing |
| Ruff | Python linting and code quality |
| Git | Version control |
| GitHub | Remote repository and collaboration |
| GitHub Actions | Continuous integration |
| Power BI | Manufacturing performance visualization |

## Repository Structure

```text
manufacturing-data-pipeline/
├── data/
│   ├── raw/                 # Original synthetic datasets
│   └── processed/           # Transformed and validated data
├── docs/                    # Technical documentation
├── sql/                     # Database schemas and analytical queries
├── src/                     # Python pipeline modules
├── tests/                   # Automated tests
├── .env.example             # Environment configuration template
├── .gitattributes           # Git line ending normalization
├── .gitignore               # Git exclusion rules
├── requirements.txt         # Runtime dependencies
├── requirements-dev.txt     # Development dependencies
├── PROJECT_STATE.md         # Persistent project status
└── README.md                # Project documentation
```

The repository follows a modular structure to ensure separation
of concerns, maintainability, testability, and reproducibility.

Raw data is preserved to support traceability, auditing, and
reprocessing without modifying the original datasets.



## Getting Started

### Prerequisites

- Python 3.12
- PostgreSQL 18
- Git
- PowerShell (Windows)
- Visual Studio Code (recommended)

### 1. Clone the repository

```powershell
git clone https://github.com/kacog/manufacturing-data-pipeline.git
cd manufacturing-data-pipeline
```

### 2. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

For runtime environments:

```powershell
python -m pip install -r requirements.txt
```

For development environments:

```powershell
python -m pip install -r requirements-dev.txt
```

The development requirements automatically include the
runtime dependencies.

### 4. Verify the environment

```powershell
python --version
python -m pip check
```

For development environments, also verify:

```powershell
python -m pytest --version
python -m ruff --version
```

### 5. Configure environment variables

Create a local configuration file from the provided template:

```powershell
Copy-Item .env.example .env
```

Update the database connection parameters according to your
local PostgreSQL configuration.

Never commit credentials or sensitive configuration files
to the repository.

## Data Sources

The project will use reproducible synthetic manufacturing
datasets representing realistic industrial operations.

| Dataset | Description |
|---|---|
| production.csv | Production orders, machines, products, shifts, quantities, and production times. |
| downtime.csv | Equipment downtime events, durations, reasons, and classifications. |
| quality.csv | Production quality records, rejected units, and defect types. |

No confidential or proprietary manufacturing data will be used.

## Data Quality & Testing

The pipeline will implement data quality controls to ensure
the reliability, consistency, and traceability of manufacturing data.

Planned controls include:

- Schema and data type validation.
- Missing value detection.
- Duplicate record identification.
- Referential integrity validation.
- Business rule validation.
- Record count reconciliation.
- Automated testing with Pytest.
- Static code analysis with Ruff.
- Continuous integration with GitHub Actions.

## Project Status

Current phase: Sprint 02 - Synthetic Data Generation.

- [x] Development environment configuration
- [x] Local Git repository initialization
- [x] Dependency management
- [x] Repository structure
- [x] Initial repository publication
- [ ] Synthetic data generation
- [ ] Relational data modeling
- [ ] Data extraction
- [ ] Data transformation and validation
- [ ] PostgreSQL data loading
- [ ] Manufacturing KPI calculations
- [ ] Logging and idempotency
- [ ] Automated testing and CI
- [ ] Power BI dashboard

This project is under active development.
