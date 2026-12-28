// Reopen the delivered exchange file in an independent OpenCascade kernel.
// Give OCCT_JS the path to the upstream dist/occt-import-js.js module.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const entry = process.env.OCCT_JS || ".work/occt/dist/occt-import-js.js";
const root = path.resolve(__dirname, "..", "models", "mechanical");
const parts = fs.readFileSync(path.join(root, "parts.csv"), "utf8").trim().split(/\r?\n/).slice(1);
const round = (v) => Math.round(v * 1e4) / 1e4;
require(path.resolve(entry))()
  .then((occt) => {
    const model = occt.ReadStepFile(fs.readFileSync(path.join(root, "sorter.step")), null);
    assert(model.success);
    assert.equal(model.meshes.length, parts.length);
    let sum = 0,
      faces = 0;
    const lower = [Infinity, Infinity, Infinity],
      upper = lower.map((x) => -x);
    const aabb = model.meshes.map((m) => {
      const pts = m.attributes.position.array,
        ids = m.index.array;
      const xyz = (i) => pts.slice(3 * i, 3 * i + 3);
      const lo = [],
        hi = [];
      for (let k = 0; k < 3; k++) {
        const coords = pts.filter((_, j) => j % 3 === k);
        lo.push(Math.min(...coords));
        hi.push(Math.max(...coords));
        lower[k] = Math.min(lower[k], lo[k]);
        upper[k] = Math.max(upper[k], hi[k]);
      }
      let volume = 0;
      const edges = new Map();
      for (let i = 0; i < ids.length; i += 3) {
        const a = xyz(ids[i]),
          b = xyz(ids[i + 1]),
          c = xyz(ids[i + 2]);
        for (let j = 0; j < 3; j++) {
          const u = (j + 1) % 3,
            v = (j + 2) % 3;
          volume += (a[j] * (b[u] * c[v] - b[v] * c[u])) / 6;
        }
        for (const [p, q] of [
          [a, b],
          [b, c],
          [c, a],
        ]) {
          const key = [p.map(round).join(","), q.map(round).join(",")].sort().join("/");
          edges.set(key, (edges.get(key) || 0) + 1);
        }
        faces++;
      }
      assert(
        [...edges.values()].every((x) => x === 2),
        "Open or non-manifold shell",
      );
      assert(volume > 0, "Orientation or volume error");
      sum += volume;
      return { lo, hi, volume };
    });
    for (const row of parts) {
      const [name, , kind, ...rest] = row.split(",");
      const [x, y, z, l, w, h] = rest.map(Number);
      const i = aabb.findIndex(({ lo, hi }) =>
        [x, y, z].every(
          (v, k) => Math.abs((hi[k] + lo[k]) / 2 - v) < 1e-3 && Math.abs(hi[k] - lo[k] - [l, w, h][k]) < 1e-3,
        ),
      );
      assert(i >= 0, "Mismatch in " + name);
      const [shell] = aabb.splice(i, 1);
      const ratio = kind === "box" ? 1 : (32 * Math.sin((2 * Math.PI) / 32)) / 8;
      assert(Math.abs(shell.volume / (l * w * h * ratio) - 1) < 1e-4, name + " volume");
    }
    console.log(
      JSON.stringify(
        { solids: parts.length, triangles: faces, lower, upper, sum_of_solid_volumes_mm3: round(sum) },
        null,
        2,
      ),
    );
  })
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  });
