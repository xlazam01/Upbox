---
title: Limits
description: Voltage, current, dew straps and motors.
---

These values are what the box is designed for. Only some of them have been measured on the prototype.

## Supply

| | |
|---|---|
| Voltage | 12 V DC. The box works from **10.0 to 15.5 V** |
| Outside that range | The box switches its 12 V off. It comes back when the voltage is between 10.8 and 15.0 V again |
| Current of the whole box | Warning above **11 A**. Off after 2 seconds above **11.5 A** |

What happens at high current is on [its own page](/Upbox/behaviour/input-current/).

## Outputs

| Output | Current |
|---|---|
| **H** (computer) | 5 A |
| **O1**, **O2** (12 V outputs) | 3 A each |

- A short or too much current switches the output off. It stays off until you clear the fault, unless you turned on **Retry after overcurrent** for it.
- A device with a strong inrush at switch-on may switch the output off. Then use the device's own supply.
- Use thick wire for **H** (computer): **20 AWG**.

## Dew straps

- A strap may draw **at most 1.5 A** when fully on.
- Count with your highest voltage, not with 12 V. Up to 15 V, the strap needs **at least 10 Ω**. That is about 14 W at 12 V.
- A strap labelled "12 V, 18 W" is too strong.
- A lower heating level does not help: the box judges the current while the strap is on.
- For a bigger heater, use two smaller straps on the two connectors.

## Motors

- Stepper motors with two coils.
- Running current up to **1.1 A**. Without a change it is 0.3 A.
- The app cannot move motors yet.

## Flat panel light

Up to 150 mA. Without a change the box allows 20 mA.
