"""Floorplan R3 spike: write a pins.py assignment into fw/pinmap/UpBox.ioc as text.

    python apply_pins.py out/pins_r3s.json [--dry]

ADR 0009 keeps the .ioc a CubeMX file; MartinLaza allowed this text edit on the floorplan-r3 branch (2026-11-11).
Only the pin, shared-signal, timer-channel and IP-list keys are rewritten; clock, project and NVIC keys stay.
Open and re-save it in CubeMX before it goes to main.
"""
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "fw" / "pinmap"))
import pinmap  # noqa: E402

KEEP_SH = {"S_TIM15_CH1": "TIM15_CH1,TriggerSource_TI1ED", "S_TIM15_CH2": "TIM15_CH2,PWM Generation2 CH2",
           "S_TIM1_CH1": "TIM1_CH1,TriggerSource_TI1ED", "S_TIM3_CH1": "TIM3_CH1,TriggerSource_TI1ED",
           "COMP_DAC11_group": "DAC1_OUT1"}


def esc(key):
    return key.replace(" ", "\\ ")


def mode(sig):
    m = re.match(r"ADC1_IN(\d+)$", sig)
    if m:
        return f"IN{m.group(1)}"
    if re.match(r"I2C\d_", sig):
        return "I2C"
    if re.match(r"USART\d_TX", sig):
        return "Half_duplex(single_wire_mode)"
    return {"USB_DM": "Device", "USB_DP": "Device", "SYS_SWDIO": "Serial_Wire", "SYS_SWCLK": "Serial_Wire",
            "RCC_OSC_IN": "HSE-External-Oscillator", "RCC_OSC_OUT": "HSE-External-Oscillator"}.get(sig)


def main():
    res = json.load(open(sys.argv[1]))["signals"]
    raw = pinmap.IOC.read_text(encoding="utf-8").splitlines()
    key = lambda line: line.split("=")[0]
    assert raw[1:] == sorted(raw[1:], key=key), "the .ioc is not in key order; this writer assumes it is"
    drop = re.compile(r"(P[A-F]\d+|Mcu\.Pin\d+=|Mcu\.PinsNb=|SH\.|TIM\d+\.|Mcu\.IP\d*=|Mcu\.IPNb=|I2C\d\.|USART\d\.)")
    old_ip = sorted(l.split("=")[1] for l in raw if re.match(r"Mcu\.IP\d+=", l))
    out = [l for l in raw[1:] if not drop.match(l)]
    g0b1 = pinmap.load_st(pinmap.G0B1_XML)
    used = sorted(res.items(), key=lambda kv: g0b1[kv[1][0]][0])
    ips = {ip for ip in old_ip if not re.match(r"(I2C|TIM|USART)\d", ip)}
    for i, (label, (name, sig)) in enumerate(used):
        k = esc(name)
        out.append(f"Mcu.Pin{i}={name}")
        out.append(f"{k}.Signal={sig}")
        if not label.startswith("OSC_"):
            out += [f"{k}.GPIO_Label={label}", f"{k}.GPIOParameters=GPIO_Label", f"{k}.Locked=true"]
        if mode(sig):
            out.append(f"{k}.Mode={mode(sig)}")
        m = re.match(r"GPXTI(\d+)$", sig)
        if m:
            out += [f"SH.{sig}.0=GPIO_EXTI{m.group(1)}", f"SH.{sig}.ConfNb=1"]
        t = re.match(r"S_(TIM\d+)_CH(\d)$", sig)
        if t or sig in KEEP_SH:
            v = KEEP_SH.get(sig) or f"{t.group(1)}_CH{t.group(2)},PWM Generation{t.group(2)} CH{t.group(2)}"
            out += [f"SH.{sig}.0={v}", f"SH.{sig}.ConfNb=1"]
        for pat in (r"S_(TIM\d+)_", r"(I2C\d)_", r"(USART\d)_"):
            p = re.match(pat, sig)
            if p:
                ips.add(p.group(1))
    out.append(f"Mcu.Pin{len(used)}=VP_SYS_VS_Systick")
    out.append(f"Mcu.PinsNb={len(used) + 1}")
    chans = {}
    for label, (name, sig) in used:
        t = re.match(r"S_(TIM\d+)_CH(\d)$", sig)
        if t:
            chans.setdefault(t.group(1), []).append(t.group(2))
    for tim, cs in chans.items():
        names = [f"Channel-PWM Generation{c} CH{c}" for c in sorted(cs)]
        out += [f"{tim}.{esc(n)}=TIM_CHANNEL_{c}" for n, c in zip(names, sorted(cs))]
        out.append(f"{tim}.IPParameters={','.join(names)}")
    for ip in sorted(ips):
        if ip.startswith("USART"):
            out += [f"{ip}.IPParameters=VirtualMode-Half_duplex(single_wire_mode)",
                    f"{ip}.VirtualMode-Half_duplex(single_wire_mode)=VM_ASYNC"]
    for i, ip in enumerate(sorted(ips)):
        out.append(f"Mcu.IP{i}={ip}")
    out.append(f"Mcu.IPNb={len(ips)}")
    text = "\r\n".join([raw[0]] + sorted(out, key=key)) + "\r\n"     # CubeMX writes CRLF
    print(f"{len(used)} pins, IPs: {' '.join(sorted(ips))} (were {' '.join(old_ip)})")
    if "--dry" not in sys.argv:
        pinmap.IOC.write_text(text, encoding="utf-8", newline="")
        print("wrote", pinmap.IOC)


if __name__ == "__main__":
    main()
