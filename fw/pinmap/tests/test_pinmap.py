# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import pinmap  # noqa: E402

G0B1 = pinmap.load_st(pinmap.G0B1_XML)
G0B0 = pinmap.load_st(pinmap.G0B0_XML)


@pytest.fixture
def kv():
    return pinmap.parse_ioc()


@pytest.fixture
def board():
    return pinmap.load_board()


def errors(kv, board):
    return pinmap.check(kv, board, G0B1, G0B0)


def test_committed_pin_map_passes(kv, board):
    assert errors(kv, board) == []


def test_generated_files_are_up_to_date():
    assert pinmap.main(["--check"]) == 0


def test_signal_on_a_pin_that_cannot_carry_it(kv, board):
    kv["PC6.Signal"] = "S_TIM4_CH1"
    assert any("TIM4_CH1 is not available" in e for e in errors(kv, board))


def test_g0b1_only_peripheral_is_rejected(kv, board):
    kv["PA0.Signal"] = "S_TIM2_CH1"  # exists on the G0B1, not the G0B0
    errs = errors(kv, board)
    assert any("STM32G0B0" in e and "TIM2_CH1" in e for e in errs)
    assert any("lacks (ADR 0010)" in e for e in errs)


def test_dac_needs_its_g0b0_replacement(kv, board):
    b = copy.deepcopy(board)
    del b["mcu"]["LIGHT_SET"]["g0b0"]
    assert any("DAC1_OUT1 is not available on this pin of the STM32G0B0" in e for e in errors(kv, b))


def test_cubemx_dac_name_is_accepted(kv, board):
    kv["PA4.Signal"] = "COMP_DAC11_group"
    assert errors(kv, board) == []


def test_alt_signal_is_checked(kv, board):
    b = copy.deepcopy(board)
    b["mcu"].setdefault("SERVO_OUT", {})["alt"] = ["TIM3_CH1"]
    assert any("TIM3_CH1 is not available" in e for e in errors(kv, b))


@pytest.mark.parametrize("pin", ["PA9 [PA11]", "PF2-NRST"])
def test_never_assigned_pins(kv, board, pin):
    n = int(kv["Mcu.PinsNb"])
    kv[f"Mcu.Pin{n}"], kv["Mcu.PinsNb"] = pin, str(n + 1)
    kv[f"{pin}.Signal"] = "GPIO_Output"
    assert any("must never be assigned" in e for e in errors(kv, board))


def test_weak_pin_as_output(kv, board):
    kv["PC13.Signal"] = "GPIO_Output"
    assert any("weak pin" in e for e in errors(kv, board))


def test_exti_must_match_pin_number(kv, board):
    kv["PC12.Signal"] = "GPXTI11"
    assert any("does not match the pin number" in e for e in errors(kv, board))


def test_duplicate_label(kv, board):
    kv["PC9.GPIO_Label"] = "DIR2"
    assert any("label DIR2" in e for e in errors(kv, board))


def test_link_net_must_be_an_mcu_label(kv, board):
    b = copy.deepcopy(board)
    b["link"]["13"] = "NOT_A_NET"
    assert any("link pin 13" in e for e in errors(kv, b))


def test_12v_next_to_a_signal_is_rejected(kv, board):
    b = copy.deepcopy(board)
    b["link"]["9"], b["link"]["13"] = "I2C_INT_SCL", "GND"
    assert any("(+12V_EXT) is next to 9" in e for e in errors(kv, b))


def test_board_entry_without_label(kv, board):
    b = copy.deepcopy(board)
    b["mcu"]["NO_SUCH_NET"] = {"bias": "pull-down"}
    assert any("[mcu.NO_SUCH_NET]" in e for e in errors(kv, b))


def test_pin_list_has_every_position(kv, board):
    import json
    rows = json.loads(pinmap.gen_pin_list(kv, board, G0B1))["pins"]
    assert [r["number"] for r in rows] == list(range(1, 65))
    assert {r["name"] for r in rows if r["number"] in (43, 44)} == {"PA11 [PA9]", "PA12 [PA10]"}

def test_netlist_compare(tmp_path):
    f = tmp_path / "net.xml"
    f.write_text('<export><nets>'
                 '<net name="/mcu/FAN_TACH"><node ref="U801" pin="1"/></net>'
                 '<net name="Net-(U801-PD5)"><node ref="U801" pin="55"/><node ref="R806" pin="1"/></net>'
                 '<net name="/TMC_UART"><node ref="R806" pin="2"/></net>'
                 '<net name="/WRONG"><node ref="U801" pin="2"/></net>'
                 '</nets></export>', encoding="utf-8")
    rows = [{"number": 1, "name": "PC11", "type": "I/O", "net": "FAN_TACH"},
            {"number": 55, "name": "PD5", "type": "I/O", "net": "TMC_UART"},
            {"number": 2, "name": "PC12", "type": "I/O", "net": "RIGHT"}]
    errors, notes = pinmap.check_netlist(rows, *pinmap.netlist_pins(f))
    assert [e.split(":")[0] for e in errors] == ["pin 2 PC12"]
    assert "through R806" in notes[0]
