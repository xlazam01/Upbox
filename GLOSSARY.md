# UpBox

UpBox is an open-source, buildable-by-others controller box that powers and drives the accessories of one astronomy rig over a single USB link to the host.

## Language

**UpBox**:
The single main box mounted on one rig, connected to the host by one USB link, with every accessory cabled to it.
_Avoid_: Power box, hub, controller

**Base Unit**:
The part of an UpBox that works on its own: the aluminium-housed board with the MCU, input, the core Power Outputs, Dew Channels and Stepper Channels, sensors and the Flat Panel Port.
_Avoid_: Main board, core, mainboard

**Extension Module**:
The optional board, in a printed piggyback housing attached to the Base Unit's housing, that adds the remaining Power Output, Dew Channels and Stepper Channel.
_Avoid_: Expansion board, add-on, daughterboard, shield

**Rig**:
One telescope setup with its mount, imaging train and accessories. Each rig has exactly one UpBox.
_Avoid_: Scope, setup, observatory

**Host**:
The computer on the rig that the UpBox connects to over USB and that runs drivers or the control app.
_Avoid_: PC, client, mini-PC

**Box Name**:
The user-set name stored in an UpBox, used to tell several boxes apart in every driver and app.
_Avoid_: Nickname, device name, label

**Rig Profile**:
Every setting that belongs to one Rig (output names, power-up states, dew offsets, motor settings, cover positions), which can be saved as a file and loaded into another UpBox. An UpBox runs exactly one (ADR 0015).
_Avoid_: Preset, configuration, equipment profile (NINA's term)

**Box Setting**:
A setting that belongs to the UpBox hardware rather than the Rig: the Box Name, calibration and the fan. It never moves with a Rig Profile.
_Avoid_: Factory setting, global setting

### Host software

**UpBox ASCOM Driver**:
The Host program that owns the serial port on Windows and presents an UpBox's functions to ASCOM programs. It shares the box between them and the Control App (ADR 0016).
_Avoid_: UpBox Server, Alpaca server, hub

**UpBox INDI Driver**:
The INDI driver that presents one UpBox as a single INDI device to INDI clients.
_Avoid_: INDI server

**Control App**:
The standalone desktop program for controlling, configuring, diagnosing and updating an UpBox, alone or while imaging software is connected.
_Avoid_: Dashboard, utility, manager

### Power

**Power Output**:
A switched, metered 12V output for any rig load (camera, mount, small accessories). UpBox powers the camera through a Power Output but never controls the camera itself.
_Avoid_: Camera Power Port, camera port, HP port, switch port

**Host Output**:
The Base Unit's 5 A Power Output that powers the Host. It is the one Power Output that is on at power-up, so the Host boots with the box.
_Avoid_: Camera output, PC port, mini-PC output

**Fan Output**:
The Base Unit's optional connection for a 4-wire fan that cools the box itself: a protected 12 V supply with PWM speed control and tach readback. It is not a Power Output and serves no rig load.
_Avoid_: Fan port, cooling output

### Dew control

**Dew Channel**:
A PWM-driven output that powers one dew heater strap.
_Avoid_: Dew port, heater output

**Dew Probe**:
A temperature sensor placed at the optic that a Dew Channel heats, paired with that channel.
_Avoid_: Thermistor, strap sensor

**Ambient Sensor**:
The cabled probe outside the box that measures air temperature and humidity, from which the dew point is derived.
_Avoid_: Environment sensor, weather sensor, SHT

### Motion

**Stepper Channel**:
One stepper motor output with its home input and one role. Channel 1 is Focuser 1, channel 2 is Focuser 2 or the Rotator (set in the Rig Profile), channel 3 is the Rotator.
_Avoid_: Motor port, axis

**Focuser**:
A Stepper Channel role that moves an optical train's focus position.

**Rotator**:
The Stepper Channel role that turns the imaging train about the optical axis.

### Flat panel

**Flat Panel Cover**:
The builder's own unit at the front of the scope: a cover driven by an STS3215 12 V bus servo, carrying an LED panel for flat frames (5 V panels with a 12 V → 5 V buck in the cover), doubling as a dust cover. It is not part of UpBox; UpBox only drives it (ADR 0013).
_Avoid_: Flip-flat, flap panel, dust cap, light box

**Flat Panel Port**:
The single port on the UpBox that drives a Flat Panel Cover's servo and light; all the electronics sit in the UpBox.

**Light Output**:
The Flat Panel Port's LED current sink on pin 3: a linear low-side constant current of 0–150 mA set by the DAC, with a firmware power cap from the pin 3 voltage. The panel's anode is on pin 2 (ADR 0013).
_Avoid_: Panel power, LED output

**Servo Rail**:
The Flat Panel Port's pin 2 supply: +12V_IN through one eFuse to the cover's STS3215 servo and the LED panel's anode, cut off above about 14.5 V; it stays on while the servo is idle so the cover holds its position (ADR 0013).
_Avoid_: Servo power, servo V+
