import logging
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from fractions import Fraction
from zoneinfo import ZoneInfo

import numpy as np

logger = logging.getLogger(__name__)

DOWNTIME_REASONS = (
    ("Mechanical", "Equipment failure", "Unplanned"),
    ("Electrical", "Power failure", "Unplanned"),
    ("Material", "Material shortage", "Unplanned"),
    ("Setup", "Product changeover", "Planned"),
    ("Maintenance", "Preventive maintenance", "Planned"),
    ("Cleaning", "Equipment cleaning", "Planned"),
)

QUALITY_DEFECT_TYPES = (
    "Underfilling",
    "Overfilling",
    "Labeling defect",
    "Packaging defect",
    "Sealing defect",
    "Visual defect",
    "Contamination",
)


@dataclass(frozen=True)
class SimulationConfig:
    machines: int = 3
    products: int = 10
    days: int = 90
    shifts_per_day: int = 3
    shift_hours: int = 8
    segments_per_shift: int = 2
    seed: int = 42
    start_date: date = date(2026, 9, 1)
    min_downtime_events: int = 0
    max_downtime_events: int = 3
    min_downtime_minutes: int = 5
    max_downtime_minutes: int = 30
    max_downtime_attempts: int = 100
    performance_mean: float = 0.90
    performance_std: float = 0.04
    min_performance: float = 0.75
    max_performance: float = 1.00
    max_performance_attempts: int = 100
    # Quality event configuration
    min_quality_events: int = 0
    max_quality_events: int = 3
    min_rejected_units: int = 1
    max_rejected_units: int = 8


def generate_shift_windows(
    config: SimulationConfig,
    operational_date: date,
) -> list[tuple[str, datetime, datetime]]:

    timezone = ZoneInfo("America/Bogota")

    operational_start = datetime.combine(
        operational_date,
        time(6, 0),
        tzinfo=timezone,
    )

    shifts = []

    for i in range(config.shifts_per_day):
        shift_start = operational_start + timedelta(hours=i * config.shift_hours)

        shift_end = shift_start + timedelta(hours=config.shift_hours)

        shift_id = f"S{i + 1:02d}"

        shifts.append((shift_id, shift_start, shift_end))

    return shifts


def generate_master_data(
    config: SimulationConfig,
    rng: np.random.Generator,
) -> tuple[list[str], dict[str, float]]:

    machines = [f"M{i:03d}" for i in range(1, config.machines + 1)]

    products = {
        f"SKU{i:03d}": float(rng.integers(30, 121)) / 100
        for i in range(1, config.products + 1)
    }

    return machines, products


def generate_segment_windows(
    config: SimulationConfig,
    shift_start: datetime,
    shift_end: datetime,
) -> list[tuple[datetime, datetime]]:

    shift_duration = shift_end - shift_start

    segment_duration = shift_duration / config.segments_per_shift

    segments = []

    for i in range(config.segments_per_shift):
        segment_start = shift_start + i * segment_duration

        segment_end = shift_start + (i + 1) * segment_duration

        segments.append((segment_start, segment_end))

    return segments


def generate_production_schedule(
    config: SimulationConfig,
    machines: list[str],
    products: dict[str, float],
    rng: np.random.Generator,
) -> list[dict]:

    records = []
    product_ids = list(products.keys())
    production_counter = 1

    for day in range(config.days):
        operational_date = config.start_date + timedelta(days=day)

        shifts = generate_shift_windows(config, operational_date)

        for machine_id in machines:
            for shift_id, shift_start, shift_end in shifts:
                segments = generate_segment_windows(config, shift_start, shift_end)

                for segment_start, segment_end in segments:
                    product_id = str(rng.choice(product_ids))

                    planned_minutes = int(
                        (segment_end - segment_start).total_seconds() / 60
                    )

                    record = {
                        "production_id": f"P{production_counter:06d}",
                        "order_id": f"OP{production_counter:06d}",
                        "machine_id": machine_id,
                        "product_id": product_id,
                        "shift_id": shift_id,
                        "production_date": operational_date,
                        "start_time": segment_start,
                        "end_time": segment_end,
                        "planned_minutes": planned_minutes,
                        "ideal_cycle_time": products[product_id],
                    }

                    records.append(record)
                    production_counter += 1

    return records


def generate_downtime_events(
    config: SimulationConfig,
    production_records: list[dict],
    rng: np.random.Generator,
) -> list[dict]:

    downtime_records = []
    downtime_counter = 1

    for production in production_records:
        production_id = production["production_id"]
        production_start = production["start_time"]
        production_end = production["end_time"]
        planned_minutes = production["planned_minutes"]

        event_count = int(
            rng.integers(
                config.min_downtime_events,
                config.max_downtime_events + 1,
            )
        )

        occupied_intervals = []
        attempts = 0

        while (
            len(occupied_intervals) < event_count
            and attempts < config.max_downtime_attempts
        ):
            attempts += 1

            duration = int(
                rng.integers(
                    config.min_downtime_minutes,
                    config.max_downtime_minutes + 1,
                )
            )

            max_start_offset = planned_minutes - duration

            if max_start_offset < 0:
                continue

            start_offset = int(rng.integers(0, max_start_offset + 1))

            downtime_start = production_start + timedelta(minutes=start_offset)

            downtime_end = downtime_start + timedelta(minutes=duration)

            if downtime_end > production_end:
                continue

            has_overlap = any(
                downtime_start < existing_end and downtime_end > existing_start
                for existing_start, existing_end in occupied_intervals
            )

            if has_overlap:
                continue

            reason_index = int(rng.integers(0, len(DOWNTIME_REASONS)))

            category, reason, downtime_type = DOWNTIME_REASONS[reason_index]

            record = {
                "downtime_id": f"D{downtime_counter:06d}",
                "production_id": production_id,
                "start_time": downtime_start,
                "end_time": downtime_end,
                "category": category,
                "reason": reason,
                "downtime_type": downtime_type,
            }

            downtime_records.append(record)

            occupied_intervals.append((downtime_start, downtime_end))

            downtime_counter += 1

        if len(occupied_intervals) < event_count:
            logger.warning(
                "Downtime generation incomplete for %s: "
                "requested=%d, generated=%d, attempts=%d",
                production_id,
                event_count,
                len(occupied_intervals),
                attempts,
            )

    return downtime_records


def validate_downtime_events(
    config: SimulationConfig,
    production_records: list[dict],
    downtime_records: list[dict],
) -> list[str]:

    errors = []

    required_fields = (
        "downtime_id",
        "production_id",
        "start_time",
        "end_time",
        "category",
        "reason",
        "downtime_type",
    )

    # Build production lookup dictionary
    production_lookup = {
        record["production_id"]: record for record in production_records
    }

    seen_downtime_ids = set()

    downtime_by_production = defaultdict(list)

    for downtime in downtime_records:
        # DQ-012: Required fields validation
        missing_fields = [
            field
            for field in required_fields
            if downtime.get(field) is None or downtime.get(field) == ""
        ]

        if missing_fields:
            errors.append(
                f"DQ-012: Missing fields {missing_fields} "
                f"in downtime {downtime.get('downtime_id')}"
            )
            continue

        downtime_id = downtime["downtime_id"]
        production_id = downtime["production_id"]

        # DQ-010: Primary key validation
        if downtime_id in seen_downtime_ids:
            errors.append(f"DQ-010: Duplicate downtime_id {downtime_id}")

        seen_downtime_ids.add(downtime_id)

        # DQ-011: Foreign key validation
        if production_id not in production_lookup:
            errors.append(
                f"DQ-011: Invalid production_id {production_id} "
                f"in downtime {downtime_id}"
            )
            continue

        production = production_lookup[production_id]

        downtime_start = downtime["start_time"]
        downtime_end = downtime["end_time"]

        # DQ-013: Timestamp sequence validation
        if downtime_end <= downtime_start:
            errors.append(f"DQ-013: Invalid timestamps in {downtime_id}")
            continue

        production_start = production["start_time"]
        production_end = production["end_time"]

        # DQ-014: Production window validation
        if downtime_start < production_start or downtime_end > production_end:
            errors.append(f"DQ-014: Downtime {downtime_id} outside production window")
            continue

        # Downtime duration validation
        duration = (downtime_end - downtime_start).total_seconds() / 60

        if not (config.min_downtime_minutes <= duration <= config.max_downtime_minutes):
            errors.append(f"Invalid duration in {downtime_id}: {duration} minutes")

        # Group events by production execution
        downtime_by_production[production_id].append(downtime)

    # Validate grouped downtime events
    for production_id, events in downtime_by_production.items():
        sorted_events = sorted(
            events,
            key=lambda event: event["start_time"],
        )

        latest_end = None
        total_downtime_minutes = 0.0

        for event in sorted_events:
            event_start = event["start_time"]
            event_end = event["end_time"]

            duration = (event_end - event_start).total_seconds() / 60

            # DQ-015: Overlapping events validation
            if latest_end is not None and event_start < latest_end:
                errors.append(
                    f"DQ-015: Overlapping downtime "
                    f"{event['downtime_id']} "
                    f"in production {production_id}"
                )

            if latest_end is None or event_end > latest_end:
                latest_end = event_end

            total_downtime_minutes += duration

        planned_minutes = production_lookup[production_id]["planned_minutes"]

        # DQ-003: Accumulated downtime validation
        if total_downtime_minutes > planned_minutes:
            errors.append(
                f"DQ-003: Total downtime exceeds planned time "
                f"in production {production_id}"
            )

    return errors


def aggregate_downtime_minutes(
    downtime_records: list[dict],
) -> dict[str, float]:

    downtime_minutes = defaultdict(float)

    for event in downtime_records:
        production_id = event["production_id"]

        duration = (event["end_time"] - event["start_time"]).total_seconds() / 60

        downtime_minutes[production_id] += duration

    return dict(downtime_minutes)


def calculate_operating_minutes(
    planned_minutes: int,
    downtime_minutes: float,
) -> float:

    if planned_minutes <= 0:
        raise ValueError("DQ-001: Planned minutes must be greater than zero")

    if downtime_minutes < 0:
        raise ValueError("DQ-002: Downtime minutes cannot be negative")

    if downtime_minutes > planned_minutes:
        raise ValueError("DQ-003: Downtime exceeds planned minutes")

    return planned_minutes - downtime_minutes


def simulate_performance(
    config: SimulationConfig,
    rng: np.random.Generator,
) -> float:

    if not 0.0 < config.performance_mean <= 1.0:
        raise ValueError("Performance mean must be between 0 and 1")

    if not 0.0 < config.performance_std < float("inf"):
        raise ValueError("Performance standard deviation must be positive and finite")

    if not (0.0 < config.min_performance < config.max_performance <= 1.0):
        raise ValueError("Invalid performance limits")

    if (
        not isinstance(config.max_performance_attempts, int)
        or isinstance(config.max_performance_attempts, bool)
        or config.max_performance_attempts <= 0
    ):
        raise ValueError("Maximum performance attempts must be a positive integer")

    for _ in range(config.max_performance_attempts):
        performance = float(
            rng.normal(
                config.performance_mean,
                config.performance_std,
            )
        )

        if config.min_performance <= performance <= config.max_performance:
            return performance

    raise RuntimeError(
        "Unable to generate valid performance within the maximum number of attempts"
    )


def calculate_total_units(
    operating_minutes: float,
    ideal_cycle_time: float,
    performance: float,
) -> int:
    """Calculate completed production units for a production segment.

    Args:
        operating_minutes: Effective operating time in minutes.
        ideal_cycle_time: Ideal production time in minutes per unit.
        performance: Simulated performance ratio in the range (0, 1].

    Returns:
        Number of completed production units.

    Raises:
        ValueError: If any input is non-finite or outside its valid range.
    """

    # Validate operating minutes
    if not math.isfinite(operating_minutes) or operating_minutes < 0:
        raise ValueError("operating_minutes must be a finite, non-negative number.")

    # Validate ideal cycle time
    if not math.isfinite(ideal_cycle_time) or ideal_cycle_time <= 0:
        raise ValueError("ideal_cycle_time must be a finite, strictly positive number.")

    # Validate performance
    if not math.isfinite(performance) or not (0.0 < performance <= 1.0):
        raise ValueError("performance must be finite, greater than 0 and at most 1.")

    # Calculate production units using exact rational arithmetic
    raw_units = (
        Fraction(str(operating_minutes))
        * Fraction(str(performance))
        / Fraction(str(ideal_cycle_time))
    )

    # Return completed units only
    return math.floor(raw_units)


def generate_production_quantities(
    production_records: list[dict],
    downtime_minutes: dict[str, float],
    config: SimulationConfig,
    rng: np.random.Generator,
) -> list[dict]:
    """Generate completed units without modifying original production records."""

    enriched_records = []

    for production in production_records:
        production_id = production["production_id"]

        planned_minutes = production["planned_minutes"]
        ideal_cycle_time = production["ideal_cycle_time"]

        # Retrieve aggregated downtime
        downtime = downtime_minutes.get(production_id, 0.0)

        # Calculate actual operating time
        operating_minutes = calculate_operating_minutes(
            planned_minutes=planned_minutes,
            downtime_minutes=downtime,
        )

        # Simulate production performance
        performance = simulate_performance(
            config=config,
            rng=rng,
        )

        # Calculate completed production units
        total_units = calculate_total_units(
            operating_minutes=operating_minutes,
            ideal_cycle_time=ideal_cycle_time,
            performance=performance,
        )

        # Preserve original production records
        enriched_production = {
            **production,
            "total_units": total_units,
        }

        enriched_records.append(enriched_production)

    return enriched_records


def generate_quality_events(
    config: SimulationConfig,
    production_records: list[dict],
    rng: np.random.Generator,
) -> list[dict]:
    """Generate synthetic quality events for production records."""

    # Validate quality event configuration
    if not 0 <= config.min_quality_events <= config.max_quality_events:
        raise ValueError("Invalid quality event limits")

    if not 1 <= config.min_rejected_units <= config.max_rejected_units:
        raise ValueError("Invalid rejected unit limits")

    # Initialize quality records and unique event counter
    quality_records = []
    quality_counter = 1

    # Iterate through production records
    for production in production_records:
        production_id = production["production_id"]
        production_start = production["start_time"]
        production_end = production["end_time"]
        remaining_units = production["total_units"]

        # Validate production data
        if remaining_units < 0:
            raise ValueError("Total units cannot be negative")

        if production_end <= production_start:
            raise ValueError("Invalid production window")

        # Skip production records without sufficient units
        if remaining_units < config.min_rejected_units:
            continue

        # Generate the number of quality events
        number_of_events = int(
            rng.integers(
                config.min_quality_events,
                config.max_quality_events + 1,
            )
        )

        # Calculate production window duration in seconds
        production_duration_seconds = int(
            (production_end - production_start).total_seconds()
        )

        if production_duration_seconds < 1:
            raise ValueError("Production window must be at least one second")

        # Generate quality events for the current production
        for _ in range(number_of_events):
            # Stop if insufficient units remain
            if remaining_units < config.min_rejected_units:
                break

            # Limit rejected units to available production
            max_allowed_rejections = min(
                config.max_rejected_units,
                remaining_units,
            )

            # Generate rejected units
            rejected_units = int(
                rng.integers(
                    config.min_rejected_units,
                    max_allowed_rejections + 1,
                )
            )

            # Generate event timestamp within production window
            event_offset_seconds = int(rng.integers(0, production_duration_seconds))

            event_time = production_start + timedelta(seconds=event_offset_seconds)

            # Select a random defect type
            defect_type = str(rng.choice(QUALITY_DEFECT_TYPES))

            # Build quality event record
            quality_record = {
                "quality_event_id": f"Q{quality_counter:06d}",
                "production_id": production_id,
                "event_time": event_time,
                "defect_type": defect_type,
                "rejected_units": rejected_units,
            }

            # Store quality event
            quality_records.append(quality_record)

            # Update remaining units and event counter
            remaining_units -= rejected_units
            quality_counter += 1

    return quality_records


def validate_quality_events(
    production_records: list[dict],
    quality_records: list[dict],
) -> list[str]:
    """Validate quality events against production records."""

    errors = []

    # Build production lookup for efficient foreign key validation
    production_lookup = {
        production["production_id"]: production for production in production_records
    }

    # Initialize validation structures
    seen_quality_ids = set()
    rejected_by_production = defaultdict(int)

    # Define required quality fields
    required_fields = (
        "quality_event_id",
        "production_id",
        "event_time",
        "defect_type",
        "rejected_units",
    )

    # Validate individual quality events
    for index, quality in enumerate(quality_records):
        # DQ-012: Required fields must not be null
        missing_fields = [
            field for field in required_fields if quality.get(field) is None
        ]

        if missing_fields:
            errors.append(
                f"DQ-012: Quality record {index} has missing fields: {missing_fields}"
            )
            continue

        quality_event_id = quality["quality_event_id"]
        production_id = quality["production_id"]
        event_time = quality["event_time"]
        defect_type = quality["defect_type"]
        rejected_units = quality["rejected_units"]

        # DQ-010: Quality event IDs must be unique
        if quality_event_id in seen_quality_ids:
            errors.append(f"DQ-010: Duplicate quality_event_id {quality_event_id}")

        seen_quality_ids.add(quality_event_id)

        # DQ-011: Production ID must exist
        if production_id not in production_lookup:
            errors.append(
                f"DQ-011: Quality event {quality_event_id} "
                f"references unknown production_id {production_id}"
            )
            continue

        production = production_lookup[production_id]

        # Validate defect type
        if defect_type not in QUALITY_DEFECT_TYPES:
            errors.append(
                f"Invalid defect type for quality event "
                f"{quality_event_id}: {defect_type}"
            )

        # DQ-014: Event must occur within production window
        if (
            not isinstance(event_time, datetime)
            or event_time.tzinfo is None
            or event_time.utcoffset() is None
            or not (production["start_time"] <= event_time < production["end_time"])
        ):
            errors.append(
                f"DQ-014: Quality event {quality_event_id} "
                f"outside production window or invalid timestamp"
            )

        # DQ-005: Rejected units must be non-negative integers
        if (
            isinstance(rejected_units, bool)
            or not isinstance(rejected_units, int)
            or rejected_units < 0
        ):
            errors.append(
                f"DQ-005: Invalid rejected units for "
                f"quality event {quality_event_id}: "
                f"{rejected_units}"
            )
            continue

        # Aggregate rejected units by production ID
        rejected_by_production[production_id] += rejected_units

    # DQ-006: Total rejected units must not exceed production
    for production_id, total_rejected in rejected_by_production.items():
        total_units = production_lookup[production_id]["total_units"]

        if total_rejected > total_units:
            errors.append(
                f"DQ-006: Production {production_id} "
                f"has {total_rejected} rejected units "
                f"but only {total_units} total units"
            )

    return errors


def main() -> tuple[list[dict], list[dict], list[dict]]:
    """Execute the synthetic manufacturing data generation pipeline."""
    config = SimulationConfig()
    rng = np.random.default_rng(config.seed)

    # Generate master data
    machines, products = generate_master_data(config, rng)

    # Generate production schedule
    production_records = generate_production_schedule(
        config,
        machines,
        products,
        rng,
    )

    # Display simulation configuration
    print("\nSimulation configuration:")
    print(config)

    # Validate expected production records
    expected_records = (
        config.machines
        * config.days
        * config.shifts_per_day
        * config.segments_per_shift
    )

    print("\nProduction scheduling:")
    print(f"Expected production records: {expected_records}")
    print(f"Actual production records: {len(production_records)}")

    if len(production_records) != expected_records:
        raise ValueError("Unexpected production record count")

    if not production_records:
        raise ValueError("No production records generated")

    # Validate unique production identifiers
    unique_ids = {record["production_id"] for record in production_records}

    print(f"Unique production IDs: {len(unique_ids)}")

    if len(unique_ids) != len(production_records):
        raise ValueError("Duplicate production identifiers detected")

    # Inspect production records
    print("\nFirst production record:")
    print(production_records[0])

    print("\nLast production record:")
    print(production_records[-1])

    # Calculate total planned production time
    total_planned_minutes = sum(
        record["planned_minutes"] for record in production_records
    )

    print(f"\nTotal planned minutes: {total_planned_minutes}")
    print(f"Total planned machine hours: {total_planned_minutes / 60:.2f}")

    # Generate downtime events
    downtime_records = generate_downtime_events(
        config,
        production_records,
        rng,
    )

    print("\nDowntime generation:")
    print(f"Total downtime events: {len(downtime_records)}")

    if downtime_records:
        print("\nFirst downtime record:")
        print(downtime_records[0])

        print("\nLast downtime record:")
        print(downtime_records[-1])

    # Validate downtime events
    validation_errors = validate_downtime_events(
        config=config,
        production_records=production_records,
        downtime_records=downtime_records,
    )

    print("\nDowntime validation:")
    print(f"Total validation errors: {len(validation_errors)}")

    if validation_errors:
        for error in validation_errors[:10]:
            print(error)

        raise ValueError("Downtime validation failed")

    print("All downtime validation checks passed!")

    # Aggregate downtime minutes
    downtime_minutes = aggregate_downtime_minutes(
        downtime_records,
    )

    total_downtime_minutes = sum(downtime_minutes.values())

    print("\nDowntime aggregation:")
    print(f"Production records with downtime: {len(downtime_minutes)}")
    print(f"Total downtime minutes: {total_downtime_minutes:.2f}")

    print("\nFirst five aggregated records:")

    for production_id, minutes in list(downtime_minutes.items())[:5]:
        print(f"{production_id}: {minutes:.2f} minutes")

    # Generate production quantities
    enriched_records = generate_production_quantities(
        production_records=production_records,
        downtime_minutes=downtime_minutes,
        config=config,
        rng=rng,
    )

    # Validate enriched record count
    if len(enriched_records) != len(production_records):
        raise ValueError("Production record count changed after enrichment")

    # Calculate global operating time
    total_operating_minutes = total_planned_minutes - total_downtime_minutes

    availability = total_operating_minutes / total_planned_minutes

    print("\nOperating time calculation:")
    print(f"Total operating minutes: {total_operating_minutes:.2f}")
    print(f"Total operating machine hours: {total_operating_minutes / 60:.2f}")
    print(f"Global availability: {availability:.2%}")

    # Calculate production metrics
    production_units = [record["total_units"] for record in enriched_records]

    total_units = sum(production_units)
    average_units = total_units / len(production_units)
    minimum_units = min(production_units)
    maximum_units = max(production_units)

    zero_production_records = sum(1 for units in production_units if units == 0)

    # Display production summary
    print("\nProduction quantities:")
    print(f"Enriched production records: {len(enriched_records)}")
    print(f"Total units produced: {total_units:,}")
    print(f"Average units per record: {average_units:.2f}")
    print(f"Minimum units per record: {minimum_units}")
    print(f"Maximum units per record: {maximum_units}")
    print(f"Records with zero production: {zero_production_records}")

    # Inspect enriched production records
    print("\nFirst enriched production record:")
    print(enriched_records[0])

    print("\nLast enriched production record:")
    print(enriched_records[-1])

    print("\nProduction quantity generation completed successfully!")

    # Generate quality events
    quality_records = generate_quality_events(
        config=config,
        production_records=enriched_records,
        rng=rng,
    )

    print("\nQuality event generation:")
    print(f"Total quality events: {len(quality_records):,}")

    # Validate quality events
    quality_errors = validate_quality_events(
        production_records=enriched_records,
        quality_records=quality_records,
    )

    print("\nQuality validation:")
    print(f"Total validation errors: {len(quality_errors)}")

    if quality_errors:
        for error in quality_errors[:10]:
            print(error)

        raise ValueError(f"Quality validation failed with {len(quality_errors)} errors")

    print("All quality validation checks passed!")

    # Calculate total rejected units
    total_rejected_units = sum(event["rejected_units"] for event in quality_records)

    # Calculate total good units
    total_good_units = total_units - total_rejected_units

    # Calculate global quality rate
    global_quality = total_good_units / total_units if total_units > 0 else None

    # Identify production records with rejection events
    production_with_rejections = {event["production_id"] for event in quality_records}

    # Display quality summary
    print("\nQuality metrics:")
    print(f"Total units produced: {total_units:,}")
    print(f"Total rejected units: {total_rejected_units:,}")
    print(f"Total good units: {total_good_units:,}")

    print(f"Production records with rejections: {len(production_with_rejections):,}")

    print(
        f"Production records without rejections: "
        f"{len(enriched_records) - len(production_with_rejections):,}"
    )

    if global_quality is not None:
        print(f"Global quality rate: {global_quality:.2%}")
    else:
        print("Global quality rate: N/A")

    # Inspect generated quality events
    if quality_records:
        print("\nFirst quality event:")
        print(quality_records[0])

        print("\nLast quality event:")
        print(quality_records[-1])

    print("\nQuality event generation completed successfully!")

    return enriched_records, downtime_records, quality_records


if __name__ == "__main__":
    main()
