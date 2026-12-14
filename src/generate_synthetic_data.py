import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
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


def main():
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

    print(f"\nExpected production records: {expected_records}")
    print(f"Actual production records: {len(production_records)}")

    # Inspect first and last records
    print("\nFirst production record:")
    print(production_records[0])

    # Generate downtime events
    downtime_records = generate_downtime_events(
        config,
        production_records,
        rng,
    )

    print("\nLast production record:")
    print(production_records[-1])

    # Validate unique production identifiers
    unique_ids = {record["production_id"] for record in production_records}

    print(f"\nUnique production IDs: {len(unique_ids)}")

    # Calculate total planned production time
    total_planned_minutes = sum(
        record["planned_minutes"] for record in production_records
    )

    print(f"Total planned minutes: {total_planned_minutes}")
    print(f"Total planned machine hours: {total_planned_minutes / 60:.2f}")

    # Inspect downtime events
    print("\nDowntime generation:")
    print(f"Total downtime events: {len(downtime_records)}")

    if downtime_records:
        print("\nFirst downtime record:")
        print(downtime_records[0])

        print("\nLast downtime record:")
        print(downtime_records[-1])

    # Validate downtime events
    validation_errors = validate_downtime_events(
        config,
        production_records,
        downtime_records,
    )

    print("\nDowntime validation:")
    print(f"Total validation errors: {len(validation_errors)}")

    if validation_errors:
        for error in validation_errors[:10]:
            print(error)
    else:
        print("All downtime validation checks passed!")


if __name__ == "__main__":
    main()
