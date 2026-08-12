"""Smoke tests for the agent core state machine."""

from ares.agent.core import AgentState


def test_state_enum_members_exist():
    assert AgentState.IDLE.value == "idle"
    assert AgentState.EXECUTING.value == "executing"
    assert AgentState.VERIFYING.value == "verifying"
    assert AgentState.COMPLETED.value == "completed"
    assert AgentState.ERROR.value == "error"
    assert AgentState.CANCELLED.value == "cancelled"


def test_terminal_states_included():
    values = {state.value for state in AgentState}
    assert {"completed", "cancelled", "error"} <= values


def test_enum_round_trip_from_value():
    assert AgentState("executing") is AgentState.EXECUTING

