/* Orthographic, depth-tested renderer for the same named solids as the STEP.
   It consumes scan positions and service progress. It never drives the model. */
(() => {
  "use strict";
  const A = Assembly;
  const ease = (x) => {
    x = Math.max(0, Math.min(1, x));
    return x * x * (3 - 2 * x);
  };
  function trajectory(row, events) {
    const t = row[0],
      id = row[2],
      p = row[5] / 1000;
    const grip = events.find((e) => e[1] === "grip" && e[2] === id && e[0] <= t);
    const bin = grip ? (grip[3] ? -A.bins : A.bins) : 0;
    const y = bin * (ease((p - 0.24) / 0.3) - ease((p - 0.82) / 0.18));
    const down =
      A.stroke *
      (ease(p / 0.12) - ease((p - 0.12) / 0.12) + ease((p - 0.54) / 0.16) - ease((p - 0.7) / 0.12));
    return { y, down, p, held: !!grip && p >= 0.12 && row[6] < id };
  }
  const color = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const vertices = (part, y = 0, drop = 0) => {
    const [x0, y0, z0] = part.center,
      [a, b, c] = part.size.map((k) => k / 2);
    const corners =
      part.shape === "y-cylinder"
        ? Array.from({ length: 20 }, (_, j) => [
            a * Math.cos((j * Math.PI) / 10),
            c * Math.sin((j * Math.PI) / 10),
          ])
        : [
            [-a, -c],
            [a, -c],
            [a, c],
            [-a, c],
          ];
    const n = corners.length;
    const points = [-b, b].flatMap((h) => corners.map(([x, z]) => [x0 + x, y0 + y + h, z0 + z - drop]));
    const ring = Array.from({ length: n }, (_, i) => i);
    const faces = [ring, [...ring].reverse().map((i) => i + n)];
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n;
      faces.push([i, i + n, j + n, j]);
    }
    return { points, faces };
  };
  function draw(canvas, row, events, lot, angle) {
    const width = canvas.clientWidth,
      height = canvas.clientHeight;
    if (!width || !height) return;
    const ratio = Math.min(2, Math.max(1.5, window.devicePixelRatio || 1));
    const W = Math.round(width * ratio),
      H = Math.round(height * ratio);
    if (canvas.width !== W || canvas.height !== H) {
      canvas.width = W;
      canvas.height = H;
    }
    const ctx = canvas.getContext("2d");
    const s = Math.sin(angle),
      c = Math.cos(angle),
      e = 0.412,
      d = Math.sqrt(1 - e * e);
    const project = ([x, y, z]) => [
      c * x - s * y,
      -e * (s * x + c * y) - d * z,
      -d * (s * x + c * y) + e * z,
    ];
    const all = A.parts.flatMap((a) => vertices(a).points.map(project));
    const ext = (k) => [Math.min(...all.map((v) => v[k])), Math.max(...all.map((v) => v[k]))];
    const [left, right] = ext(0),
      [top, bottom] = ext(1);
    const scale = Math.min((W - 34 * ratio) / (right - left), (H - 27 * ratio) / (bottom - top));
    const cx = (W - (right + left) * scale) / 2,
      cy = (H - (bottom + top) * scale) / 2 + 3 * ratio;
    const screen = (point) => {
      const [x, y, z] = project(point);
      return [cx + x * scale, cy + y * scale, z * scale];
    };
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = "#f4f8f9";
    ctx.fillRect(0, 0, W, H);
    // Grid squares are 40 mm in the conveyor frame.
    ctx.beginPath();
    for (let i = -900; i <= 900; i += 40)
      for (const [a, b] of [
        [
          [i, -1300, 0],
          [i, 1300, 0],
        ],
        [
          [-1400, i, 0],
          [1400, i, 0],
        ],
      ]) {
        ctx.moveTo(...screen(a).slice(0, 2));
        ctx.lineTo(...screen(b).slice(0, 2));
      }
    ctx.lineWidth = 0.55 * ratio;
    ctx.strokeStyle = "#dfeaec";
    ctx.stroke();
    const shade = (x, y, z, w, h) => {
      const dots = [
        [x, y, z],
        [x + w, y, z],
        [x + w, y + h, z],
        [x, y + h, z],
      ];
      ctx.beginPath();
      dots.forEach((p, i) => ctx[i ? "lineTo" : "moveTo"](...screen(p).slice(0, 2)));
      ctx.closePath();
      ctx.fillStyle = "rgba(31,64,75,.078)";
      ctx.fill();
    };
    shade(-25, -43, 0, 312, 100);
    shade(225, -149, 0, 70, 320);
    for (const part of A.parts)
      if (part.center[2] - part.size[2] / 2 === 0) {
        const [x, y] = part.center,
          [w, h] = part.size;
        shade(x - w / 2 - 1, y - h / 2, 0, w + 5, h + 5);
      }
    const image = ctx.getImageData(0, 0, W, H),
      pixels = image.data;
    const depths = new Float32Array(W * H);
    depths.fill(-1e6);
    function paint(x, y, z, r, g, b) {
      const i = x + y * W;
      if (z < depths[i]) return;
      depths[i] = z;
      const k = i * 4;
      pixels[k] = r;
      pixels[k + 1] = g;
      pixels[k + 2] = b;
    }
    function tri(a, b, c, rgb) {
      const [ax, ay, az] = a,
        [bx, by, bz] = b,
        [cx, cy, cz] = c;
      const u = bx - ax,
        v = by - ay,
        w = cx - ax,
        h = cy - ay,
        det = u * h - v * w;
      if (Math.abs(det) < 0.01) return;
      const minX = Math.max(0, Math.ceil(Math.min(ax, bx, cx))),
        maxX = Math.min(W - 1, Math.floor(Math.max(ax, bx, cx)));
      const minY = Math.max(0, Math.ceil(Math.min(ay, by, cy))),
        maxY = Math.min(H - 1, Math.floor(Math.max(ay, by, cy)));
      for (let y = minY; y <= maxY; y++)
        for (let x = minX; x <= maxX; x++) {
          const f = ((x - ax) * h - (y - ay) * w) / det,
            g = ((y - ay) * u - (x - ax) * v) / det;
          if (f >= -1e-6 && g >= -1e-6 && f + g <= 1.000001)
            paint(x, y, az + f * (bz - az) + g * (cz - az), rgb[0], rgb[1], rgb[2]);
        }
    }
    function line(a, b, rgb) {
      const n = Math.ceil(Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1])));
      for (let i = 0; i <= n; i++) {
        const t = i / (n || 1),
          x = Math.round(a[0] + t * (b[0] - a[0])),
          y = Math.round(a[1] + t * (b[1] - a[1]));
        if (x >= 0 && y >= 0 && x < W && y < H)
          paint(x, y, a[2] + t * (b[2] - a[2]) + 1.2, rgb[0], rgb[1], rgb[2]);
      }
    }
    const pose = trajectory(row, events);
    function render(part) {
      const { points, faces } = vertices(
        part,
        part.axis === "base" ? 0 : pose.y,
        part.axis === "tool" ? pose.down : 0,
      );
      const projected = points.map(screen),
        base = color(A.colors[part.color] || part.color);
      for (const f of faces) {
        const [a, b, h] = f.map((j) => points[j]);
        const p = b.map((v, i) => v - a[i]),
          q = h.map((v, i) => v - a[i]);
        const n = [0, 1, 2].map((i) => p[(i + 1) % 3] * q[(i + 2) % 3] - p[(i + 2) % 3] * q[(i + 1) % 3]);
        const norm = Math.hypot(...n);
        if (n[2] * e - d * (n[0] * s + n[1] * c) <= 0) continue;
        const light = 0.78 + (-0.17 * n[0] + 0.075 * n[1] + 0.33 * n[2]) / norm;
        const fill = base.map((v) => v * light + 3),
          outline = base.map((v) => v * light * 0.7);
        for (let j = 2; j < f.length; j++) tri(projected[f[0]], projected[f[j - 1]], projected[f[j]], fill);
        if (part.shape !== "y-cylinder" || f.length > 4)
          for (let j = 0; j < f.length; j++) line(projected[f[j]], projected[f[(j + 1) % f.length]], outline);
      }
    }
    const block = (x, y, z, dx, dy, dz, color) =>
      render({ center: [x, y, z], size: [dx, dy, dz], color, axis: "base" });
    A.parts.forEach(render);
    const advance = row[3] / 1000;
    for (let x = -15 + (advance % 18); x < 256; x += 18) block(x, 0, 60.1, 0.8, 57, 0.12, "#718994");
    for (const side of [-1, 1])
      for (let x = 10; x < 240; x += 36) block(x, side * 45.45, 47, 3.2, 1, 3.2, "rail");
    for (const side of [-1, 1]) {
      block(A.station, side * 108, 60.2, 57, 57, 0.3, side > 0 ? "#81bfb3" : "#e6b5a1");
      block(A.station, side * 108, 60.5, 50, 50, 0.3, "light");
    }
    const work = (x, y, z, kind) => {
      block(x, y, z, 30, 28, 14, kind === "G" ? "#27a695" : "#e88945");
      block(x, y, z + 7.3, 16, 14, 0.6, "light");
      for (const w of [-4, -2, 1, 3, 4]) block(x + w, y, z + 7.75, 0.75, 10, 0.3, "dark");
    };
    if (row[2] && row[2] > row[6])
      work(advance, pose.held ? pose.y : 0, pose.held ? 103 - pose.down : 67, lot[row[2] - 1]);
    // Represent only the most recent deposit in each lane. Other tickets are retired.
    for (const side of [0, 1]) {
      const event = events.findLast((e) => e[1] === "deposit" && e[0] < row[0] && e[3] === side);
      if (event) work(A.station, side ? -108 : 108, 67, lot[event[2] - 1]);
    }
    if (row[12]) block(236, 0, 68, 0.9, 72, 0.9, "#e45633");
    ctx.putImageData(image, 0, 0);
    ctx.save();
    ctx.scale(ratio, ratio);
    if (width >= 408) {
      const tag = (point, label, offX, offY, hue) => {
        const p = screen(point),
          x = p[0] / ratio,
          y = p[1] / ratio;
        ctx.font = '500 12px "IBM Plex Sans", sans-serif';
        ctx.textBaseline = "middle";
        const length = ctx.measureText(label).width + 14;
        const bx = Math.max(6, Math.min(width - length - 6, x + offX)),
          by = Math.max(16, Math.min(height - 18, y + offY));
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(bx + length / 2, by);
        ctx.strokeStyle = "#78929b";
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.fillStyle = hue;
        ctx.beginPath();
        ctx.arc(x, y, 2.6, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "rgba(255,255,255,.95)";
        ctx.beginPath();
        ctx.roundRect(bx, by - 10, length, 20, 4);
        ctx.fill();
        ctx.strokeStyle = "#d7e3e6";
        ctx.stroke();
        ctx.fillStyle = hue;
        ctx.fillText(label, bx + 7, by + 0.5);
      };
      if (angle > 0) {
        tag([235, 115, 75], "Good", -88, -13, "#156856");
        tag([243, -122, 70], "Reject", 28, 14, "#90422c");
        tag([189, 6, 117], "Camera", -86, -46, "#345767");
        tag([261, 0, 188], "Gantry", 39, -21, "#345767");
      } else {
        tag([234, -113, 74], "Reject", -76, 19, "#90422c");
        tag([245, 112, 71], "Good", 22, 30, "#156856");
        tag([190, 0, 117], "Camera", -80, -22, "#345767");
      }
    }
    ctx.restore();
  }
  globalThis.Twin = { draw, trajectory };
})();
