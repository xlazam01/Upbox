# UpBox bring-up firmware

A USB-CDC text console for the prototype test plan ([docs/prototype/test-plan.md](../../docs/prototype/test-plan.md),
S3–S10). It is a bench tool, not the product firmware (that is `fw/`). It uses the same pin map
(`fw/include/upbox_pins.h`).

At boot, every output is in its safe state: power outputs off, DEN off, stepper drivers disabled (ENN high), and
the HSWAP latch released. The UCPD dead-battery pull-downs are strobed off once the pins are driven (MC-16). The
TCA6416A stays at its reset state (all inputs) until the first `exp out`. `help` on the console lists the
commands.

## Build and flash

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -d fw\bringup
```

A blank board boots into the ROM DFU bootloader (`0483:df11`):

```powershell
& "$env:USERPROFILE\.platformio\packages\tool-dfuutil\bin\dfu-util.exe" -d 0483:df11 -a 0 -s 0x08000000:leave -D fw\bringup\.pio\build\bringup\firmware.bin
```

A board that already runs it is reflashed through the magic packet, as on OpenWheel and AstroUniBoard (`:25#`
ping, `:32#` identify `UPBOX,BRINGUP,<fw>,1,<usb serial>#`, `:31#` reset into the ROM DFU bootloader):

```powershell
python -I <Astro repo>\tools\dfu_flash.py --device upbox --port COM5 --bin fw\bringup\.pio\build\bringup\firmware.bin
```

The board enumerates as `1209:0001` (the pid.codes test PID, shared with the other boards). Its USB serial is
the one the ROM bootloader reports, so `dfu_flash.py` finds the same board in both modes. The DFU request
flag lives in TAMP backup registers 0 and 1 (they survive a system reset). The other boards keep it at the top
of SRAM.

## Talking to it

Use any terminal at any baud rate, or the script:

```powershell
python -I fw\bringup\tools\bup.py COM5 clk "i2c scan" adc
python -I fw\bringup\tools\bup.py COM5 --echo 1048576
```

`--echo` runs test 3.10: 1 MB of random data echoed back and compared.

## Notes

- `mco` puts HSE/div on PA8, which is the `IN_PO3_1` net. Use it only while U1201 is not fitted, and run
  `mco off` afterwards.
- `eeprom test` overwrites all 32 kB of the AT24C256C.
- `light` clamps at 150 mA and uses the nominal gain of 47.7 mA/V at the DAC pin (buffer off, typ RO; see
  `hw/calc/flat_panel.py`). `light cal <permille>` holds the per-board correction. There is no watchdog: the
  sink stays on at its setpoint until `light off`.
- The `fan` duty is the duty at the fan's PWM pin. The 2N7002 sink inverts it, so PA3's duty is 100 % minus
  the fan duty.
- `efuse latch on` polls the expander every 2 ms and turns an eFuse EN off when its FLT goes low. This stands
  in for the latch that the prototype's TPS259470A (auto-retry) does not have.
- The ROM DFU bootloader of the prototype's MCU lists `Internal Flash /0x08000000/128*02Kg`, which is 256 kB.
