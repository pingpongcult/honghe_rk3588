#!/usr/bin/python3
"""Periodic ventilation with temperature floors; never unbind the fan driver."""
import json
from pathlib import Path
import signal
import struct
import time


def cells(path):
    data = path.read_bytes()
    return struct.unpack('>' + 'I' * (len(data) // 4), data)


def native_table(node, dt_root=Path('/sys/firmware/devicetree/base')):
    """Resolve the vendor table or standard thermal cooling maps for this fan."""
    levels = cells(node / 'cooling-levels')
    if not levels or not all(0 <= value <= 255 for value in levels):
        raise ValueError('Invalid fan cooling levels')
    vendor = node / 'rockchip,temp-trips'
    if vendor.exists():
        values = cells(vendor)
        if len(values) % 2:
            raise ValueError('Invalid vendor temperature table')
        trips = list(zip(values[::2], values[1::2]))
    else:
        fan_handle, = cells(node / 'phandle')
        handles = {cells(p)[0]: p.parent for p in dt_root.rglob('phandle')}
        trips = []
        for mapping in (dt_root / 'thermal-zones').glob('*/cooling-maps/*'):
            if not mapping.is_dir():
                continue
            devices = cells(mapping / 'cooling-device')
            if len(devices) % 3:
                raise ValueError('Invalid cooling-device array')
            for offset in range(0, len(devices), 3):
                handle, minimum, maximum = devices[offset:offset + 3]
                if handle != fan_handle:
                    continue
                trip_handle, = cells(mapping / 'trip')
                trip = handles[trip_handle]
                threshold, = cells(trip / 'temperature')
                hysteresis = cells(trip / 'hysteresis')[0] if (trip / 'hysteresis').exists() else 0
                # Use the conservative upper state, including the hysteresis
                # band, so periodic writes cannot lower native thermal cooling.
                state = len(levels) - 1 if maximum == 0xffffffff else maximum
                if minimum != 0xffffffff and minimum > state:
                    raise ValueError('Invalid cooling state bounds')
                trips.append((max(0, threshold - hysteresis), state))
    if not trips or any(state >= len(levels) for _, state in trips):
        raise ValueError('No valid native fan thermal table')
    return levels, sorted(trips)


def duty(temperature, elapsed, config):
    floor = 0
    for threshold, value in config['temperature_pwm']:
        if temperature >= threshold: floor = value
    phase = elapsed % config['interval_seconds']
    if phase < config['run_seconds']:
        return max(floor, 255 if phase < config['kick_seconds'] else config['pulse_pwm']), 'ventilate'
    return floor, 'temperature' if floor else 'idle'


def main():
    cfg = json.loads(Path('/etc/honghe/fan-cycle.json').read_text())
    assert 0 < cfg['kick_seconds'] < cfg['run_seconds'] < cfg['interval_seconds']
    assert 0 < cfg['pulse_pwm'] <= 255
    assert cfg['temperature_pwm'] == sorted(cfg['temperature_pwm'])
    assert all(0 <= pwm <= 255 for _, pwm in cfg['temperature_pwm'])
    fan = next(p for p in Path('/sys/class/hwmon').glob('hwmon*')
               if (p / 'name').read_text().strip() == 'pwmfan')
    pwm = fan / 'pwm1'
    node = fan / 'device/of_node'
    try:
        levels, native_trips = native_table(node)
    except (OSError, ValueError, KeyError, struct.error):
        # A malformed/unknown table must not stop cooling or select zero duty.
        pwm.write_text('255')
        raise
    stopped = False

    def stop(*_):
        nonlocal stopped
        stopped = True

    def temperature():
        values = [int((p / 'temp').read_text()) for p in Path('/sys/class/thermal').glob('thermal_zone*')]
        assert values and all(-20000 <= x <= 150000 for x in values)
        return max(values)

    def native(t):
        return max([0] + [levels[state] for threshold, state in native_trips if t >= threshold])

    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    start = time.monotonic(); previous = None
    try:
        while not stopped:
            try:
                t = temperature(); target, mode = duty(t, time.monotonic() - start, cfg)
                target = max(target, native(t))
            except (OSError, ValueError, AssertionError):
                t, target, mode = -1, 255, 'sensor-failsafe'
            if int(pwm.read_text()) != target: pwm.write_text(str(target))
            state = (mode, target)
            if state != previous:
                print(f'fan mode={mode} pwm={target} max_temp_mC={t}', flush=True); previous = state
            time.sleep(1)
    finally:
        # Return to the native temperature table; a failed sensor means full duty.
        try: target = native(temperature())
        except (OSError, ValueError, AssertionError): target = 255
        pwm.write_text(str(target))


if __name__ == '__main__': main()
