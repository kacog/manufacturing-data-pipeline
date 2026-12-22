# Project State

## Project Information

- Project: Manufacturing Data Pipeline
- Current Sprint: 02 - Synthetic Data Generation
- Deliverable: DE-002 - Synthetic Datasets
- Status: In Progress
- Last Updated: 2026-12-14

## Completed Activities

- [x] Development tools verification
- [x] Local Git repository initialization
- [x] Python virtual environment configuration
- [x] Runtime and development dependency management
- [x] Dependency compatibility verification
- [x] Git exclusion rules configuration
- [x] Repository directory structure
- [x] Initial README documentation
- [x] Environment configuration template
- [x] Clean environment reproducibility validation
- [x] Initial Git commit
- [x] Remote repository publication
- [x] Independent repository and commit verification
- [x] DE-001 deliverable approved (96.05/100)
- [x] Sprint 01 completed
- [x] Sprint 02 activated in the Learning Hub

## Technical Environment

| Component | Version |
|---|---|
| Python | 3.12.10 |
| PostgreSQL | 18.6 |
| Pandas | 3.1.2 |
| SQLAlchemy | 2.1.10 |
| psycopg | 3.3.9 |
| Pytest | 9.2.0 |
| Ruff | 0.17.6 |

## Technical Decisions

- Use synthetic manufacturing data exclusively.
- Preserve original datasets separately from processed data.
- Follow a modular ETL architecture.
- Use PostgreSQL as the primary database.
- Separate runtime and development dependencies.
- Pin dependency versions for reproducibility.
- Keep credentials outside version control.
- Develop and validate components incrementally.
- Use free development tools and infrastructure.
- Use deterministic random number generation with seed 42.
- Use timezone-aware timestamps with America/Bogota.
- Preserve operational production dates for overnight shifts.
- Generate downtime events within production windows.
- Reject overlapping downtime candidates during generation.
- Limit downtime generation attempts and log incomplete generation.
- Validate data integrity using explicit data quality rules.
- Use Pytest fixtures and parametrization for automated testing.
- Verify simulation reproducibility through complete dataset comparisons.
- Aggregate downtime by production ID using dictionary-based lookups.
- Calculate operating time from planned time and accumulated downtime.
- Simulate bounded production performance using a seeded random generator.
- Use Fraction for exact decimal arithmetic in production calculations.
- Apply floor rounding only to final completed production quantities.
- Preserve original production records during data enrichment.
- Use independent seeded generators for reproducibility testing.
- Use mocking to isolate stochastic dependencies in integration tests.
- Stop pipeline execution when critical validation errors are detected.
- Calculate global availability using aggregated planned and operating time.

## Validation Status

| Validation | Status |
|---|---|
| Python environment | Passed |
| PostgreSQL connectivity | Passed |
| Dependency compatibility | Passed |
| Git ignore rules | Passed |
| Repository structure | Passed |
| README content review | Passed |
| Environment template review | Passed |
| Clean environment reproducibility | Passed |
| Initial commit verification | Passed |
| Remote repository verification | Passed |
| Production scheduling | Passed |
| Downtime generation | Passed |
| Downtime data quality validation | Passed |
| Positive and negative testing | Passed |
| Full simulation reproducibility | Passed |
| Downtime attempt limit and logging | Passed |
| Ruff linting and formatting | Passed |
| Downtime aggregation | Passed |
| Operating time calculation | Passed |
| Performance simulation | Passed |
| Production quantity calculation | Passed |
| Numerical precision validation | Passed |
| Production quantity integration | Passed |
| Input immutability | Passed |
| Production ID preservation | Passed |
| Theoretical production capacity validation | Passed |
| Full production simulation | Passed |
| Quality event generation | Passed |
| Quality event validation | Passed |
| Rejected unit aggregation | Passed |
| Quality temporal boundaries | Passed |
| Quality input immutability | Passed |
| Full dataset reproducibility | Passed |
| Automated tests | 143/143 Passed |
| Continuous integration | Pending |

Reproducibility validated on Windows with Python 3.12.10.
All 16 dependencies were successfully installed in an
independent virtual environment using cached packages.
Pip dependency checks completed without errors.

## Known Limitations

- Synthetic production, downtime and quality records are generated in memory.
- CSV dataset export has not been implemented.
- Intentional data quality defects have not been introduced.
- ETL modules have not been implemented.
- The project database schema has not been created.
- CI workflows remain pending.
- Comprehensive validation of simulation configurations remains pending.
- Cross-platform reproducibility has not been independently verified.
- Global performance and OEE calculations remain pending.

## Sprint 02 Progress

- [x] 2.1 Documentation synchronization
- [x] 2.2 Data Contract v0.1.0
- [x] 2.3.1 Simulation Configuration
- [x] 2.3.2 Master Data Generation
- [x] 2.3.3 Production Scheduling
- [x] 2.3.4 Downtime Generation
- [x] 2.3.5 Production Quantities
- [x] 2.3.6 Quality Events
- [ ] 2.3.7 CSV Export
- [ ] 2.4 Intentional Defects and Validation
- [ ] 2.5 Documentation and Technical Defense

### Latest Validation

- Validation date: 2026-12-22
- Simulation horizon: 90 days
- Random seed: 42
- Machines: 3
- Products: 10
- Shifts per day: 3
- Segments per shift: 2

### Production Metrics

- Production records: 1620
- Unique production IDs: 1620
- Enriched production records: 1620
- Total planned minutes: 388800
- Total planned machine hours: 6480
- Total units produced: 529813
- Average units per production record: 327.05
- Minimum units per production record: 135
- Maximum units per production record: 648
- Records with zero production: 0

### Downtime Metrics

- Downtime records: 2351
- Production records with downtime: 1203
- Total downtime minutes: 40480
- Total operating minutes: 348320
- Total operating machine hours: 5805.33
- Global availability: 89.59%
- Downtime validation errors: 0

### Quality Metrics

- Quality events: 2460
- Total rejected units: 10837
- Total good units: 518976
- Production records with rejections: 1228
- Production records without rejections: 392
- Global quality rate: 97.95%
- Global rejection rate: 2.05%
- Quality validation errors: 0

### Automated Testing

- Automated tests: 143 passed
- Previous test count: 79
- New quality validation tests: 40
- New quality generation tests: 23
- New full simulation integration tests: 1
- Test execution time: 15.45 seconds
- Ruff check: Passed
- Git diff check: Passed
- Production dataset reproducibility: Passed
- Downtime dataset reproducibility: Passed
- Quality dataset reproducibility: Passed
- Validation environment: Windows and Python 3.12.10
- Validation scope: Local execution and automated testing

### Data Quality Rules

| Rule | Validation | Status |
|---|---|---|
| DQ-003 | Accumulated downtime | Passed |
| DQ-005 | Non-negative rejected units | Passed |
| DQ-006 | Aggregated rejections within production | Passed |
| DQ-010 | Unique downtime and quality IDs | Passed |
| DQ-011 | Production foreign keys | Passed |
| DQ-012 | Required fields | Passed |
| DQ-013 | Timestamp sequence | Passed |
| DQ-014 | Production window boundaries | Passed |
| DQ-015 | Downtime overlap detection | Passed |
| Domain | Quality defect type catalog | Passed |
| Configuration | Downtime duration limits | Passed |
| Configuration | Quality generation limits | Passed |

### Quality Generation Decisions

- Generate zero to three quality events per production by default.
- Generate one to eight rejected units per event by default.
- Limit rejected units to the remaining production quantity.
- Stop event generation when remaining units fall below the minimum.
- Skip production records with zero units.
- Preserve original production records.
- Use timezone-aware event timestamps.
- Apply half-open production intervals [start_time, end_time).
- Aggregate rejected units independently by production ID.
- Calculate global quality using aggregated production quantities.
- Return undefined quality when total production is zero.
- Treat each rejected unit as belonging to one primary defect.
- Treat event_time as the rejection registration timestamp.

### Recovery Checkpoint

- Current sprint: 02 - Synthetic Data Generation
- Completed activities: 8/11
- Last completed activity: 2.3.6 Quality Events
- Next activity: 2.3.7 CSV Export
- Deliverable DE-002: Pending
- Latest technical evidence: 143 automated tests passed
- Production, downtime and quality integrated into main()
- Full 90-day simulation reproducibility verified locally
- Remote verification of latest changes: Pending

## Next Actions

1. Implement CSV dataset export.
2. Validate exported schemas and record counts.
3. Verify CSV round-trip data consistency.
4. Introduce and document intentional data quality defects.
5. Validate complete dataset reproducibility.
6. Extend automated test coverage.
7. Update technical documentation.
8. Submit DE-002 for technical assessment.
9. Update the Learning Hub with verified evidence.

## Next Sprint

Sprint 03 - Data Modeling.

Design the relational and dimensional data models
for the manufacturing pipeline, including entities,
relationships, keys, constraints, and data types.
