import pytest

from circuit_file import (
    CircuitBreaker,
    CircuitBreakerMonitor,
    CircuitBreakerError,
    STATE_CLOSED,
    STATE_OPEN,
    STATE_HALF_OPEN,
)

@pytest.fixture
def circuit_success(function):
    return CircuitBreaker()(function)

@pytest.fixture
def circuit_failure(function, function_call_error):
    return CircuitBreaker(
        failure_threshold=1,
        name="circuit_failure",
    )(function)


@pytest.fixture
def circuit_threshold_1(function):
    return CircuitBreaker(
        failure_threshold=1,
        name="threshold_1"
    )(function)

@pytest.fixture
def circuit_threshold_1_timeout_1(function):
    return CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=1,
        name="threshold_1_t"
    )(function)

@pytest.fixture
def circuit_threshold_2_timeout_1(function):
    return CircuitBreaker(
        failure_threshold=2,
        recovery_timeout=1,
        name="threshold_2",
    )(function)


@pytest.fixture
def circuit_threshold_3_timeout_1(function):
    return CircuitBreaker(
        failure_threshold=3,
        recovery_timeout=1,
        name="threshold_3",
    )(function)

async def test_circuit_pass_through(
    resolve_call, circuit_success, function_call_return_value
):
    assert await resolve_call(circuit_success()) == function_call_return_value

@pytest.mark.usefixtures(
    "circuit_success",
    "circuit_failure",
    "circuit_threshold_1",
    "circuit_threshold_1_timeout_1",
    "circuit_threshold_2_timeout_1",
    "circuit_threshold_3_timeout_1",
)
async def test_circuitbreaker_monitor(
    resolve_call, circuit_failure, function_call_error
):
    assert CircuitBreakerMonitor.all_closed() is True
    assert len(list(CircuitBreakerMonitor.get_circuits())) == 6
    assert len(list(CircuitBreakerMonitor.get_closed())) == 6
    assert len(list(CircuitBreakerMonitor.get_open())) == 0

    with pytest.raises(function_call_error):
        await resolve_call(circuit_failure())
    
    assert CircuitBreakerMonitor.all_closed() is False
    assert len(list(CircuitBreakerMonitor.get_circuits())) == 6
    assert len(list(CircuitBreakerMonitor.get_closed())) == 5
    assert len(list(CircuitBreakerMonitor.get_open())) == 1

async def test_threshold_hit_prevents_consequent_calls(
    resolve_call, mock_function_call, circuit_threshold_1, function_call_error
):
    circuitbreaker = CircuitBreakerMonitor .get('threshold_1')

    assert circuitbreaker.closed

    with pytest.raises(function_call_error):
        await resolve_call(circuit_threshold_1())
    
    assert circuitbreaker.opened

    with pytest.raises(CircuitBreakerError):
        await resolve_call(circuit_threshold_1())
    
    mock_function_call.assert_called_once_with()


async def test_circuitbreaker_recover_half_open(
    resolve_call, mock_function_call, circuit_threshold_3_timeout_1, sleep
):
    circuitbreaker = CircuitBreakerMonitor.get('threshold_3')

    assert circuitbreaker.closed
    assert circuitbreaker.state == STATE_CLOSED

    assert await resolve_call(circuit_threshold_3_timeout_1())

    mock_function_call.side_effect = IOError('Connection refused')

    with pytest.raises(IOError):
        assert await resolve_call(circuit_threshold_3_timeout_1())
    
    assert circuitbreaker.closed
    assert circuitbreaker.failure_count == 1

    with pytest.raises(IOError):
        assert await resolve_call(circuit_threshold_3_timeout_1())
    
    assert circuitbreaker.closed
    assert circuitbreaker.failure_count == 2

    with pytest.raises(IOError):
        assert await resolve_call(circuit_threshold_3_timeout_1())
    
    assert circuitbreaker.opened
    assert circuitbreaker.state == STATE_OPEN
    assert circuitbreaker.failure_count == 3
    assert 0 < circuitbreaker.open_remaining <= 1

    with pytest.raises(CircuitBreakerError):
        assert await resolve_call(circuit_threshold_3_timeout_1())
    
    assert circuitbreaker.opened
    assert circuitbreaker.failure_count == 3
    assert 0 < circuitbreaker.open_remaining <= 1

    with pytest.raises(CircuitBreakerError):
        assert await resolve_call(circuit_threshold_3_timeout_1())

    assert circuitbreaker.opened
    assert circuitbreaker.failure_count == 3
    assert 0 < circuitbreaker.open_remaining <= 1

    await sleep(1)

    assert not circuitbreaker.closed
    assert circuitbreaker.open_remaining < 0
    assert circuitbreaker.state == STATE_HALF_OPEN

    with pytest.raises(IOError):
        assert await resolve_call(circuit_threshold_3_timeout_1())
    
    assert circuitbreaker.opened
    assert circuitbreaker.failure_count == 4
    assert 0 < circuitbreaker.open_remaining <= 1
    
    with pytest.raises(CircuitBreakerError):
        assert await resolve_call(circuit_threshold_3_timeout_1())

async def test_circuitbreaker_should_open_after_any_failed_in_half_state(
    resolve_call, mock_function_call, circuit_threshold_1_timeout_1, sleep
):
    circuitbreaker =  CircuitBreakerMonitor.get('threshold_1_t')

    assert circuitbreaker.closed
    assert circuitbreaker.state == STATE_CLOSED

    assert await resolve_call(circuit_threshold_1_timeout_1())

    mock_function_call.side_effect = IOError('Connection refused')

    with pytest.raises(IOError):
        assert await resolve_call(circuit_threshold_1_timeout_1())
    
    assert circuitbreaker.opened
    assert circuitbreaker.state == STATE_OPEN
    assert circuitbreaker.failure_count == 1
    assert 0 < circuitbreaker.open_remaining <= 1

    with pytest.raises(CircuitBreakerError):
        assert await resolve_call(circuit_threshold_1_timeout_1())
    
    assert circuitbreaker.opened
    assert circuitbreaker.failure_count == 1
    assert 0 < circuitbreaker.open_remaining <= 1

    await sleep(1)

    assert not circuitbreaker.closed
    assert circuitbreaker.failure_count == 1
    assert circuitbreaker.open_remaining < 0
    assert circuitbreaker.state == STATE_HALF_OPEN
    assert circuitbreaker.attempts == 0

    mock_function_call.side_effect = None

    assert await resolve_call(circuit_threshold_1_timeout_1())

    assert circuitbreaker.half_open
    assert circuitbreaker.state == STATE_HALF_OPEN
    assert circuitbreaker.failure_count == 1
    assert circuitbreaker.attempts == 1

    assert await resolve_call(circuit_threshold_1_timeout_1())

    assert circuitbreaker.half_open
    assert circuitbreaker.state == STATE_HALF_OPEN
    assert circuitbreaker.failure_count == 1
    assert circuitbreaker.attempts == 2

    # assert await resolve_call(circuit_threshold_1_timeout_1())

    # assert circuitbreaker.half_open
    # assert circuitbreaker.state == STATE_HALF_OPEN
    # assert circuitbreaker.failure_count == 1
    # assert circuitbreaker.attempts == 3

    mock_function_call.side_effect = IOError('Connection refused')

    with pytest.raises(IOError):
        assert await resolve_call(circuit_threshold_1_timeout_1())
    
    assert not circuitbreaker.half_open
    assert circuitbreaker.state == STATE_OPEN
    assert circuitbreaker.failure_count == 2
    assert circuitbreaker.attempts == 0

    with pytest.raises(CircuitBreakerError):
        assert await resolve_call(circuit_threshold_1_timeout_1())


async def test_circuitbreaker_closes_after_max_attempts_successful_calls(
    resolve_call, mock_function_call, circuit_threshold_2_timeout_1, sleep
):
    circuitbreaker = CircuitBreakerMonitor.get('threshold_2')

    assert str(circuitbreaker) == 'threshold_2'

    assert circuitbreaker.closed
    assert circuitbreaker.state == STATE_CLOSED
    assert circuitbreaker.failure_count == 0

    assert await resolve_call(circuit_threshold_2_timeout_1())

    mock_function_call.side_effect = IOError('Connection refused')

    with pytest.raises(IOError):
        await resolve_call(circuit_threshold_2_timeout_1())
    assert circuitbreaker.closed
    assert circuitbreaker.failure_count == 1

    with pytest.raises(IOError):
        await resolve_call(circuit_threshold_2_timeout_1())
    
    assert circuitbreaker.opened
    assert circuitbreaker.failure_count == 2
    assert 0 < circuitbreaker.open_remaining <= 1

    mock_function_call.side_effect = None

    with pytest.raises(CircuitBreakerError):
        await resolve_call(circuit_threshold_2_timeout_1())
    
    assert circuitbreaker.opened
    assert circuitbreaker.failure_count == 2
    assert 0 < circuitbreaker.open_remaining <= 1

    await sleep(1)

    assert not circuitbreaker.closed
    assert circuitbreaker.failure_count == 2
    assert circuitbreaker.open_remaining < 0 
    assert circuitbreaker.state == STATE_HALF_OPEN
    
    assert await resolve_call(circuit_threshold_2_timeout_1())

    assert circuitbreaker.half_open
    assert circuitbreaker.failure_count == 2
    assert circuitbreaker.attempts == 1

    assert await resolve_call(circuit_threshold_2_timeout_1())

    assert circuitbreaker.half_open
    assert circuitbreaker.failure_count == 2
    assert circuitbreaker.attempts == 2

    assert await resolve_call(circuit_threshold_2_timeout_1())

    assert not circuitbreaker.half_open
    assert circuitbreaker.state == STATE_CLOSED
    assert circuitbreaker.failure_count == 0
    assert circuitbreaker.attempts == 0

    assert await resolve_call(circuit_threshold_2_timeout_1())
    assert await resolve_call(circuit_threshold_2_timeout_1())
    assert await resolve_call(circuit_threshold_2_timeout_1())
    
    # assert not circuitbreaker.half_open
    # assert circuitbreaker.state == STATE_CLOSED
    # assert circuitbreaker.failure_count == 0
    # assert circuitbreaker.attempts == 0



