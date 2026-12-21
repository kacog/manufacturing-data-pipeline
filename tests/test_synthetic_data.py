from copy import deepcopy
from datetime import datetime, timedelta
from fractions import Fraction
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from src.generate_synthetic_data import (
    SimulationConfig,
    aggregate_downtime_minutes,
    calculate_operating_minutes,
    calculate_total_units,
    generate_downtime_events,
    generate_master_data,
    generate_production_quantities,
    generate_production_schedule,
    simulate_performance,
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


@pytest.fixture
def sample_production_records():
    """Retorna 3 registros de producción controlados para pruebas de integración."""
    return [
        {"production_id": "P000001", "planned_minutes": 240, "ideal_cycle_time": 1.00},
        {"production_id": "P000002", "planned_minutes": 240, "ideal_cycle_time": 0.75},
        {"production_id": "P000003", "planned_minutes": 240, "ideal_cycle_time": 0.60},
    ]


@pytest.fixture
def sample_downtime_minutes():
    """Retorna minutos de parada agregados (omitiendo P000003 intencionalmente)."""
    return {
        "P000001": 30.0,
        "P000002": 43.0,
    }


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


def test_aggregate_single_downtime_event():
    start_time = datetime(
        2026,
        9,
        1,
        6,
        0,
        tzinfo=ZoneInfo("America/Bogota"),
    )

    downtime_records = [
        {
            "production_id": "P000001",
            "start_time": start_time,
            "end_time": start_time + timedelta(minutes=20),
        }
    ]

    result = aggregate_downtime_minutes(downtime_records)

    assert result == {"P000001": 20.0}


def test_aggregate_multiple_events():
    start_time = datetime(
        2026,
        9,
        1,
        6,
        0,
        tzinfo=ZoneInfo("America/Bogota"),
    )

    downtime_records = [
        {
            "production_id": "P000001",
            "start_time": start_time,
            "end_time": start_time + timedelta(minutes=20),
        },
        {
            "production_id": "P000001",
            "start_time": start_time + timedelta(hours=1),
            "end_time": start_time + timedelta(hours=1, minutes=15),
        },
        {
            "production_id": "P000001",
            "start_time": start_time + timedelta(hours=2),
            "end_time": start_time + timedelta(hours=2, minutes=10),
        },
    ]

    result = aggregate_downtime_minutes(downtime_records)

    assert result == {"P000001": 45.0}


def test_aggregate_multiple_productions():
    # Arrange
    start_time = datetime(
        2026,
        9,
        1,
        6,
        0,
        tzinfo=ZoneInfo("America/Bogota"),
    )

    downtime_records = [
        {
            "production_id": "P000001",
            "start_time": start_time,
            "end_time": start_time + timedelta(minutes=20),
        },
        {
            "production_id": "P000002",
            "start_time": start_time,
            "end_time": start_time + timedelta(minutes=10),
        },
        {
            "production_id": "P000001",
            "start_time": start_time,
            "end_time": start_time + timedelta(minutes=15),
        },
    ]

    # Act
    result = aggregate_downtime_minutes(downtime_records)

    # Assert
    assert result == {
        "P000001": 35.0,
        "P000002": 10.0,
    }


def test_aggregate_empty_records():
    # Arrange
    downtime_records = []

    # Act
    result = aggregate_downtime_minutes(downtime_records)

    # Assert
    assert result == {}


def test_aggregate_preserves_total_duration(simulation_data):
    # Arrange
    _, _, downtime_records = simulation_data
    original_total = sum(
        (event["end_time"] - event["start_time"]).total_seconds() / 60
        for event in downtime_records
    )

    # Act
    result = aggregate_downtime_minutes(downtime_records)
    aggregated_total = sum(result.values())

    # Assert
    assert aggregated_total == pytest.approx(original_total)


@pytest.mark.parametrize(
    "planned, downtime, expected",
    [
        (240, 43.0, 197.0),
        (240, 0.0, 240.0),
        (240, 240.0, 0.0),
    ],
)
def test_calculate_operating_minutes(
    planned,
    downtime,
    expected,
):
    # Act
    result = calculate_operating_minutes(
        planned,
        downtime,
    )

    # Assert
    assert result == expected


@pytest.mark.parametrize(
    "planned, downtime, expected_error",
    [
        (0, 0.0, "DQ-001"),
        (-240, 0.0, "DQ-001"),
        (240, -10.0, "DQ-002"),
        (240, 260.0, "DQ-003"),
    ],
)
def test_invalid_operating_minutes(
    planned,
    downtime,
    expected_error,
):
    with pytest.raises(ValueError, match=expected_error):
        calculate_operating_minutes(
            planned,
            downtime,
        )


def test_simulate_performance_bounds():
    # Arrange
    config = SimulationConfig()

    rng = np.random.default_rng(config.seed)

    # Act
    samples = [simulate_performance(config, rng) for _ in range(1000)]

    # Assert
    assert len(samples) == 1000

    assert all(
        config.min_performance <= sample <= config.max_performance for sample in samples
    )


def test_simulate_performance_variability():
    # Arrange
    config = SimulationConfig()

    rng = np.random.default_rng(config.seed)

    # Act
    samples = [simulate_performance(config, rng) for _ in range(100)]

    # Assert
    assert len(set(samples)) > 1


def test_simulate_performance_reproducibility():
    # Arrange
    config = SimulationConfig()

    first_rng = np.random.default_rng(config.seed)
    second_rng = np.random.default_rng(config.seed)

    # Act
    first_samples = [simulate_performance(config, first_rng) for _ in range(100)]

    second_samples = [simulate_performance(config, second_rng) for _ in range(100)]

    # Assert
    assert first_samples == second_samples


@pytest.mark.parametrize(
    "invalid_config, expected_error",
    [
        (
            {"performance_mean": 0.0},
            "Performance mean",
        ),
        (
            {"performance_mean": 1.10},
            "Performance mean",
        ),
        (
            {"performance_std": 0.0},
            "Performance standard deviation",
        ),
        (
            {"performance_std": -0.04},
            "Performance standard deviation",
        ),
        (
            {"performance_std": float("inf")},
            "Performance standard deviation",
        ),
        (
            {"min_performance": -0.10},
            "Invalid performance limits",
        ),
        (
            {"max_performance": 1.10},
            "Invalid performance limits",
        ),
        (
            {
                "min_performance": 0.95,
                "max_performance": 0.80,
            },
            "Invalid performance limits",
        ),
        (
            {
                "min_performance": 0.90,
                "max_performance": 0.90,
            },
            "Invalid performance limits",
        ),
        (
            {"max_performance_attempts": 0},
            "Maximum performance attempts",
        ),
        (
            {"max_performance_attempts": -10},
            "Maximum performance attempts",
        ),
        (
            {"max_performance_attempts": 2.5},
            "Maximum performance attempts",
        ),
        (
            {"max_performance_attempts": True},
            "Maximum performance attempts",
        ),
    ],
)
def test_simulate_performance_invalid_config(
    invalid_config,
    expected_error,
):
    # Arrange
    config = SimulationConfig(**invalid_config)

    rng = np.random.default_rng(config.seed)

    # Act & Assert
    with pytest.raises(ValueError, match=expected_error):
        simulate_performance(config, rng)


def test_simulate_performance_attempt_limit():
    # Arrange
    config = SimulationConfig(
        max_performance_attempts=3,
    )

    rng = Mock(spec=np.random.Generator)

    rng.normal.return_value = 1.15

    # Act & Assert
    with pytest.raises(
        RuntimeError,
        match="Unable to generate valid performance",
    ):
        simulate_performance(config, rng)

    assert rng.normal.call_count == 3


def test_simulate_performance_rejection_recovery():
    # Arrange
    config = SimulationConfig(
        max_performance_attempts=5,
    )

    rng = Mock(spec=np.random.Generator)

    rng.normal.side_effect = [
        1.15,
        0.65,
        0.93,
    ]

    # Act
    result = simulate_performance(config, rng)

    # Assert
    assert result == 0.93
    assert rng.normal.call_count == 3


# QTY-001: Validate completed production units
@pytest.mark.parametrize(
    ("operating_minutes", "ideal_cycle_time", "performance", "expected"),
    [
        (240.0, 1.00, 0.90, 216),
        (197.0, 0.75, 0.90, 236),
        (200.0, 0.60, 0.95, 316),
        (0.0, 0.50, 0.90, 0),
        (240.0, 0.50, 1.00, 480),
        (0.5, 1.00, 0.90, 0),
    ],
)
def test_calculate_total_units_valid_inputs(
    operating_minutes: float,
    ideal_cycle_time: float,
    performance: float,
    expected: int,
) -> None:
    """Verify completed units for valid production inputs."""

    result = calculate_total_units(
        operating_minutes=operating_minutes,
        ideal_cycle_time=ideal_cycle_time,
        performance=performance,
    )

    assert result == expected
    assert isinstance(result, int)
    assert result >= 0


# QTY-002: Reject invalid operating minutes
@pytest.mark.parametrize(
    "operating_minutes",
    [
        -1.0,
        -0.01,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_calculate_total_units_invalid_operating_minutes(
    operating_minutes: float,
) -> None:
    """Reject negative and non-finite operating minutes."""

    with pytest.raises(ValueError, match="operating_minutes"):
        calculate_total_units(
            operating_minutes=operating_minutes,
            ideal_cycle_time=0.75,
            performance=0.90,
        )


# QTY-003 Invalid Ideal Cycle Time
@pytest.mark.parametrize(
    "ideal_cycle_time",
    [
        0.0,  # Case A: Division by zero
        -1.0,  # Case B: Negative cycle time
        -0.01,  # Case C: Negative boundary value
        float("nan"),  # Case D: Undefined numeric value (NaN)
        float("inf"),  # Case E: Positive infinity
        float("-inf"),  # Case F: Negative infinity
    ],
)
def test_calculate_total_units_invalid_ideal_cycle_time(
    ideal_cycle_time: float,
) -> None:
    """Reject non-positive and non-finite ideal cycle times."""
    with pytest.raises(ValueError, match="ideal_cycle_time"):
        calculate_total_units(
            operating_minutes=240.0,
            ideal_cycle_time=ideal_cycle_time,
            performance=0.90,
        )


# QTY-004 Invalid Performance
@pytest.mark.parametrize(
    "performance",
    [
        pytest.param(0.0, id="zero-performance-excluded"),
        pytest.param(-0.15, id="negative-performance"),
        pytest.param(1.0001, id="slightly-above-max-performance"),
        pytest.param(1.50, id="well-above-max-performance"),
        pytest.param(float("nan"), id="nan-performance"),
        pytest.param(float("inf"), id="positive-infinity-performance"),
        pytest.param(float("-inf"), id="negative-infinity-performance"),
    ],
)
def test_calculate_total_units_invalid_performance(
    performance: float,
) -> None:
    """Verify that calculate_total_units rejects non-finite or out-of-range performance values."""
    with pytest.raises(ValueError, match="performance"):
        calculate_total_units(
            operating_minutes=240.0,
            ideal_cycle_time=0.75,
            performance=performance,
        )


# QTY-005 Numerical Precision
@pytest.mark.parametrize(
    ("operating_minutes", "ideal_cycle_time", "performance", "expected"),
    [
        pytest.param(100.0, 1.0, 0.29, 29, id="binary-representation-0-29"),
        pytest.param(100.0, 1.0, 0.57, 57, id="multiplication-precision-0-57"),
        pytest.param(100.0, 1.0, 0.58, 58, id="multiplication-precision-0-58"),
        pytest.param(0.3, 0.1, 1.0, 3, id="division-precision-0-3-over-0-1"),
        pytest.param(
            28.99999999999, 1.0, 1.0, 28, id="incomplete-unit-no-artificial-rounding"
        ),
    ],
)
def test_calculate_total_units_numerical_precision(
    operating_minutes: float,
    ideal_cycle_time: float,
    performance: float,
    expected: int,
) -> None:
    """Verify exact integer output and prevent floating-point regression in unit calculations."""
    result = calculate_total_units(
        operating_minutes=operating_minutes,
        ideal_cycle_time=ideal_cycle_time,
        performance=performance,
    )
    assert type(result) is int
    assert result == expected


# INT-001 — Cardinality Preservation
def test_generate_production_quantities_cardinality(
    sample_production_records,
    sample_downtime_minutes,
):
    """Verify that the transformation preserves record count."""
    config = SimulationConfig()
    rng = np.random.default_rng(config.seed)

    expected_count = len(sample_production_records)

    result = generate_production_quantities(
        production_records=sample_production_records,
        downtime_minutes=sample_downtime_minutes,
        config=config,
        rng=rng,
    )

    assert len(result) == expected_count


# INT-002 — Production ID Preservation
def test_generate_production_quantities_preserves_ids(
    sample_production_records,
    sample_downtime_minutes,
):
    """Verify that production IDs, order and uniqueness are preserved."""
    config = SimulationConfig()
    rng = np.random.default_rng(config.seed)

    # Capture original IDs before transformation
    expected_ids = [record["production_id"] for record in sample_production_records]

    result = generate_production_quantities(
        production_records=sample_production_records,
        downtime_minutes=sample_downtime_minutes,
        config=config,
        rng=rng,
    )

    result_ids = [record["production_id"] for record in result]

    # Verify ID preservation and original order
    assert result_ids == expected_ids

    # Verify uniqueness
    assert len(result_ids) == len(set(result_ids))


# INT-003 — Input Immutability
def test_generate_production_quantities_does_not_mutate_inputs(
    sample_production_records,
    sample_downtime_minutes,
):
    """Verify input immutability and independent enriched records."""
    config = SimulationConfig()
    rng = np.random.default_rng(config.seed)

    # Create independent copies before transformation
    records_before = deepcopy(sample_production_records)
    downtime_before = deepcopy(sample_downtime_minutes)

    result = generate_production_quantities(
        production_records=sample_production_records,
        downtime_minutes=sample_downtime_minutes,
        config=config,
        rng=rng,
    )

    # Verify original inputs remain unchanged
    assert sample_production_records == records_before
    assert sample_downtime_minutes == downtime_before

    # Verify all output records are enriched
    assert all("total_units" in record for record in result)

    # Verify output records are independent objects
    assert all(
        original is not enriched
        for original, enriched in zip(
            sample_production_records,
            result,
            strict=True,
        )
    )


# INT-004 — Exact Production Quantities
def test_generate_production_quantities_exact_units(
    sample_production_records,
    sample_downtime_minutes,
):
    """Verify exact production quantities with controlled performance."""
    config = SimulationConfig()
    rng = np.random.default_rng(config.seed)

    with patch(
        "src.generate_synthetic_data.simulate_performance",
        return_value=0.90,
    ) as mock_performance:
        result = generate_production_quantities(
            production_records=sample_production_records,
            downtime_minutes=sample_downtime_minutes,
            config=config,
            rng=rng,
        )

    expected_units = {
        "P000001": 189,
        "P000002": 236,
        "P000003": 360,
    }

    actual_units = {record["production_id"]: record["total_units"] for record in result}

    assert actual_units == expected_units

    assert mock_performance.call_count == len(sample_production_records)


# INT-005 — Missing Downtime
def test_generate_production_quantities_missing_downtime(
    sample_production_records,
):
    """Verify that missing downtime defaults to zero minutes."""
    config = SimulationConfig()
    rng = np.random.default_rng(config.seed)

    with patch(
        "src.generate_synthetic_data.simulate_performance",
        return_value=0.90,
    ):
        result = generate_production_quantities(
            production_records=sample_production_records,
            downtime_minutes={},
            config=config,
            rng=rng,
        )

    expected_units = {
        "P000001": 216,
        "P000002": 288,
        "P000003": 360,
    }

    actual_units = {record["production_id"]: record["total_units"] for record in result}

    assert actual_units == expected_units


# INT-006 — Reproducibility
def test_generate_production_quantities_reproducibility(
    sample_production_records,
    sample_downtime_minutes,
):
    """Verify reproducibility using independent seeded generators."""
    config = SimulationConfig()

    rng_1 = np.random.default_rng(config.seed)
    rng_2 = np.random.default_rng(config.seed)

    result_1 = generate_production_quantities(
        production_records=sample_production_records,
        downtime_minutes=sample_downtime_minutes,
        config=config,
        rng=rng_1,
    )

    result_2 = generate_production_quantities(
        production_records=sample_production_records,
        downtime_minutes=sample_downtime_minutes,
        config=config,
        rng=rng_2,
    )

    assert result_1 == result_2


# INT-007 — Empty Input
def test_generate_production_quantities_empty_input():
    """Verify that empty production input returns an empty list."""
    config = SimulationConfig()
    rng = np.random.default_rng(config.seed)

    with patch(
        "src.generate_synthetic_data.simulate_performance",
    ) as mock_performance:
        result = generate_production_quantities(
            production_records=[],
            downtime_minutes={},
            config=config,
            rng=rng,
        )

    assert result == []

    mock_performance.assert_not_called()


# INT-008 — Full Simulation
def test_generate_production_quantities_full_simulation():
    """Verify production quantities across the full simulation."""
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

    # Generate downtime events
    downtime_records = generate_downtime_events(
        config,
        production_records,
        rng,
    )

    # Validate downtime events
    downtime_errors = validate_downtime_events(
        config=config,
        production_records=production_records,
        downtime_records=downtime_records,
    )

    assert downtime_errors == []

    # Aggregate downtime minutes
    downtime_minutes = aggregate_downtime_minutes(downtime_records)

    # Generate production quantities
    enriched_records = generate_production_quantities(
        production_records=production_records,
        downtime_minutes=downtime_minutes,
        config=config,
        rng=rng,
    )

    # A. Validate production record count
    assert len(enriched_records) == 1620

    # B. Validate production ID uniqueness
    production_ids = [record["production_id"] for record in enriched_records]

    assert len(set(production_ids)) == 1620

    # Initialize total production counter
    total_produced = 0

    for record in enriched_records:
        # D. Verify total_units field existence
        assert "total_units" in record

        units = record["total_units"]

        # E. Validate integer type and exclude boolean values
        assert isinstance(units, int) and not isinstance(units, bool)

        # F. Validate non-negative production quantities
        assert units >= 0

        # G. Calculate theoretical maximum production capacity
        production_id = record["production_id"]

        planned = Fraction(str(record["planned_minutes"]))

        downtime = Fraction(str(downtime_minutes.get(production_id, 0.0)))

        cycle_time = Fraction(str(record["ideal_cycle_time"]))

        operating_minutes = planned - downtime

        max_capacity = operating_minutes // cycle_time

        # Verify production does not exceed theoretical capacity
        assert units <= max_capacity

        total_produced += units

    # H. Validate positive accumulated production
    assert total_produced > 0
