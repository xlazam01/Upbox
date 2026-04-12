# Risks

Status: Approved
Updated: 2026-04-12

## Initial risks
| ID | Category | Severity | Description | Mitigation | Owner | Status |
|----|----------|----------|-------------|------------|-------|--------|
| R-01 | electrical | High | HP output peak profile may exceed safe thermal envelope during repeated 8 A events. | Bench-test startup and repetitive peak current profile; validate thermal rise vs ambient corners. | HW | Open |
| R-02 | electrical | High | Hardware auto-retry protection can create rail oscillation during intermittent faults. | Validate hardware retry behavior under fault cycling and add damping/hold-off circuitry only if needed by bench evidence. | HW | Open |
| R-03 | electrical | Medium | Inductive turn-off stress on harness and loads may exceed assumed clamp behavior. | Validate with representative cable lengths and transient captures. | HW | Open |
| R-04 | supply chain | Medium | Selected protection IC may face stock volatility at target build quantities. | Keep one pin-compatible or function-compatible fallback path and verify stock weekly before lock. | SCM | Monitoring |
