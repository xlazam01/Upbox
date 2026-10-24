// tscircuit spike: UpBox Power Output block -> KiCad via circuit-json-to-kicad
import { Circuit } from "tscircuit"
import { CircuitJsonToKicadSchConverter } from "circuit-json-to-kicad"
import fs from "node:fs"

const R = (name: string, v: string, lcsc: string, sheet: string) => (
  <resistor name={name} resistance={v} footprint="0402" schSheetName={sheet}
    supplierPartNumbers={{ lcsc: [lcsc] }} />
)
const C = (name: string, v: string, fp: string, lcsc: string, sheet: string) => (
  <capacitor name={name} capacitance={v} footprint={fp} schSheetName={sheet}
    supplierPartNumbers={{ lcsc: [lcsc] }} />
)

// One channel. tscircuit has no sheet instantiation: this JS function is called
// twice and produces two independent sheets (two files), not two instances of one file.
const Channel = (n: number) => {
  const s = `Power_Output_${n}`
  const p = `PO${n}`
  return (
    <>
      <schematicsheet name={s} displayName={s} sheetIndex={n - 1} />
      <chip name={`U${n}`} footprint="soic14" manufacturerPartNumber="BTS7008-1EPP"
        supplierPartNumbers={{ lcsc: ["C534828"] }} schSheetName={s}
        pinLabels={{ pin1: "GND", pin2: "IN", pin3: "DEN", pin4: "IS", pin5: "NC5", pin6: "NC6", pin7: "NC7",
          pin8: "OUT8", pin9: "OUT9", pin10: "OUT10", pin11: "NC11", pin12: "OUT12", pin13: "OUT13", pin14: "OUT14" }}
        schPinArrangement={{ leftSide: { pins: ["IN", "DEN", "GND"], direction: "top-to-bottom" },
          rightSide: { pins: ["IS", "OUT8"], direction: "top-to-bottom" } }}
      />
      {R(`RIN${n}`, "4.7k", "C25900", s)}
      {R(`RDEN${n}`, "4.7k", "C25900", s)}
      {R(`RISPROT${n}`, "4.7k", "C25900", s)}
      {R(`RSENSE${n}`, "1.2k", "C25862", s)}
      <diode name={`DZ${n}`} schSheetName={s} footprint="0402" supplierPartNumbers={{ lcsc: ["TBD"] }} />
      {C(`CSENSE${n}`, "220pF", "0402", "C1603", s)}
      {R(`RADC${n}`, "4.7k", "C25900", s)}
      {C(`CVS${n}`, "100nF", "0805", "C49678", s)}
      {C(`CVSGND${n}`, "47nF", "0805", "TBD", s)}
      {R(`RGND${n}`, "47", "C25118", s)}
      {C(`COUT${n}`, "10nF", "0805", "C1710", s)}
      {R(`RPD${n}`, "47k", "C25792", s)}
      <trace from={`.RIN${n} > .pin1`} to={`net.${p}_IN`} />
      <trace from={`.RIN${n} > .pin2`} to={`.U${n} > .IN`} />
      <trace from={`.RDEN${n} > .pin1`} to={`net.${p}_DEN`} />
      <trace from={`.RDEN${n} > .pin2`} to={`.U${n} > .DEN`} />
      <trace from={`.U${n} > .IS`} to={`.RISPROT${n} > .pin1`} />
      <trace from={`.RISPROT${n} > .pin2`} to={`net.IS_F${n}`} />
      <trace from={`.RSENSE${n} > .pin1`} to={`net.IS_F${n}`} />
      <trace from={`.RSENSE${n} > .pin2`} to={`net.GND`} />
      <trace from={`.DZ${n} > .pin1`} to={`net.IS_F${n}`} />
      <trace from={`.DZ${n} > .pin2`} to={`net.GND`} />
      <trace from={`.CSENSE${n} > .pin1`} to={`net.IS_F${n}`} />
      <trace from={`.CSENSE${n} > .pin2`} to={`net.GND`} />
      <trace from={`.RADC${n} > .pin1`} to={`net.IS_F${n}`} />
      <trace from={`.RADC${n} > .pin2`} to={`net.${p}_SENSE`} />
      <trace from={`.CVS${n} > .pin1`} to={`net.V12_IN`} />
      <trace from={`.CVS${n} > .pin2`} to={`net.GND`} />
      <trace from={`.CVSGND${n} > .pin1`} to={`net.V12_IN`} />
      <trace from={`.CVSGND${n} > .pin2`} to={`net.GND`} />
      <trace from={`.RGND${n} > .pin1`} to={`.U${n} > .GND`} />
      <trace from={`.RGND${n} > .pin2`} to={`net.GND`} />
      <trace from={`.U${n} > .OUT8`} to={`net.${p}_OUT`} />
      <trace from={`.COUT${n} > .pin1`} to={`net.${p}_OUT`} />
      <trace from={`.COUT${n} > .pin2`} to={`net.GND`} />
      <trace from={`.RPD${n} > .pin1`} to={`net.${p}_OUT`} />
      <trace from={`.RPD${n} > .pin2`} to={`net.GND`} />
    </>
  )
}

const circuit = new Circuit()
circuit.add(
  <board width="100mm" height="80mm">
    <pinheader name="J1" pinCount={2} footprint="pinrow2" connections={{ pin1: "net.PO1_OUT", pin2: "net.GND" }} />
    <pinheader name="J2" pinCount={2} footprint="pinrow2" connections={{ pin1: "net.PO2_OUT", pin2: "net.GND" }} />
    <pinheader name="J3" pinCount={2} footprint="pinrow2" connections={{ pin1: "net.V12_IN", pin2: "net.GND" }} />
    <pinheader name="J4" pinCount={7} footprint="pinrow7"
      connections={{ pin1: "net.PO1_IN", pin2: "net.PO1_DEN", pin3: "net.PO1_SENSE", pin4: "net.PO2_IN", pin5: "net.PO2_DEN", pin6: "net.PO2_SENSE", pin7: "net.GND" }} />
    {Channel(1)}
    {Channel(2)}
  </board>,
)
await circuit.renderUntilSettled()
const cj = circuit.getCircuitJson()
fs.mkdirSync("out", { recursive: true })
fs.writeFileSync("out/circuit.json", JSON.stringify(cj, null, 1))
const conv = new CircuitJsonToKicadSchConverter(cj)
conv.runUntilFinished()
for (const f of conv.getOutputFiles({ schematicFilename: "upbox_spike.kicad_sch" })) {
  fs.writeFileSync("out/" + f.filename, f.content)
  console.log("wrote", f.filename, f.content.length)
}
