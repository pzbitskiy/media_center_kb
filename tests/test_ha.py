"""HA device tests"""

from types import SimpleNamespace

import pytest
from ha_mqtt_discoverable.sensors import BinarySensor

from media_center_kb.ha import CachedBinarySensor, CachedSwitch, SmartOutletHaDevice

# pylint: disable=protected-access


class EntityMock:
    """records the last state or value published"""

    def __init__(self):
        self.value = None

    def update_state(self, state: bool):
        """Switch / BinarySensor"""
        self.value = state

    def set_value(self, value: float):
        """Number"""
        self.value = value


SWITCHES = ["_tv_switch", "_turntable_switch", "_bt_switch", "_printer_switch"]
VOLUMES = ["_tv_volume", "_turntable_volume", "_bt_volume"]


def ha_device(states, restored=None):
    """HA device with mocked entities and devices, airplay plays over the restored device"""
    device = SmartOutletHaDevice.__new__(SmartOutletHaDevice)
    device._devices = {
        name: SimpleNamespace(volume=vol, state=lambda on=on: on)
        for name, (vol, on) in states.items()
    }
    device._devices["airplay"].restores = (
        lambda source: restored is not None and source is device._devices[restored]
    )
    mocks = {name: EntityMock() for name in VOLUMES + SWITCHES + ["_airplay_active"]}
    for name, mock in mocks.items():
        setattr(device, name, mock)
    return device, mocks


def test_update_all():
    """all devices are synced to HA"""
    device, mocks = ha_device(
        {
            "tv": (10, False),
            "turntable": (20, False),
            "bt": (30, True),
            "printer": (None, True),
            "airplay": (None, False),
        }
    )

    device.update_all()

    assert {name: mock.value for name, mock in mocks.items()} == {
        "_tv_volume": 10,
        "_turntable_volume": 20,
        "_bt_volume": 30,
        "_tv_switch": False,
        "_turntable_switch": False,
        "_bt_switch": True,
        "_printer_switch": True,
        "_airplay_active": False,
    }


@pytest.mark.parametrize("source", ["tv", "turntable", "bt"])
def test_update_all_airplay_over_source(source):
    """the source airplay plays over stays on, e.g. to keep the projector on"""
    states = {name: (None, False) for name in ("tv", "turntable", "bt", "printer")}
    states["airplay"] = (None, True)
    device, mocks = ha_device(states, restored=source)

    device.update_all()

    assert {name: mocks[name].value for name in SWITCHES} == {
        "_tv_switch": source == "tv",
        "_turntable_switch": source == "turntable",
        "_bt_switch": source == "bt",
        "_printer_switch": False,
    }
    assert mocks["_airplay_active"].value is True


@pytest.mark.parametrize("cls", [CachedBinarySensor, CachedSwitch])
def test_cached_state(cls, monkeypatch):
    """state is published only when it changes"""
    published = []
    monkeypatch.setattr(
        BinarySensor, "update_state", lambda self, state: published.append(state)
    )
    entity = cls.__new__(cls)
    entity._state = None
    # used by Discoverable.__del__
    entity.mqtt_client = SimpleNamespace(
        disconnect=lambda: None, loop_stop=lambda: None
    )

    entity.update_state(True)
    entity.update_state(True)
    entity.off()
    entity.off()
    entity.on()
    assert published == [True, False, True]
