from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np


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


if __name__ == "__main__":
    main()
