from datetime import timedelta

import numpy as np
import pytest

from src.generate_synthetic_data import (
    SimulationConfig,
    generate_downtime_events,
    generate_master_data,
    generate_production_schedule,
    validate_downtime_events,
)


@pytest.fixture
def simulation_data():
    config = SimulationConfig(days=1)

    rng = np.random.default_rng(config.seed)

    machines, products = generate_master_data(
        config,
        rng,
    )

    production_records = generate_production_schedule(
        config,
        machines,
        products,
        rng,
    )

    downtime_records = generate_downtime_events(
        config,
        production_records,
        rng,
    )

    return config, production_records, downtime_records


def test_valid_downtime_events(simulation_data):

    config, production_records, downtime_records = simulation_data

    errors = validate_downtime_events(
        config,
        production_records,
        downtime_records,
    )

    assert len(production_records) == 18
    assert len(downtime_records) > 0
    assert errors == []


def test_duplicate_downtime_id(simulation_data):

    config, production_records, downtime_records = simulation_data

    duplicate_record = downtime_records[0].copy()

    downtime_records.append(duplicate_record)

    errors = validate_downtime_events(
        config,
        production_records,
        downtime_records,
    )

    assert any("DQ-010" in error for error in errors)


@pytest.mark.parametrize(
    "defect_type, expected_error",
    [
        ("invalid_foreign_key", "DQ-011"),
        ("missing_field", "DQ-012"),
        ("invalid_timestamps", "DQ-013"),
        ("outside_window", "DQ-014"),
        ("invalid_duration", "Invalid duration"),
    ],
)
def test_invalid_downtime_events(
    simulation_data,
    defect_type,
    expected_error,
):

    config, production_records, downtime_records = simulation_data

    record = downtime_records[0]

    production_lookup = {
        production["production_id"]: production for production in production_records
    }

    production = production_lookup[record["production_id"]]

    if defect_type == "invalid_foreign_key":
        record["production_id"] = "P999999"

    elif defect_type == "missing_field":
        del record["category"]

    elif defect_type == "invalid_timestamps":
        record["end_time"] = record["start_time"] - timedelta(minutes=5)

    elif defect_type == "outside_window":
        record["start_time"] = production["start_time"] - timedelta(minutes=10)

    elif defect_type == "invalid_duration":
        record["start_time"] = production["start_time"]

        record["end_time"] = record["start_time"] + timedelta(
            minutes=config.max_downtime_minutes + 1
        )

    errors = validate_downtime_events(
        config,
        production_records,
        downtime_records,
    )

    assert any(expected_error in error for error in errors)


def test_overlapping_downtime_events(simulation_data):

    config, production_records, downtime_records = simulation_data

    overlapping_record = downtime_records[0].copy()

    overlapping_record["downtime_id"] = "D_TEST_OVERLAP"

    downtime_records.append(overlapping_record)

    errors = validate_downtime_events(
        config,
        production_records,
        downtime_records,
    )

    assert any("DQ-015" in error for error in errors)

    assert not any("DQ-010" in error for error in errors)


def test_excessive_accumulated_downtime(simulation_data):

    config, production_records, _ = simulation_data

    production = production_records[0]

    downtime_records = []

    for i in range(9):
        record = {
            "downtime_id": f"D_TEST_{i:03d}",
            "production_id": production["production_id"],
            "start_time": production["start_time"],
            "end_time": (production["start_time"] + timedelta(minutes=30)),
            "category": "Mechanical",
            "reason": "Equipment failure",
            "downtime_type": "Unplanned",
        }

        downtime_records.append(record)

    errors = validate_downtime_events(
        config,
        production_records,
        downtime_records,
    )

    assert any("DQ-003" in error for error in errors)


def test_simulation_reproducibility(simulation_data):

    config, production_records, downtime_records = simulation_data

    second_rng = np.random.default_rng(config.seed)

    second_machines, second_products = generate_master_data(
        config,
        second_rng,
    )

    second_production_records = generate_production_schedule(
        config,
        second_machines,
        second_products,
        second_rng,
    )

    second_downtime_records = generate_downtime_events(
        config,
        second_production_records,
        second_rng,
    )

    assert production_records == second_production_records

    assert downtime_records == second_downtime_records


def test_downtime_attempt_limit(caplog):

    config = SimulationConfig(
        days=1,
        min_downtime_events=3,
        max_downtime_events=3,
        min_downtime_minutes=30,
        max_downtime_minutes=30,
        max_downtime_attempts=1,
    )

    rng = np.random.default_rng(config.seed)

    machines, products = generate_master_data(
        config,
        rng,
    )

    production_records = generate_production_schedule(
        config,
        machines,
        products,
        rng,
    )

    downtime_records = generate_downtime_events(
        config,
        production_records,
        rng,
    )

    assert len(downtime_records) == len(production_records)

    assert "Downtime generation incomplete" in caplog.text


def test_full_simulation_reproducibility():
    

    config = SimulationConfig()

    def run_simulation():

        rng = np.random.default_rng(config.seed)

        machines, products = generate_master_data(
            config,
            rng,
        )

        production = generate_production_schedule(
            config,
            machines,
            products,
            rng,
        )

        downtime = generate_downtime_events(
            config,
            production,
            rng,
        )

        return machines, products, production, downtime

    first_run = run_simulation()
    second_run = run_simulation()

    assert first_run == second_run

    assert len(first_run[2]) == 1620
    assert len(first_run[3]) == 2351
