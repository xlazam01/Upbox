import sharp from "sharp"
import fs from "node:fs"
for (const f of fs.readdirSync("render").filter((f) => f.endsWith(".svg"))) {
  await sharp("render/" + f, { density: 110 })
    .flatten({ background: "#fff" })
    .png()
    .toFile("render/" + f.replace(".svg", ".png"))
}
