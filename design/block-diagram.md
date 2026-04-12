# Block Diagram: UpBox

Status: Approved
Updated: 2026-04-12

## Functional Decomposition (Stage 2)

Component-agnostic functional view.

## Mermaid Diagram (Functional)
```mermaid
flowchart LR
  VIN[12V Input] --> PIN[Input Protection Function]
  PIN --> PHS[Per-Channel High-Side Protection Function]
  PHS --> HP[High Power Output Function\n5A cont / 8A peak]
  PHS --> DEW1[Dew Output Function 1\n3A]
  PHS --> DEW2[Dew Output Function 2\n3A]
  PHS --> DEW3[Dew Output Function 3\n3A]
  MCU[Controller and Fault Logic Function] --> PHS
  PHS --> TEL[Current and Fault Telemetry Function]
  TEL --> MCU
```

## Subsystem List
| ID | Subsystem | Responsibilities |
|----|-----------|------------------|
| SS-1 | Protection and switching | Per-channel high-side switching, OCP/OTP, fault handling |
| SS-2 | Control | Enable logic, retry policy, fault-state handling |
| SS-3 | Telemetry | Current/fault observability for runtime policy |

## Interface Table
| From | To | Signal | Direction | Notes |
|------|----|--------|-----------|-------|
| Controller | Protection | ENx/CTRL | C -> P | Per-channel enable/control |
| Protection | Controller | FAULTx/ISENSE | P -> C | Fault and current telemetry |
| 12V Input | Protection | VIN12 | In | Main input feed |

## Static Decomposition (Post-Spec)

Functional blocks mapped to current main component choices from Stage 3.

## Mermaid Diagram (Static)
```mermaid
flowchart LR
  VIN[12V Input] --> INP[LM5069 Class Input Controller + External MOSFET]
  INP --> CH[TPS1HB08AQPWPRQ1 HP + TPS2HC16PQVAHRQ1 Dew Channels]
  CH --> HP[HP Output Channel]
  CH --> DEW1[Dew Output 1]
  CH --> DEW2[Dew Output 2]
  CH --> DEW3[Dew Output 3]
  MCU[MCU Fault Policy Logic] --> CH
  CH --> TEL[Current/Fault Telemetry to MCU]
  TEL --> MCU
```

## Static Block Mapping
| Functional Block | Main component choice | Status |
|------------------|-----------------------|--------|
| Input protection | LM5069 class + external MOSFET | Provisional |
| HP high-side channel | TPS1HB08AQPWPRQ1 | Provisional |
| Dew high-side channels | TPS2HC16PQVAHRQ1 | Provisional |
| Controller/fault policy | MCU firmware policy layer | Open (implementation detail) |