# Dumb Flat Panel Port on the existing 4-pin Micro-Fit pinout

> Superseded in part by [ADR 0013](0013-12v-flat-panel-port-sts3215-and-low-side-led-sink.md) (2026-11-23): the dumb port and the 4-pin Micro-Fit stay; the pin meanings, the servo type and the light drive change.

The Flat Panel Port keeps all electronics in the UpBox and drives a "dumb" Flat Panel Cover over a Micro-Fit 3.0 2×2 connector with the pinout of the owner's existing panels (1 GND, 2 Servo V+, 3 Light+, 4 Servo signal/data). The cover's mechanics, CAD, light panel and any EL inverter are the builder's DIY project and outside UpBox. A prototype showed that a smart panel with its own MCU on 4-wire RS-485 would cost the main MCU fewer pins and allow any mechanism, but it was rejected: a second firmware image, incompatibility with panels that already work, and a 4-wire cable is reached anyway once the servo is the only drive and the light is switched high-side.

## Consequences

- The servo is either an RC PWM servo or a Feetech STS/SCS serial bus servo on the same signal pin, which must therefore be a UART-capable pin used half-duplex.
- An RC servo cannot report position or a stall; UpBox detects stalls only through the servo rail's current sense, and after a power loss mid-move the position is Unknown.
- Prototype: branch `prototype/flat-panel-cover`.
