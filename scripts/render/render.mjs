// node scripts/render/render.mjs <out folder> [scenes] [width] [samples]
// Path traced pictures for property and grocery websites (backend/app/stock/realestate-m*, shop-*): shapes in
// scenes.glsl, light in trace.glsl. Ours to use, no licence needed. Uses the Chrome already on this computer.
import fs from "fs"; import path from "path"; import { createRequire } from "module"; import { fileURLToPath } from "url";
const here = path.dirname(fileURLToPath(import.meta.url)), { chromium } = createRequire(path.join(here, "../../frontend/package.json"))("@playwright/test");
const NAMES = ["realestate-m1", "realestate-m2", "realestate-m3", "realestate-m4", "shop-hero", "shop-g1", "shop-g2", "shop-g3"];
const CAM = [ // eye, look, fov, lens
  [[4.9, 3.0, 7.4], [.1, 1.0, -.1], 1.85, .035], [[2.6, 1.35, 3.6], [-.05, .36, 0], 1.75, .02], [[3.4, 3.6, 5.0], [-.2, 0, -.1], 1.7, .03], [[3.6, .8, 6.2], [.45, 1.95, -.4], 1.3, .02],
  [[.6, 2.9, 6.0], [-.1, .62, -.1], 1.8, .07], [[.4, 1.6, 6.2], [-.2, 1.05, 0], 1.8, .05], [[1.1, 1.75, 4.6], [.05, .5, 0], 1.8, .04], [[.5, 1.5, 4.0], [0, .38, 0], 1.75, .05]];
const [out, which = "0,1,2,3,4,5,6,7", W = "1200", N = "300"] = process.argv.slice(2), w = +W, h = Math.round(w * .75); fs.mkdirSync(out, { recursive: true });
const src = fs.readFileSync(path.join(here, "trace.glsl"), "utf8").replace("//SCENES", fs.readFileSync(path.join(here, "scenes.glsl"), "utf8"));
const b = await chromium.launch({ channel: "chrome", args: ["--use-angle=metal", "--enable-gpu"] });
for (const s of which.split(",").map(Number)) {
  const t0 = Date.now(), p = await b.newPage(); p.on("console", (m) => console.log(m.text().slice(0, 1500)));
  const url = await p.evaluate(async ({ src, s, w, h, N, cam }) => {
    const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("webgl2", { preserveDrawingBuffer: true }); g.getExtension("EXT_color_buffer_float");
    const mk = (fs) => { const P = g.createProgram(); for (const [t, x] of [[g.VERTEX_SHADER, "#version 300 es\nvoid main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0,1);}"], [g.FRAGMENT_SHADER, fs]]) { const S = g.createShader(t); g.shaderSource(S, x); g.compileShader(S); if (!g.getShaderParameter(S, g.COMPILE_STATUS)) console.log(g.getShaderInfoLog(S)); g.attachShader(P, S); } g.linkProgram(P); return P; };
    const A = mk(`#version 300 es\n#define SCENE ${s}\n` + src), B = mk(`#version 300 es
precision highp float;out vec4 o;uniform sampler2D t;void main(){ivec2 q=ivec2(gl_FragCoord.xy);vec4 v=texelFetch(t,q,0);vec3 x=v.rgb/v.a*.56;x=(x*(2.51*x+.03))/(x*(2.43*x+.59)+.14);o=vec4(pow(clamp(x,0.,1.),vec3(1./2.2)),1);}`);
    const T = [0, 1].map(() => { const t = g.createTexture(); g.bindTexture(g.TEXTURE_2D, t); g.texStorage2D(g.TEXTURE_2D, 1, g.RGBA32F, w, h); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, g.NEAREST); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MAG_FILTER, g.NEAREST); const f = g.createFramebuffer(); g.bindFramebuffer(g.FRAMEBUFFER, f); g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, t, 0); g.clearBufferfv(g.COLOR, 0, [0, 0, 0, 0]); return [t, f]; });
    g.viewport(0, 0, w, h); g.useProgram(A); const u = (n) => g.getUniformLocation(A, n); g.uniform2f(u("res"), w, h); g.uniform3fv(u("eye"), cam[0]); g.uniform3fv(u("look"), cam[1]); g.uniform1f(u("fov"), cam[2]); g.uniform1f(u("lens"), cam[3]);
    const px = new Float32Array(4), tile = 300; g.enable(g.SCISSOR_TEST);
    for (let i = 0; i < N; i++) { g.bindTexture(g.TEXTURE_2D, T[i & 1][0]); g.bindFramebuffer(g.FRAMEBUFFER, T[1 - (i & 1)][1]); g.uniform1f(u("frame"), i + 1); for (let y = 0; y < h; y += tile) for (let x = 0; x < w; x += tile) { g.scissor(x, y, tile, tile); g.drawArrays(g.TRIANGLES, 0, 3); g.flush(); } g.readPixels(0, 0, 1, 1, g.RGBA, g.FLOAT, px); await new Promise((r) => setTimeout(r)); }
    g.disable(g.SCISSOR_TEST); g.bindFramebuffer(g.FRAMEBUFFER, null); g.useProgram(B); g.bindTexture(g.TEXTURE_2D, T[N & 1][0]); g.drawArrays(g.TRIANGLES, 0, 3); return c.toDataURL("image/png");
  }, { src, s, w, h, N: +N, cam: CAM[s] });
  fs.writeFileSync(path.join(out, NAMES[s] + ".png"), Buffer.from(url.split(",")[1], "base64")); console.log(NAMES[s], ((Date.now() - t0) / 1000).toFixed(1) + "s"); await p.close();
}
await b.close();
