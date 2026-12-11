# Manufacturing Data Pipeline — Data Contract

## Contract Metadata

- Version: 0.1.0
- Status: Draft
- Sprint: 02 - Synthetic Data Generation
- Deliverable: DE-002
- Data Classification: Synthetic
- Data Producer: Python Synthetic Data Generator
- Data Consumer: Manufacturing ETL Pipeline

## Scope and Objectives

This data contract defines the structure, semantics,
relationships, and quality requirements of the synthetic
manufacturing datasets used by the ETL pipeline.

### Datasets in Scope

- production.csv
- downtime.csv
- quality.csv

### Objectives

- Ensure consistent and reproducible data generation.
- Preserve manufacturing process traceability.
- Define explicit data quality requirements.
- Prevent metric duplication during data integration.
- Support reliable OEE calculations.
- Enable automated validation and testing.

### Out of Scope

- Real manufacturing data.
- Real-time data ingestion.
- Database implementation.
- Dashboard development.

## Dataset Granularity

| Dataset | Grain | Primary Key |
|---|---|---|
| production.csv | One production execution segment per order, machine, operational date, and shift | production_id |
| downtime.csv | One individual downtime event associated with a production execution segment | downtime_id |
| quality.csv | One rejection event associated with a production execution segment | quality_event_id |

### Granularity Rules

- A production order may span multiple shifts.
- Each execution segment must have a unique production_id.
- Each execution may contain zero or multiple downtime events.
- Each execution may contain zero or multiple quality events.
- Changeover downtime is assigned to the incoming production execution.
- Planned production time must not be counted twice.
- Rejected units must not be counted more than once.
- Downtime and quality events must be aggregated independently before integration with production data.

## Simulation Configuration

| Parameter | Default Value |
|---|---:|
| Production areas | 1 |
| Machines | 3 |
| Product references | 10 |
| Operation days | 90 |
| Shifts per day | 3 |
| Shift duration (hours) | 8 |
| Average execution segments per machine and shift | 2 |
| Random seed | 42 |
| Simulation start date | 2026-09-01 |

### Simulation Assumptions

- All data must be synthetic.
- Machines operate on a continuous three-shift schedule.
- All machines can manufacture all product references.
- Ideal cycle time is initially defined per product.
- Downtime and quality events vary per execution.
- Simulation parameters must be configurable.
- Data generation must be reproducible.
- The full execution window represents planned production time.
- All downtime within the execution window reduces operating time,
  regardless of its planned or unplanned classification.
- Each execution segment must be contained within its assigned shift.

## Operational Calendar

- Timezone: America/Bogota (UTC-05:00).
- Operational day starts at 06:00 and ends at 06:00
  on the following calendar day.
- production_date corresponds to the shift start date.
- All timestamps must follow ISO 8601 with UTC offset.

| Shift ID | Start Time | End Time |
|---|---|---|
| S01 | 06:00 | 14:00 |
| S02 | 14:00 | 22:00 |
| S03 | 22:00 | 06:00 (+1 day) |

Production executions spanning multiple shifts must
be split into separate execution segments.

An execution crossing midnight within the same shift
retains the same production_date.

## Dataset Schemas

### production.csv

| Field | Logical Type | Nullable | Description |
|---|---|---|---|
| production_id | String | No | Unique execution identifier (PK) |
| order_id | String | No | Production order identifier |
| machine_id | String | No | Machine identifier |
| product_id | String | No | Product identifier |
| shift_id | String | No | Operational shift |
| production_date | Date | No | Shift start date |
| start_time | Timestamp | No | Execution window start |
| end_time | Timestamp | No | Execution window end |
| planned_minutes | Integer | No | Planned production time in minutes |
| total_units | Integer | No | Total manufactured units |
| ideal_cycle_time | Decimal | No | Ideal cycle time in minutes per unit |

### downtime.csv

| Field | Logical Type | Nullable | Description |
|---|---|---|---|
| downtime_id | String | No | Unique downtime event identifier (PK) |
| production_id | String | No | Production execution reference (FK) |
| start_time | Timestamp | No | Downtime start |
| end_time | Timestamp | No | Downtime end |
| category | String | No | Downtime category |
| reason | String | No | Specific downtime reason |
| downtime_type | String | No | Planned or Unplanned |

### quality.csv

| Field | Logical Type | Nullable | Description |
|---|---|---|---|
| quality_event_id | String | No | Unique rejection event identifier (PK) |
| production_id | String | No | Production execution reference (FK) |
| event_time | Timestamp | No | Rejection event timestamp |
| defect_type | String | No | Manufacturing defect classification |
| rejected_units | Integer | No | Number of rejected units |

## Relationships and Referential Integrity

- production_id must be unique in production.csv.
- downtime_id must be unique in downtime.csv.
- quality_event_id must be unique in quality.csv.
- Every downtime event must reference an existing production_id.
- Every quality event must reference an existing production_id.
- Production executions without downtime or quality events
  must be preserved during data integration.
- Downtime and quality events must be aggregated independently
  before joining them with production data.
- Missing event records may represent zero losses only when
  source completeness has been established.

## Business Rules and Data Quality

| Rule ID | Validation Rule | Severity |
|---|---|---|
| DQ-001 | planned_minutes > 0 | ERROR |
| DQ-002 | downtime_minutes >= 0 | ERROR |
| DQ-003 | downtime_minutes <= planned_minutes | ERROR |
| DQ-004 | total_units >= 0 | ERROR |
| DQ-005 | rejected_units >= 0 | ERROR |
| DQ-006 | rejected_units <= total_units | ERROR |
| DQ-007 | ideal_cycle_time > 0 | ERROR |
| DQ-008 | Zero production with positive operating time | WARNING |
| DQ-009 | Performance greater than 100% | WARNING |
| DQ-010 | Primary keys must be unique | ERROR |
| DQ-011 | Foreign keys must reference existing records | ERROR |
| DQ-012 | Required fields must not be null | ERROR |
| DQ-013 | end_time must be greater than start_time | ERROR |
| DQ-014 | Events must occur within their execution window | ERROR |
| DQ-015 | Downtime events must not overlap | ERROR |
| DQ-016 | Execution windows must not overlap per machine | ERROR |
| DQ-017 | Operational date and shift must be consistent | ERROR |
| DQ-018 | Machine, product and shift IDs must be valid | ERROR |
| DQ-019 | planned_minutes must match execution window duration | ERROR |
| DQ-020 | Positive production requires positive operating time | ERROR |

### Severity Levels

- PASS: Record satisfies validation requirements.
- WARNING: Record requires investigation.
- ERROR: Record violates a mandatory validation rule.

Invalid records must be preserved in the raw layer
and isolated from validated analytical datasets.

Warning records must be flagged and reviewed before
being included in affected KPI calculations.

## Derived Metrics

| Metric | Calculation |
|---|---|
| duration_min | (end_time - start_time) in minutes |
| downtime_minutes | Sum of valid downtime durations per execution |
| operating_minutes | planned_minutes - downtime_minutes |
| rejected_units | Sum of rejected units per execution |
| good_units | total_units - rejected_units |
| availability | operating_minutes / planned_minutes |
| performance | (ideal_cycle_time * total_units) / operating_minutes |
| quality | good_units / total_units |
| oee | availability * performance * quality |

Metrics with a zero denominator must be treated as
undefined (NULL), not automatically replaced with zero.

Performance values above 100% must be flagged,
not artificially capped.

## Intentional Data Defects

The generator must support controlled injection
of synthetic data quality defects.

| Defect ID | Defect | Expected Severity |
|---|---|---|
| DEF-001 | Duplicate primary key | ERROR |
| DEF-002 | Missing required field | ERROR |
| DEF-003 | Invalid foreign key | ERROR |
| DEF-004 | Negative production quantity | ERROR |
| DEF-005 | Rejected units exceeding total production | ERROR |
| DEF-006 | Invalid timestamp sequence | ERROR |
| DEF-007 | Overlapping downtime events | ERROR |
| DEF-008 | Zero ideal cycle time | ERROR |
| DEF-009 | Zero production with positive operating time | WARNING |
| DEF-010 | Performance exceeding 100% | WARNING |

Intentional defects must be introduced after valid
baseline data generation.

Injected defects must be documented and reproducible.

Valid baseline data must remain available for comparison.

## Reproducibility and Versioning

- Default random seed: 42.
- Generation parameters must be configurable.
- The simulation start date must be explicit.
- Identical parameters, code and dependency versions
  must produce identical dataset contents.
- CSV encoding: UTF-8.
- CSV delimiter: comma.
- Decimal separator: period.
- Date format: YYYY-MM-DD.
- Timestamp format: ISO 8601 with UTC offset.
- Missing values must be represented by empty fields.
- Dataset schemas must be version-controlled.
- Contract changes must be documented in Git.
