"""ESD threat on the external lines (#81): the IEC 61000-4-2 level the Base Unit's connector pins are designed for, as
the charged-capacitor model the block calculations check their clamps and capacitors against.

Decided on #81 (2026-10-26): level 4 at every external pin. It is a design target checked by these numbers, not a lab
test. The model ignores the generator's 150 pF -> 330 Ω current waveform shape and the board's parasitic inductance."""
from calc import decided

V_CONTACT = decided(8e3, "V", "#81: IEC 61000-4-2 level 4, ±8 kV contact discharge (±15 kV air) on every external pin")
C_GEN = decided(150e-12, "F", "IEC 61000-4-2 discharge network: 150 pF storage capacitor")
R_GEN = decided(330, "Ω", "IEC 61000-4-2 discharge network: 330 Ω discharge resistor")

Q = C_GEN * V_CONTACT                 # charge of one strike, 1.2 µC
E = C_GEN * V_CONTACT ** 2 / 2        # energy of one strike, 4.8 mJ (most of it burns in the 330 Ω)
I_PEAK = V_CONTACT / R_GEN            # first-approximation peak current, 24 A (USBLC6-2 datasheet p4 2.1)
TAU = C_GEN * R_GEN                   # decay time constant of the strike, ~50 ns


def step_on(c):
    """Voltage a strike leaves on a capacitor that takes all of its charge (no clamp conducting)."""
    return V_CONTACT * C_GEN / (C_GEN + c)
