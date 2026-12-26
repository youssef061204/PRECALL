/** The instrument panel: every report since 2000 as one point of light, drawn with WebGL2.
    It draws only when something changes, so an idle page costs nothing. */

export type Side = { groups: string[]; wide: Layout; tall: Layout; cases: [car: string, name: string, slug?: string, id?: number][] };
type Layout = { size: [number, number]; boxes: Record<string, [number, number, number, number]> };
export type Lamp = { index: number; x: number; y: number; r: number; count: number; shown: number };

const VERTEX = `#version 300 es
precision highp float; precision highp sampler2D;
layout(location=0) in float day; layout(location=1) in float which;
uniform sampler2D cases; uniform vec2 scale, offset; uniform float now, lit, size, hot; uniform int width;
out vec4 tint;
void main() {
  int c = int(which); vec4 info = texelFetch(cases, ivec2(c % width, c / width), 0);
  float i = float(gl_VertexID) - info.z, flags = info.w;
  float angle = i * 2.39996323, reach = sqrt(i + .5) * .56;
  vec2 at = (info.xy + reach * vec2(cos(angle), sin(angle))) * scale + offset;
  float age = now - day;
  gl_Position = age < 0. ? vec4(2., 2., 0., 1.) : vec4(at, 0., 1.);
  float fresh = age < 0. ? 0. : exp(-age / 150.);
  float light = mix(.16 + .84 * fresh, 1., lit);
  vec3 white = vec3(.925, .91, .866), amber = vec3(1., .698, .141);
  vec3 color = mix(white, amber, flags > .5 ? 1. : 0.);
  if (flags > .5) light = max(light, .5);
  if (hot >= 0.) light = int(hot) == c ? 1. : light * .45;
  tint = vec4(color * light, 1.);
  gl_PointSize = size;
}`;
const FRAGMENT = `#version 300 es
precision mediump float; in vec4 tint; out vec4 color;
void main() { vec2 p = gl_PointCoord * 2. - 1.; if (dot(p, p) > 1.) discard; color = tint; }`;

export class Field {
  readonly first: number; readonly last: number; readonly count: number;
  now: number; hot = -1;
  private readonly gl: WebGL2RenderingContext;
  private readonly at: Record<string, WebGLUniformLocation | null> = {};
  private readonly data: { x: Float32Array; y: Float32Array; start: Uint32Array; count: Uint32Array; flags: Uint8Array };
  private readonly days: Uint16Array;
  private readonly texture: WebGLTexture;
  private layout!: Layout; private tall = false; private lit = 0; private frame = 0;
  private view = { k: 1, x: 0, y: 0 }; private texels = new Float32Array(0);
  private readonly raw: DataView; private readonly cases: number;

  constructor(private readonly canvas: HTMLCanvasElement, buffer: ArrayBuffer, private readonly side: Side, private readonly inset = 0) {
    const gl = canvas.getContext('webgl2', { antialias: false, alpha: false, powerPreference: 'high-performance' });
    if (!gl) throw new Error('WebGL2 is not available');
    this.gl = gl;
    const raw = this.raw = new DataView(buffer), n = this.cases = raw.getUint32(0, true);
    this.count = raw.getUint32(4, true);
    this.first = raw.getInt32(8, true);
    this.days = new Uint16Array(buffer.slice(12 + n * 28));
    this.data = { x: new Float32Array(n), y: new Float32Array(n), start: new Uint32Array(n), count: new Uint32Array(n), flags: new Uint8Array(n) };
    const which = new Uint16Array(this.count);
    for (let c = 0; c < n; c++) {
      const o = 12 + c * 28;
      this.data.start[c] = raw.getUint32(o + 16, true); this.data.count[c] = raw.getUint32(o + 20, true); this.data.flags[c] = raw.getUint8(o + 25);
      which.fill(c, this.data.start[c], this.data.start[c]! + this.data.count[c]!);
    }
    this.last = this.days.reduce((a, b) => Math.max(a, b), 0);
    this.now = this.last;
    const program = gl.createProgram()!;
    for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]] as const) {
      const shader = gl.createShader(type)!;
      gl.shaderSource(shader, source); gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader) ?? 'shader');
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program); gl.useProgram(program);
    for (const name of ['cases', 'scale', 'offset', 'now', 'lit', 'size', 'hot', 'width']) this.at[name] = gl.getUniformLocation(program, name);
    for (const [slot, values] of [[0, this.days], [1, which]] as const) {
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, values, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(slot); gl.vertexAttribPointer(slot, 1, gl.UNSIGNED_SHORT, false, 0, 0);
    }
    this.texture = gl.createTexture()!;
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.blendEquation(gl.MAX);      // overlapping points never wash out to white
    gl.clearColor(12 / 255, 14 / 255, 14 / 255, 1);
    new ResizeObserver(() => this.fit()).observe(canvas);
    this.fit();
  }

  private fit() {
    const { canvas, gl } = this, dpr = Math.min(devicePixelRatio || 1, 2), w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    this.tall = w / h < 1.08;
    this.layout = this.tall ? this.side.tall : this.side.wide;
    for (let c = 0; c < this.cases; c++) {
      const o = 12 + c * 28 + (this.tall ? 8 : 0);
      this.data.x[c] = this.raw.getFloat32(o, true); this.data.y[c] = this.raw.getFloat32(o + 4, true);
    }
    const wide = 256, rows = Math.ceil(this.cases / wide), texels = this.texels = new Float32Array(wide * rows * 4);
    for (let c = 0; c < this.cases; c++) texels.set([this.data.x[c]!, this.data.y[c]!, this.data.start[c]!, this.data.flags[c]!], c * 4);
    gl.bindTexture(gl.TEXTURE_2D, this.texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, wide, rows, 0, gl.RGBA, gl.FLOAT, texels);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.uniform1i(this.at.width!, wide);
    const [W, H] = this.layout.size, k = Math.min((w - 2 * this.inset) / W, (h - 2 * this.inset) / H);
    this.view = { k, x: (w - W * k) / 2, y: (h - H * k) / 2 };
    this.draw();
    canvas.dispatchEvent(new CustomEvent('fit'));
  }

  draw() { this.frame ||= requestAnimationFrame(() => { this.frame = 0; this.paint(); }); }

  private paint() {
    const { gl, canvas, view } = this, w = canvas.clientWidth, h = canvas.clientHeight, dpr = canvas.width / w;
    gl.viewport(0, 0, canvas.width, canvas.height); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(this.at.scale!, 2 * view.k / w, -2 * view.k / h);
    gl.uniform2f(this.at.offset!, 2 * view.x / w - 1, 1 - 2 * view.y / h);
    gl.uniform1f(this.at.now!, this.now); gl.uniform1f(this.at.lit!, this.lit); gl.uniform1f(this.at.hot!, this.hot);
    gl.uniform1f(this.at.size!, Math.max(1.1, view.k * dpr * 0.92));
    gl.drawArrays(gl.POINTS, 0, this.count);
  }

  /** Like a car at ignition: every lamp comes on, then only what is active now stays lit. */
  ignite(seconds = 1.1) {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const began = performance.now();
    const step = () => {
      const t = (performance.now() - began) / 1000;
      this.lit = t < seconds * .55 ? 1 : Math.max(0, 1 - (t - seconds * .55) / (seconds * .45));
      this.paint();
      if (t < seconds) requestAnimationFrame(step);
    };
    this.lit = 1; step();
  }

  /** Go to a day. Whether a lamp was rising then is worked out again, by the rule the pipeline uses. */
  travel(day: number) {
    this.now = Math.max(0, Math.min(this.last, day));
    for (let c = 0; c < this.cases; c++) {
      const all = this.upTo(c, this.now), half = all - this.upTo(c, this.now - 183), before = all - half - this.upTo(c, this.now - 366);
      this.texels[c * 4 + 3] = half >= 8 && half >= 2 * Math.max(before, 1) ? 1 : 0;
    }
    const { gl } = this;
    gl.bindTexture(gl.TEXTURE_2D, this.texture);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 256, Math.ceil(this.cases / 256), gl.RGBA, gl.FLOAT, this.texels);
    this.draw();
  }

  /** The lamps rising fastest on the current day. */
  risers(most: number): { index: number; half: number }[] {
    const out: { index: number; half: number }[] = [];
    for (let c = 0; c < this.cases; c++) if (this.texels[c * 4 + 3]) out.push({ index: c, half: this.shown(c) - this.upTo(c, this.now - 183) });
    return out.sort((a, b) => b.half - a.half).slice(0, most);
  }

  total(): number { let n = 0; for (let c = 0; c < this.cases; c++) n += this.shown(c); return n; }

  /** Reports a case had by the current date (its points are sorted by day). */
  shown(c: number): number { return this.upTo(c, this.now); }

  private upTo(c: number, day: number): number {
    let low = this.data.start[c]!, high = low + this.data.count[c]!;
    const start = low;
    while (low < high) { const mid = (low + high) >> 1; if (this.days[mid]! <= day) low = mid + 1; else high = mid; }
    return low - start;
  }

  lampAt(px: number, py: number): Lamp | null {
    const x = (px - this.view.x) / this.view.k, y = (py - this.view.y) / this.view.k;
    let found = -1, near = Infinity;
    for (let c = 0; c < this.cases; c++) {
      const d = Math.hypot(x - this.data.x[c]!, y - this.data.y[c]!) - Math.sqrt(this.data.count[c]!) * .56;
      if (d < near) { near = d; found = c; }
    }
    return near * this.view.k > 6 ? null : this.lamp(found);
  }

  lamp(c: number): Lamp {
    return { index: c, x: this.data.x[c]! * this.view.k + this.view.x, y: this.data.y[c]! * this.view.k + this.view.y,
      r: Math.sqrt(this.data.count[c]!) * .56 * this.view.k, count: this.data.count[c]!, shown: this.shown(c) };
  }

  /** District rectangles in page pixels, for the labels. */
  districts() {
    const { k, x, y } = this.view;
    return Object.entries(this.layout.boxes).map(([group, b]) => ({ group, x: b[0] * k + x, y: b[1] * k + y, w: b[2] * k, h: b[3] * k }));
  }

  date(day = this.now) { return new Date((this.first + day) * 864e5); }
}

export async function loadField(canvas: HTMLCanvasElement, base: string, inset = 0): Promise<{ field: Field; side: Side }> {
  const [buffer, side] = await Promise.all([
    fetch(`${base}data/field.bin`).then((r) => { if (!r.ok) throw new Error('field'); return r.arrayBuffer(); }),
    fetch(`${base}data/field.json`).then((r) => { if (!r.ok) throw new Error('field'); return r.json() as Promise<Side>; }),
  ]);
  return { field: new Field(canvas, buffer, side, inset), side };
}
