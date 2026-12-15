// Run with Node.js and the local dependencies listed in templates/storefront/README.md.
const fs = require("node:fs"),
  path = require("node:path");
const sharp = require("sharp"),
  { writePsdBuffer } = require("ag-psd"),
  opentype = require("opentype.js");
const [specFile, output] = process.argv.slice(2);
if (!specFile || !output)
  throw Error("Usage: node storefront.cjs spec.json NEW_OUTPUT_DIR");
const spec = JSON.parse(fs.readFileSync(specFile, "utf8"));
const input = (file) => path.resolve(path.dirname(specFile), file);
const vs = spec.layout === "vs";
if (!vs && spec.layout !== "guide") throw Error("layout: guide or vs");
if (vs && (!Number.isInteger(spec.issue) || spec.issue < 1))
  throw Error("VS issue number required");
const names = vs ? ["center", "left", "right"] : ["right", "left"];
const lines = vs ? ["МЕТА-ОТЧЁТ"] : spec.title;
if (
  !Array.isArray(lines) ||
  ![1, 2].includes(lines.length) ||
  lines.some((t) => typeof t !== "string" || !t.trim())
)
  throw Error("Provide one or two title lines");
const sub = vs
  ? "VICIOUS SYNDICATE #" + spec.issue
  : spec.subtitle || "ГАЙД ПО КОЛОДЕ";
const font = opentype.loadSync(input(spec.font));
const out = (ext) => path.join(output, "cover." + ext);
const W = 1200,
  blank = () =>
    sharp({
      create: { width: W, height: W, channels: 4, background: "#00000000" },
    }),
  png = (s) => s.png().toBuffer(),
  svg = (s) =>
    Buffer.from(
      '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1200">' +
        s +
        "</svg>",
    ),
  group = (arr) => png(blank().composite(arr)),
  put = (input, left = 0, top = 0) => ({ input, left, top }),
  layers = [];
const add = (name, input, blend = "over") =>
  layers.push({ name, input, blend });
const grad = (id, colors) =>
  '<linearGradient id="' +
  id +
  '" x2="0" y2="1">' +
  colors
    .map(
      ([o, c, a = 1]) =>
        '<stop offset="' +
        o +
        '" stop-color="' +
        c +
        '" stop-opacity="' +
        a +
        '"/>',
    )
    .join("") +
  "</linearGradient>";

const cuts = vs
  ? {
      left: "M-10 -10 H331 L402 288 L344 247 L446 564 L379 524 L478 1020 H-10Z",
      right:
        "M854 -10 L794 310 L859 257 L763 589 L836 540 L727 1030 H1210 V-10Z",
    }
  : {
      left: "M-10 -10 H698 L557 244 L631 220 L481 435 L558 414 L193 1220 L-10 1220Z",
    };
const shape = Object.values(cuts).join(" ");
const outline = (w, c) =>
  svg(
    '<path d="' +
      shape +
      '" stroke="' +
      c +
      '" stroke-width="' +
      w +
      '" fill="none"/>',
  );

// Crop each painting once, then clip to the lightning edge. Reject exposed seams.
async function panel(name) {
  const { file, width, x, y } = spec.art[name];
  if (
    ![width, x, y].every(Number.isInteger) ||
    width < 1 ||
    width > 12000 ||
    y > 0
  )
    throw Error("Invalid crop: " + name);
  const left = Math.max(0, x),
    w = Math.min(W, x + width) - left;
  const image = await png(
    sharp(input(file))
      .resize(width)
      .extract({ left: left - x, top: -y, width: w, height: W }),
  );
  const full = await group([put(image, left, 0)]);
  if (!cuts[name]) return full;
  const mask = svg('<path d="' + cuts[name] + '" fill="white"/>');
  return png(sharp(full).composite([{ input: mask, blend: "dest-in" }]));
}
async function title(t, width, height, y, main) {
  const p = font.getPath(t, 0, 0, 200, { letterSpacing: main ? 0.012 : 0.027 }),
    b = p.getBoundingBox();
  const ratio = (b.x2 - b.x1) / (b.y2 - b.y1);
  if (!main) {
    width = Math.min(width, 62 * ratio);
    height = width / ratio;
    y -= height / 2;
  } else if (width / ratio < height * 0.78) {
    height = width / ratio / 0.78;
  } else width = Math.min(width, Math.round(height * ratio / 10) * 10);
  if (height < (main ? 70 : 36))
    throw Error("Shorten title or split into lines: " + t);
  const tr =
    "translate(" +
    (W - width) / 2 +
    " " +
    y +
    ") scale(" +
    width / (b.x2 - b.x1) +
    " " +
    height / (b.y2 - b.y1) +
    ") translate(" +
    -b.x1 +
    " " +
    -b.y1 +
    ")";
  const glyph = (color, stroke, dy = 0) =>
    '<g transform="translate(0 ' +
    dy +
    ')"><path transform="' +
    tr +
    '" d="' +
    p.toPathData(3) +
    '" fill="' +
    color +
    '" stroke="' +
    color +
    '" stroke-width="' +
    stroke +
    '" stroke-linejoin="round"/></g>';
  const m = svg(glyph("white", 0));
  add(
    t + " — контур",
    svg(
      glyph("#060312", main ? 29 : 22, main ? 12 : 5) +
        glyph("#1b0a23", main ? 28 : 20) +
        glyph(main ? "#642011" : "#0a2644", main ? 14 : 7, main ? 7 : 2) +
        glyph(main ? "#fff5b4" : "#d0fdff", main ? 3 : 1),
    ),
  );
  const gold = svg(
    grad(
      "gold",
      main
        ? [
            [0, "#fffde6"],
            [0.25, "#fff2a1"],
            [0.55, "#ffd059"],
            [0.86, "#ff9b27"],
            [1, "#ffcc6d"],
          ]
        : [
            [0, "#fff"],
            [1, "#a5efff"],
          ],
    ) +
      '<rect y="' +
      y +
      '" width="1200" height="' +
      height +
      '" fill="url(#gold)"/>',
  );
  const face = await png(
    sharp(gold).composite([{ input: m, blend: "dest-in" }]),
  );
  add(t, face);
}

async function render() {
  for (const name of names) add(spec.art[name].name || name, await panel(name));
  const scene = await group(layers.map((l) => put(l.input)));
  const alpha = await sharp(scene).extractChannel(3).raw().toBuffer();
  if (alpha.some((v) => v !== 255))
    throw Error("Artwork does not cover canvas");
  add(
    "Сияние маны",
    await png(sharp(outline(38, "#00cbff")).blur(22)),
    "screen",
  );
  add(
    "Разлом",
    await group([
      put(await png(sharp(outline(13, "#68eaff")).blur(5))),
      put(outline(4, "#efffff")),
    ]),
    "screen",
  );
  let shards =
    "<defs>" +
    grad("g", [
      [0, "#c7ffff"],
      [0.45, "#2cb7ff"],
      [1, "#1725a7"],
    ]) +
    "</defs>";

  const pieces = vs
    ? [
        [363, 153, 43, 30],
        [327, 198, 26, 20],
        [394, 465, 41, 11],
        [457, 585, 32, 55],
        [422, 699, 66, 33],
        [481, 751, 30, 37],
        [833, 112, 54, 30],
        [791, 182, 28, 21],
        [845, 508, 32, 32],
        [770, 617, 56, 17],
        [815, 705, 31, 8],
      ]
    : [
        [637, 145, 48, 30],
        [688, 68, 31, 20],
        [576, 294, 32, 30],
        [543, 433, 44, 16],
        [514, 549, 32, 55],
        [467, 603, 58, 28],
        [419, 677, 36, 41],
        [1102, 100, 33, 5],
        [1142, 193, 23, 21],
        [97, 658, 50, 45],
      ];
  for (const [x, y, w, r] of pieces) {
    shards +=
      '<g transform="translate(' +
      x +
      " " +
      y +
      ") rotate(" +
      r +
      ") scale(" +
      w / 100 +
      ')"><path d="M-45 0L42 -38 55 27 -18 44Z" fill="url(#g)" stroke="#bafcff" stroke-width="1.8"/><path d="M-45 0L42 -38 6 8Z" fill="#c1fcff"/><path d="M6 8L42 -38 55 27Z" fill="#2c5bd4"/><path d="M-45 0L6 8 -18 44Z" fill="#2664c4"/></g>';
  }
  add("Осколки", svg(shards));

  const gems = [];
  for (const [x, y, w] of vs
    ? [
        [346, 498, 135],
        [753, 212, 123],
      ]
    : [
        [537, 153, 131],
        [446, 409, 132],
      ])
    gems.push(put(await png(sharp(input(spec.crystal)).resize(w)), x, y));
  const two = lines.length === 2,
    cy = two ? 785 : 866;
  add("Кристаллы", await group(gems), "screen");
  add(
    "Подложка заголовка",
    svg(
      grad("n", [
        [0, "#15072f", 0],
        [0.4, "#140929", 0.77],
        [0.72, "#10051f", 0.97],
        [1, "#200b37"],
      ]) +
        '<rect y="' +
        (two ? 548 : 637) +
        '" width="1200" height="' +
        (two ? 652 : 563) +
        '" fill="url(#n)"/>',
    ),
  );

  const start = vs ? 67 : 87,
    end = vs ? 101 : 177;
  const line =
    '<path d="M' +
    start +
    " " +
    cy +
    " L" +
    end +
    " " +
    (cy - 3) +
    " v6Z M" +
    (end + 8) +
    " " +
    cy +
    ' l10 -10 10 10 -10 10Z" fill="#ffcf71"/>';
  add(
    "Золото",
    svg(line + '<g transform="translate(1200 0) scale(-1 1)">' + line + "</g>"),
  );

  await title(sub, vs ? 904 : 758, 0, cy, false);
  if (two) {
    await title(lines[0], 1000, 108, 857, true);
    await title(lines[1], 1050, 100, 1000, true);
  } else await title(lines[0], 1040, 162, 936, true);
  const chrome = input(spec.chrome);
  const crop = async (left, top, width, height, w, h) =>
    png(
      sharp(chrome)
        .extract({ left, top, width, height })
        .resize(w, h, { fit: "fill" }),
    );
  let edge = await crop(60, 0, 430, 19, 1200, 19),
    side = await crop(0, 40, 20, 350, 20, 1200);
  let frame = [
    put(edge),
    put(await png(sharp(edge).flip()), 0, 1181),
    put(side),
    put(await png(sharp(side).flop()), 1180, 0),
  ];
  for (let x of [0, 1])
    for (let y of [0, 1])
      frame.push(
        put(await crop(x * 1141, y * 562, 35, 35, 44, 44), 1156 * x, 1156 * y),
      );
  add("Рамка", await group(frame));

  const badge = await png(
    sharp(chrome)
      .extract({ left: 515, top: 0, width: 143, height: vs ? 235 : 190 })
      .resize(vs ? 142 : 162),
  );
  add(
    vs ? "VIP • Vicious Syndicate" : "Флаг класса",
    await group([put(badge, vs ? 47 : 46, 0)]),
  );
  const result = await group(
    layers.map(({ input, blend }) => ({ input, blend })),
  );
  const data = async (input) => ({
    width: W,
    height: W,
    data: new Uint8ClampedArray(
      await sharp(input).ensureAlpha().raw().toBuffer(),
    ),
  });
  const children = [];
  for (let l of layers)
    children.push({
      name: l.name,
      blendMode: l.blend == "screen" ? "screen" : "normal",
      imageData: await data(l.input),
    });

  fs.mkdirSync(output);
  fs.writeFileSync(
    out("psd"),
    writePsdBuffer(
      { width: W, height: W, imageData: await data(result), children },
      { trimImageData: false },
    ),
  );
  await sharp(result)
    .jpeg({ quality: 96, chromaSubsampling: "4:4:4" })
    .toFile(out("jpg"));
  await sharp(result).resize(260).png().toFile(out("preview.png"));
}
render().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
