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
    levels = cells(node / 'cooling-levels')
    values = cells(node / 'rockchip,temp-trips')
    native_trips = list(zip(values[::2], values[1::2]))
    assert all(state < len(levels) for _, state in native_trips)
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
