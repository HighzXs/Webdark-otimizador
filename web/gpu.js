// Teste 3D (raymarching em WebGL). Roda na janela separada gpu3d.html (gpu3d.py).
// cena 3D pesada (raymarching): esferas girando sobre um chão, calculada ponto a ponto na placa de vídeo
const FRAG = `precision highp float; uniform float t; uniform vec2 r;
  float map(vec3 p){ float d = p.y + 1.0;
    for (int i = 0; i < 6; i++) { float a = t + float(i) * 1.047;
      d = min(d, length(p - vec3(2.0 * cos(a), 0.4 * sin(a * 2.0), 2.0 * sin(a))) - 0.55); }
    return d; }
  vec3 nrm(vec3 p){ vec2 e = vec2(0.002, 0.0); return normalize(vec3(map(p+e.xyy)-map(p-e.xyy), map(p+e.yxy)-map(p-e.yxy), map(p+e.yyx)-map(p-e.yyx))); }
  void main(){ vec2 uv = (gl_FragCoord.xy * 2.0 - r) / r.y; vec3 ro = vec3(0.0, 1.2, -5.0), rd = normalize(vec3(uv.x, uv.y - 0.35, 1.8));
    float d = 0.0; for (int i = 0; i < 90; i++) { float h = map(ro + rd * d); if (h < 0.001 || d > 30.0) break; d += h; }
    vec3 col = vec3(0.04);
    if (d < 30.0) { vec3 p = ro + rd * d, n = nrm(p), l = normalize(vec3(0.6, 0.8, -0.4)); float s = 1.0, k = 0.05;
      for (int i = 0; i < 40; i++) { float h = map(p + l * k); s = min(s, 12.0 * h / k); k += clamp(h, 0.03, 0.4); if (s < 0.01) break; }
      col = vec3(0.55, 0.75, 0.3) * max(dot(n, l), 0.0) * clamp(s, 0.15, 1.0) + 0.08; }
    gl_FragColor = vec4(col, 1.0); }`;

// -> {fps: quadros de 960x540 por segundo, gpu: nome da placa} ou null sem WebGL
async function gpu(canvas, seconds = 8) {
  const gl = canvas.getContext("webgl", { powerPreference: "high-performance", antialias: false });
  if (!gl) return null;
  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const prog = gl.createProgram();
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, "attribute vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }"));
  gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FRAG));
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null;
  gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  gl.uniform2f(gl.getUniformLocation(prog, "r"), canvas.width, canvas.height);
  const time = gl.getUniformLocation(prog, "t"), px = new Uint8Array(4);
  const draw = (now) => { gl.uniform1f(time, now / 1000); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); };
  const frame = () => new Promise((res) => requestAnimationFrame(res));
  draw(0);                                   // o primeiro desenho compila o programa: fora da conta
  let frames = 0, spent = 0;
  const end = performance.now() + seconds * 1000;
  while (performance.now() < end && canvas.isConnected) {
    const t0 = performance.now();            // desenha em blocos de 50 ms: o readPixels espera a placa, o vsync não limita
    do { draw(performance.now()); frames++; } while (performance.now() - t0 < 50);
    spent += performance.now() - t0;
    await frame();
  }
  const ext = gl.getExtension("WEBGL_debug_renderer_info");
  return { fps: spent ? Math.round(frames / spent * 10000) / 10 : 0, gpu: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : "" };
}

