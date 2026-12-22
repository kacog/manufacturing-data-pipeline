from copy import deepcopy
from datetime import datetime, timedelta
from fractions import Fraction
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from src.generate_synthetic_data import (
    QUALITY_DEFECT_TYPES,
    SimulationConfig,
    aggregate_downtime_minutes,
    calculate_operating_minutes,
    calculate_total_units,
    generate_downtime_events,
    generate_master_data,
    generate_production_quantities,
    generate_production_schedule,
    generate_quality_events,
    main,
    simulate_performance,
    validate_downtime_events,
    validate_quality_events,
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


@pytest.fixture
def quality_production_records():
    """Return controlled production records for quality validation."""

    timezone = ZoneInfo("America/Bogota")

    start = datetime(2026, 9, 1, 6, 0, tzinfo=timezone)

    return [
        {
            "production_id": "P000001",
            "start_time": start,
            "end_time": start + timedelta(hours=4),
            "total_units": 100,
        },
        {
            "production_id": "P000002",
            "start_time": start + timedelta(hours=4),
            "end_time": start + timedelta(hours=8),
            "total_units": 50,
        },
        {
            "production_id": "P000003",
            "start_time": start + timedelta(hours=8),
            "end_time": start + timedelta(hours=12),
            "total_units": 0,
        },
    ]


@pytest.fixture
def valid_quality_event():
    """Return a valid quality event."""

    return {
        "quality_event_id": "Q000001",
        "production_id": "P000001",
        "event_time": datetime(
            2026,
            9,
            1,
            8,
            0,
            tzinfo=ZoneInfo("America/Bogota"),
        ),
        "defect_type": "Underfilling",
        "rejected_units": 10,
    }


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


# QLT-VAL-001
def test_validate_quality_events_valid(
    quality_production_records,
    valid_quality_event,
):
    """QLT-VAL-001: Valid quality events must produce no errors."""

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    assert errors == []


# QLT-VAL-002
def test_validate_quality_events_empty(
    quality_production_records,
):
    """QLT-VAL-002: Production without quality events is valid."""

    errors = validate_quality_events(
        quality_production_records,
        [],
    )

    assert errors == []


# QLT-VAL-003
def test_validate_quality_events_duplicate_id(
    quality_production_records,
    valid_quality_event,
):
    """QLT-VAL-003: Duplicate quality event IDs must be detected."""

    duplicate_event = deepcopy(valid_quality_event)

    duplicate_event["rejected_units"] = 5

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event, duplicate_event],
    )

    assert len(errors) == 1
    assert "DQ-010" in errors[0]


# QLT-VAL-004
def test_validate_quality_events_unknown_production(
    quality_production_records,
    valid_quality_event,
):
    """QLT-VAL-004: Unknown production IDs must be detected."""

    valid_quality_event["production_id"] = "P999999"

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    assert len(errors) == 1
    assert "DQ-011" in errors[0]


# QLT-VAL-005
@pytest.mark.parametrize(
    "field",
    [
        "quality_event_id",
        "production_id",
        "event_time",
        "defect_type",
        "rejected_units",
    ],
)
def test_validate_quality_events_null_fields(
    quality_production_records,
    valid_quality_event,
    field,
):
    """QLT-VAL-005: Required fields must not be null."""

    valid_quality_event[field] = None

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    assert len(errors) == 1
    assert "DQ-012" in errors[0]
    assert field in errors[0]


# QLT-VAL-006
@pytest.mark.parametrize(
    "invalid_units",
    [
        -1,
        -100,
        2.5,
        "10",
        True,
        False,
    ],
)
def test_validate_quality_events_invalid_rejected_units(
    quality_production_records,
    valid_quality_event,
    invalid_units,
):
    """QLT-VAL-006: Rejected units must be non-negative integers."""

    valid_quality_event["rejected_units"] = invalid_units

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    assert len(errors) == 1
    assert "DQ-005" in errors[0]


# QLT-VAL-007
@pytest.mark.parametrize(
    "rejected_units",
    [0, 1, 50, 99, 100],
)
def test_validate_quality_events_valid_rejected_units(
    quality_production_records,
    valid_quality_event,
    rejected_units,
):
    """QLT-VAL-007: Valid rejection boundaries must be accepted."""

    valid_quality_event["rejected_units"] = rejected_units

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    assert errors == []


# QLT-VAL-008
def test_validate_quality_events_excessive_aggregated_rejections(
    quality_production_records,
    valid_quality_event,
):
    """QLT-VAL-008: Aggregated rejections cannot exceed production."""

    events = []

    event_data = [
        ("Q000001", "P000001", 40),
        ("Q000002", "P000002", 10),
        ("Q000003", "P000001", 35),
        ("Q000004", "P000002", 15),
        ("Q000005", "P000001", 30),
    ]

    for event_id, production_id, rejected_units in event_data:
        event = deepcopy(valid_quality_event)

        event["quality_event_id"] = event_id
        event["production_id"] = production_id
        event["rejected_units"] = rejected_units

        if production_id == "P000002":
            event["event_time"] += timedelta(hours=4)

        events.append(event)

    errors = validate_quality_events(
        quality_production_records,
        events,
    )

    assert len(errors) == 1
    assert "DQ-006" in errors[0]
    assert "P000001" in errors[0]
    assert "105" in errors[0]


# QLT-VAL-009


@pytest.mark.parametrize(
    ("offset_seconds", "is_valid"),
    [
        (-1, False),
        (0, True),
        (7200, True),
        (14399, True),
        (14400, False),
        (14401, False),
    ],
)
def test_validate_quality_events_time_boundaries(
    quality_production_records,
    valid_quality_event,
    offset_seconds,
    is_valid,
):
    """QLT-VAL-009: Validate production window boundaries."""

    production_start = quality_production_records[0]["start_time"]

    valid_quality_event["event_time"] = production_start + timedelta(
        seconds=offset_seconds
    )

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    if is_valid:
        assert errors == []
    else:
        assert len(errors) == 1
        assert "DQ-014" in errors[0]


# QLT-VAL-010
@pytest.mark.parametrize(
    "invalid_timestamp",
    [
        datetime(2026, 9, 1, 8, 0),
        "2026-09-01 08:00:00",
        123456789,
    ],
)
def test_validate_quality_events_invalid_timestamp(
    quality_production_records,
    valid_quality_event,
    invalid_timestamp,
):
    """QLT-VAL-010: Reject invalid or timezone-naive timestamps."""

    valid_quality_event["event_time"] = invalid_timestamp

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    assert len(errors) == 1
    assert "DQ-014" in errors[0]


# QLT-VAL-011
@pytest.mark.parametrize(
    "invalid_defect",
    [
        "Unknown defect",
        "",
        "UnderfillingX",
    ],
)
def test_validate_quality_events_invalid_defect_type(
    quality_production_records,
    valid_quality_event,
    invalid_defect,
):
    """QLT-VAL-011: Reject defect types outside the catalog."""

    valid_quality_event["defect_type"] = invalid_defect

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    assert len(errors) == 1
    assert "Invalid defect type" in errors[0]


# QLT-VAL-012
def test_validate_quality_events_zero_production(
    quality_production_records,
    valid_quality_event,
):
    """QLT-VAL-012: Reject positive rejections without production."""

    valid_quality_event["production_id"] = "P000003"

    valid_quality_event["event_time"] = datetime(
        2026,
        9,
        1,
        15,
        0,
        tzinfo=ZoneInfo("America/Bogota"),
    )

    valid_quality_event["rejected_units"] = 1

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    assert len(errors) == 1
    assert "DQ-006" in errors[0]
    assert "P000003" in errors[0]


# QLT-VAL-013
@pytest.mark.parametrize(
    "field",
    [
        "quality_event_id",
        "production_id",
        "event_time",
        "defect_type",
        "rejected_units",
    ],
)
def test_validate_quality_events_missing_fields(
    quality_production_records,
    valid_quality_event,
    field,
):
    """QLT-VAL-013: Detect missing required fields."""

    del valid_quality_event[field]

    errors = validate_quality_events(
        quality_production_records,
        [valid_quality_event],
    )

    assert len(errors) == 1
    assert "DQ-012" in errors[0]
    assert field in errors[0]


# QLT-VAL-014
def test_validate_quality_events_multiple_errors(
    quality_production_records,
    valid_quality_event,
):
    """QLT-VAL-014: Collect independent validation errors."""

    unknown_production = deepcopy(valid_quality_event)
    unknown_production["quality_event_id"] = "Q000002"
    unknown_production["production_id"] = "P999999"

    negative_rejections = deepcopy(valid_quality_event)
    negative_rejections["quality_event_id"] = "Q000003"
    negative_rejections["rejected_units"] = -5

    invalid_time = deepcopy(valid_quality_event)
    invalid_time["quality_event_id"] = "Q000004"
    invalid_time["event_time"] += timedelta(hours=10)

    events = [
        valid_quality_event,
        unknown_production,
        negative_rejections,
        invalid_time,
    ]

    errors = validate_quality_events(
        quality_production_records,
        events,
    )

    assert len(errors) == 3
    assert any("DQ-011" in error for error in errors)
    assert any("DQ-005" in error for error in errors)
    assert any("DQ-014" in error for error in errors)


def test_generate_quality_events_controlled(
    quality_production_records,
):
    """QLT-GEN-001: Generate controlled quality events."""

    config = SimulationConfig()

    production = deepcopy(quality_production_records[0])
    production["total_units"] = 15

    rng = Mock()

    rng.integers.side_effect = [
        3,
        8,
        3600,
        5,
        7200,
        2,
        10800,
    ]

    rng.choice.return_value = "Underfilling"

    events = generate_quality_events(
        config,
        [production],
        rng,
    )

    assert len(events) == 3

    assert [event["rejected_units"] for event in events] == [8, 5, 2]

    assert sum(event["rejected_units"] for event in events) == 15

    assert [event["quality_event_id"] for event in events] == [
        "Q000001",
        "Q000002",
        "Q000003",
    ]

    assert all(event["production_id"] == "P000001" for event in events)

    assert all(event["defect_type"] == "Underfilling" for event in events)

    assert [event["event_time"] for event in events] == [
        production["start_time"] + timedelta(hours=1),
        production["start_time"] + timedelta(hours=2),
        production["start_time"] + timedelta(hours=3),
    ]

    assert rng.integers.call_args_list[5].args == (1, 3)


def test_generate_quality_events_zero_production(
    quality_production_records,
):
    """QLT-GEN-002: Zero production must generate no events."""

    config = SimulationConfig()

    rng = Mock()

    events = generate_quality_events(
        config,
        [quality_production_records[2]],
        rng,
    )

    assert events == []

    rng.integers.assert_not_called()
    rng.choice.assert_not_called()


def test_generate_quality_events_zero_events(
    quality_production_records,
):
    """QLT-GEN-003: Allow production without rejection events."""

    config = SimulationConfig()

    rng = Mock()
    rng.integers.return_value = 0

    events = generate_quality_events(
        config,
        [quality_production_records[0]],
        rng,
    )

    assert events == []

    rng.integers.assert_called_once_with(0, 4)
    rng.choice.assert_not_called()


def test_generate_quality_events_exhausted_units(
    quality_production_records,
):
    """QLT-GEN-004: Stop generating events when units are exhausted."""

    config = SimulationConfig()

    production = deepcopy(quality_production_records[0])
    production["total_units"] = 5

    rng = Mock()

    rng.integers.side_effect = [
        3,
        5,
        3600,
    ]

    rng.choice.return_value = "Underfilling"

    events = generate_quality_events(
        config,
        [production],
        rng,
    )

    assert len(events) == 1
    assert events[0]["rejected_units"] == 5

    assert rng.integers.call_count == 3
    assert rng.integers.call_args_list[1].args == (1, 6)


def test_generate_quality_events_insufficient_remaining_units(
    quality_production_records,
):
    """QLT-GEN-005: Stop when remaining units fall below the minimum."""

    config = SimulationConfig(
        min_rejected_units=3,
        max_rejected_units=8,
    )

    production = deepcopy(quality_production_records[0])
    production["total_units"] = 10

    rng = Mock()

    rng.integers.side_effect = [
        3,
        8,
        3600,
    ]

    rng.choice.return_value = "Underfilling"

    events = generate_quality_events(
        config,
        [production],
        rng,
    )

    assert len(events) == 1
    assert events[0]["rejected_units"] == 8
    assert rng.integers.call_count == 3


def test_generate_quality_events_continue_after_zero_production(
    quality_production_records,
):
    """QLT-GEN-006: Continue processing after zero production."""

    config = SimulationConfig()

    records = [
        quality_production_records[2],
        quality_production_records[0],
    ]

    rng = Mock()

    rng.integers.side_effect = [
        1,
        5,
        3600,
    ]

    rng.choice.return_value = "Underfilling"

    events = generate_quality_events(
        config,
        records,
        rng,
    )

    assert len(events) == 1
    assert events[0]["production_id"] == "P000001"
    assert events[0]["rejected_units"] == 5


@pytest.mark.parametrize(
    ("config_values", "expected_error"),
    [
        (
            {"min_quality_events": -1},
            "Invalid quality event limits",
        ),
        (
            {"min_quality_events": 5, "max_quality_events": 3},
            "Invalid quality event limits",
        ),
        (
            {"min_rejected_units": 0},
            "Invalid rejected unit limits",
        ),
        (
            {"min_rejected_units": -1},
            "Invalid rejected unit limits",
        ),
        (
            {"min_rejected_units": 10, "max_rejected_units": 5},
            "Invalid rejected unit limits",
        ),
    ],
)
def test_generate_quality_events_invalid_config(
    quality_production_records,
    config_values,
    expected_error,
):
    """QLT-GEN-007: Reject invalid simulation configurations."""

    config = SimulationConfig(**config_values)

    rng = np.random.default_rng(config.seed)

    with pytest.raises(ValueError, match=expected_error):
        generate_quality_events(
            config,
            quality_production_records,
            rng,
        )


def test_generate_quality_events_reproducibility(
    quality_production_records,
):
    """QLT-GEN-008: Equal seeds must generate identical events."""

    config = SimulationConfig(
        min_quality_events=1,
        max_quality_events=3,
    )

    rng_1 = np.random.default_rng(config.seed)
    rng_2 = np.random.default_rng(config.seed)

    events_1 = generate_quality_events(
        config,
        quality_production_records,
        rng_1,
    )

    events_2 = generate_quality_events(
        config,
        quality_production_records,
        rng_2,
    )

    assert events_1
    assert events_1 == events_2


def test_generate_quality_events_does_not_mutate_inputs(
    quality_production_records,
):
    """QLT-GEN-009: Preserve original production records."""

    config = SimulationConfig(
        min_quality_events=1,
        max_quality_events=3,
    )

    rng = np.random.default_rng(config.seed)

    original_records = deepcopy(quality_production_records)

    events = generate_quality_events(
        config,
        quality_production_records,
        rng,
    )

    assert events
    assert quality_production_records == original_records


@pytest.mark.parametrize("seed", [0, 1, 42, 100, 999])
def test_generate_quality_events_integrity(
    quality_production_records,
    seed,
):
    """QLT-GEN-010: Generated events must satisfy quality rules."""

    config = SimulationConfig(
        seed=seed,
        min_quality_events=1,
        max_quality_events=3,
    )

    rng = np.random.default_rng(config.seed)

    events = generate_quality_events(
        config,
        quality_production_records,
        rng,
    )

    errors = validate_quality_events(
        quality_production_records,
        events,
    )

    assert events
    assert errors == []

    event_ids = [event["quality_event_id"] for event in events]

    assert len(event_ids) == len(set(event_ids))

    assert all(event["defect_type"] in QUALITY_DEFECT_TYPES for event in events)

    assert all(
        1 <= event["rejected_units"] <= config.max_rejected_units for event in events
    )

    assert all(event["production_id"] != "P000003" for event in events)

    for production in quality_production_records:
        production_events = [
            event
            for event in events
            if event["production_id"] == production["production_id"]
        ]

        total_rejected = sum(event["rejected_units"] for event in production_events)

        assert total_rejected <= production["total_units"]

        if production["total_units"] > 0:
            assert 1 <= len(production_events) <= 3


def test_generate_quality_events_negative_production(
    quality_production_records,
):
    """QLT-GEN-011: Reject negative production quantities."""

    config = SimulationConfig()

    production = deepcopy(quality_production_records[0])
    production["total_units"] = -1

    rng = np.random.default_rng(config.seed)

    with pytest.raises(ValueError, match="Total units cannot be negative"):
        generate_quality_events(
            config,
            [production],
            rng,
        )


@pytest.mark.parametrize(
    ("duration", "expected_error"),
    [
        (timedelta(hours=-1), "Invalid production window"),
        (timedelta(seconds=0), "Invalid production window"),
        (
            timedelta(milliseconds=500),
            "Production window must be at least one second",
        ),
    ],
)
def test_generate_quality_events_invalid_production_window(
    quality_production_records,
    duration,
    expected_error,
):
    """QLT-GEN-012: Reject invalid production windows."""

    config = SimulationConfig()

    production = deepcopy(quality_production_records[0])

    production["end_time"] = production["start_time"] + duration

    rng = np.random.default_rng(config.seed)

    with pytest.raises(ValueError, match=expected_error):
        generate_quality_events(
            config,
            [production],
            rng,
        )


def test_generate_quality_events_empty_production():
    """QLT-GEN-013: Empty production input returns no events."""

    config = SimulationConfig()

    rng = Mock()

    events = generate_quality_events(
        config,
        [],
        rng,
    )

    assert events == []
    rng.integers.assert_not_called()
    rng.choice.assert_not_called()


def test_full_simulation_reproducibility_with_quality():
    """INT-009: Verify reproducibility of all synthetic datasets."""

    production_1, downtime_1, quality_1 = main()

    production_2, downtime_2, quality_2 = main()

    # Verify non-empty datasets
    assert production_1
    assert downtime_1
    assert quality_1

    # Verify expected production cardinality
    assert len(production_1) == 1620

    # Verify complete dataset reproducibility
    assert production_1 == production_2
    assert downtime_1 == downtime_2
    assert quality_1 == quality_2

    # Verify production ID uniqueness
    production_ids = {record["production_id"] for record in production_1}

    assert len(production_ids) == len(production_1)

    # Verify downtime referential integrity
    assert all(event["production_id"] in production_ids for event in downtime_1)

    # Verify quality referential integrity
    assert all(event["production_id"] in production_ids for event in quality_1)

    # Verify global production balance
    total_units = sum(record["total_units"] for record in production_1)

    total_rejected = sum(event["rejected_units"] for event in quality_1)

    assert total_units > 0
    assert 0 <= total_rejected <= total_units

    # Verify rejection limits independently per production
    rejected_by_production = {}

    for event in quality_1:
        production_id = event["production_id"]

        rejected_by_production[production_id] = (
            rejected_by_production.get(production_id, 0) + event["rejected_units"]
        )

    for record in production_1:
        rejected = rejected_by_production.get(
            record["production_id"],
            0,
        )

        assert 0 <= rejected <= record["total_units"]
