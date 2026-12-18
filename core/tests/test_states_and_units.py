from core.states import STATE_CHOICES, STATES, is_valid_state_code
from core.units import DEFAULT_UNIT, Unit


def test_current_states_and_union_territories():
    assert len(STATES) == 36  # 28 states and 8 union territories
    assert STATES["32"] == "Kerala"
    assert STATES["37"] == "Andhra Pradesh"
    assert STATES["38"] == "Ladakh"
    assert STATES["26"] == "Dadra and Nagar Haveli and Daman and Diu"


def test_retired_and_special_codes_are_left_out():
    for code in ["25", "28", "96", "97", "99"]:
        assert not is_valid_state_code(code)


def test_codes_are_two_digit_strings():
    assert all(len(code) == 2 and code.isdigit() for code in STATES)
    assert is_valid_state_code("32")
    assert not is_valid_state_code(32)
    assert not is_valid_state_code(None)


def test_choices_are_sorted_by_name():
    names = [name for _, name in STATE_CHOICES]
    assert names == sorted(names)
    assert dict(STATE_CHOICES) == STATES


def test_units_match_the_contract():
    assert Unit.values == ["nos", "rft", "sqft", "set"]
    assert DEFAULT_UNIT == "nos"
