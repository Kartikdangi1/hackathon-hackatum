import { BufferGeometry, Float32BufferAttribute, Vector3 } from 'three';

const ROWS = 104;
const SIDES = 26;
const TAU = 2 * Math.PI;
const signedPower = (value, exponent) => Math.sign(value) * Math.pow(Math.abs(value), exponent);

// Each half of the figure eight is sampled separately, but the joins share one
// position, tangent, and cross-section. The two joins approach at different depths.
function infinity(strand, u) {
  const angle = (u + strand % 2) * Math.PI;
  const wave = Math.sin(angle);
  return new Vector3(
    (3.85 + .52 * wave) * wave,
    (1.66 + .33 * wave) * Math.sin(2 * angle) + .39 * wave,
    .59 * Math.cos(angle) + .27 * Math.sin(2 * angle) + .12 * wave
  );
}

function listening(strand, u) {
  const upper = strand % 2 === 0 ? 1 : -1;
  const x = (u - .5) * 14 + upper * .35;
  return new Vector3(
    x,
    upper * (.51 + .93 * Math.sin(TAU * u + .45)) + .22 * Math.sin(Math.PI * u),
    upper * (.36 + .26 * Math.cos(TAU * u))
  );
}

function layers(strand, u) {
  const row = strand - 1.5;
  const x = (u - .5) * 6.75 + .56 * row;
  return new Vector3(
    x,
    .81 * row + .45 * Math.sin(u * Math.PI) + .27 * Math.sin(u * TAU) + .16 * x,
    -.51 * row + .52 * Math.cos(u * Math.PI) - .16 * x
  );
}

function waveform(strand, u) {
  const x = (u - .5) * 8.9;
  const envelope = Math.pow(Math.abs(Math.sin(Math.PI * u)), 1.4);
  const period = TAU * u;
  return new Vector3(
    x,
    (strand % 2 - .5) * .16 + envelope * (.48 * Math.sin(4 * period) + .26 * Math.sin(8 * period)),
    (strand % 2 - .5) * .22
  );
}

function portals(strand, u) {
  const side = strand % 2 === 0 ? -1 : 1;
  return new Vector3(
    side * (2.2 + 2.5 * u),
    Math.sin(u * Math.PI) * 2.6 - 1.55,
    .65 * Math.cos(u * Math.PI)
  );
}

const shapes = [
  { path: infinity, width: .64, thickness: .146, bevel: .56, twist: (s, u) => .27 + .72 * Math.sin((s % 2 + u) * Math.PI * 2) + .19 * Math.cos((s % 2 + u) * Math.PI) },
  { path: listening, width: .41, thickness: .079, bevel: .55, twist: (s, u) => (s % 2 ? -1 : 1) * (.53 + .74 * Math.sin(u * TAU)) },
  { path: layers, width: .73, thickness: .065, bevel: .42, twist: (s, u) => .57 + .23 * Math.sin(u * Math.PI) },
  { path: waveform, width: .049, thickness: .029, bevel: 1, twist: () => 0 },
  { path: portals, width: .63, thickness: .067, bevel: .52, twist: (s, u) => .4 + .68 * Math.cos(u * Math.PI) }
];

function profile(shape, index, strand, u) {
  const taper = index === 0 ? 1 + .135 * Math.sin((strand % 2 + u) * Math.PI)
    : Math.min(1, .08 + 3.2 * Math.pow(Math.sin(Math.PI * u), .5));
  const splits = strand < 2 || index === 2 ? 1 : .001;
  return { taper, splits };
}

function sample(index, thread) {
  const shape = shapes[index];
  const vertices = [];
  const indices = [];
  const tints = [];
  const front = new Vector3(0, 0, 1);
  const strandCount = thread ? 2 : 4;
  for (let strand = 0; strand < strandCount; strand += 1) {
    const offset = vertices.length / 3;
    for (let row = 0; row <= ROWS; row += 1) {
      const u = row / ROWS;
      const center = shape.path(strand, u);
      const tangent = shape.path(strand, u + .0001).sub(shape.path(strand, u - .0001)).normalize();
      const twist = shape.twist(strand, u);
      const side = front.clone().cross(tangent).normalize().applyAxisAngle(tangent, twist);
      const depth = tangent.clone().cross(side).normalize();
      const { taper, splits } = profile(shape, index, strand, u);
      if (thread) {
        const phase = index === 0 ? (strand + u) * Math.PI : u * TAU;
        const modulation = .035 * Math.sin(phase * 14) + .022 * Math.sin(phase * 27);
        center.addScaledVector(side, (strand ? .14 : -.18) + modulation);
        center.addScaledVector(depth, shape.thickness * .57 + .016 * Math.cos(phase * 21));
      }
      const width = thread ? .008 : shape.width * taper * splits;
      const thickness = thread ? .008 : shape.thickness * taper * splits;
      for (let j = 0; j < SIDES; j += 1) {
        const a = j / SIDES * TAU;
        const p = center.clone().addScaledVector(side, width * signedPower(Math.cos(a), shape.bevel))
          .addScaledVector(depth, thickness * signedPower(Math.sin(a), shape.bevel));
        vertices.push(p.x, p.y, p.z);
        const t = Math.sin((strand % 2 + u) * Math.PI);
        const cool = Math.max(0, t);
        const warm = Math.max(0, -t);
        const shade = strand < 2 ? [1 - .04 * cool, 1 - .047 * warm, 1 - .034 * cool - .09 * warm]
          : strand === 2 ? [.97, .86, .91] : [.93, .90, 1];
        tints.push(...shade);
        if (row < ROWS) {
          const v = offset + row * SIDES + j;
          const next = offset + row * SIDES + (j + 1) % SIDES;
          indices.push(v, next, v + SIDES, next, next + SIDES, v + SIDES);
        }
      }
    }
  }
  const geometry = new BufferGeometry();
  geometry.setIndex(indices);
  geometry.setAttribute('position', new Float32BufferAttribute(vertices, 3));
  geometry.setAttribute('color', new Float32BufferAttribute(tints, 3));
  geometry.computeVertexNormals();
  if (index === 0) {
    const normals = geometry.getAttribute('normal');
    const a = new Vector3(), b = new Vector3();
    const stride = (ROWS + 1) * SIDES;
    for (let side = 0; side < SIDES; side += 1) {
      for (const [first, second] of [[side, SIDES * ROWS + stride + side], [SIDES * ROWS + side, stride + side]]) {
        a.fromBufferAttribute(normals, first).add(b.fromBufferAttribute(normals, second)).normalize();
        normals.setXYZ(first, a.x, a.y, a.z);
        normals.setXYZ(second, a.x, a.y, a.z);
      }
    }
  }
  return geometry;
}

export function createRibbon(thread = false) {
  const base = sample(0, thread);
  base.morphAttributes.position = [];
  base.morphAttributes.normal = [];
  for (let i = 1; i < shapes.length; i += 1) {
    const target = sample(i, thread);
    base.morphAttributes.position.push(target.getAttribute('position'));
    base.morphAttributes.normal.push(target.getAttribute('normal'));
    target.dispose();
  }
  return base;
}
