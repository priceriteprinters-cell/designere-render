// "How electric cars work" (~60 s, realistic cutaway) - Designere by Sajid Ahmed
// Same renderer/look as the car-engine film: optics.hpp depth rasteriser + one ghost layer, GGX key + softbox env,
// ACES filmic, DOF, bloom, grain, SSxSS supersampling, floor SSR. Generic EV, no brands.
// Rear drive unit: battery pack in the floor -> inverter (DC->3-phase AC) -> motor -> 2-stage 9:1 reduction -> axle.
// Usage: ev W H FIRST COUNT [anchors]   (30 fps; wheel angle + speed per frame from drive.txt)
#include "optics.hpp"
#include <string>
#include <cstdio>

static int SS = 3;
static vector<float> DANG, DSPD;
constexpr float WR = .34f;                    // wheel radius
constexpr float AXF = 1.45f, AXR = -1.45f, TRK = .80f;
constexpr float MX = -0.95f, MY = .34f;       // motor axis (along Z)
constexpr float IX1 = -1.17f, FX = -1.45f;    // intermediate / final gear centres (y = MY)
constexpr float PX0 = -0.72f, PX1 = 1.02f, PZ = .66f, PY0 = .10f, PY1 = .28f; // battery pack
const V INV = {-0.95f, .555f, .18f};          // inverter base centre
const V OBCC = {-1.78f, .50f, .42f};          // onboard charger
const V PORT = {-1.90f, .84f, .93f};          // charge port (left rear quarter)

struct Key { float t, yaw, pitch, dist, ax, ay, az, fov; };
static const Key keys[] = {
 { 0.0f,  42, 11, 7.3f,  .0f, .62f,  .0f, 40},
 { 4.4f,  28, 13, 6.9f,  .0f, .60f,  .0f, 40},
 { 7.4f,  12, 30, 6.4f,  .15f,.42f,  .0f, 40},
 {11.6f, -10, 44, 4.6f,  .20f,.26f,  .10f, 40},
 {15.6f, -30, 38, 4.2f, -.30f,.30f,  .15f, 40},
 {19.0f, -56, 26, 2.9f, -.90f,.56f,  .18f, 40},
 {24.2f, -40, 20, 2.8f, -.92f,.50f,  .18f, 40},
 {25.8f,   2,  9, 1.50f, MX,  .34f,  .18f, 40},
 {31.8f,   8, 11, 1.38f, MX,  .34f,  .18f, 40},
 {33.8f,-138, 34, 2.5f, -1.18f,.36f,-.06f, 40},
 {38.4f,-120, 28, 2.9f, -1.15f,.38f,-.10f, 40},
 {40.4f, -34, 26, 5.2f, -.40f,.42f,  .0f, 40},
 {44.8f, -16, 24, 5.6f, -.30f,.42f,  .0f, 40},
 {46.8f, -36, 18, 6.0f, -2.45f,.70f, .95f, 40},
 {50.4f, -30, 20, 6.3f, -2.40f,.78f, 1.00f, 40},
 {54.8f, -24, 22, 6.6f, -2.20f,.72f, 1.00f, 40},
 {57.6f,  34, 14, 6.3f,  .0f, .62f,  .0f, 40},
 {62.6f,  46, 12, 6.9f,  .0f, .64f,  .0f, 40},
};
constexpr int NK = sizeof(keys) / sizeof(Key);
inline float crom(float a, float b, float c, float d, float u) { return .5f * (2 * b + (-a + c) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (-a + 3 * b - 3 * c + d) * u * u * u); }
Key camAt(float t) {
 int i = 0; while (i < NK - 2 && t > keys[i + 1].t) i++;
 float u = sat((t - keys[i].t) / (keys[i + 1].t - keys[i].t));
 u = mix(u, curve(u), .55f);
 const Key &a = keys[max(0, i - 1)], &b = keys[i], &c = keys[i + 1], &d = keys[min(NK - 1, i + 2)];
 Key k; k.t = t;
#define CR(f) k.f = crom(a.f, b.f, c.f, d.f, u)
 CR(yaw); CR(pitch); CR(dist); CR(ax); CR(ay); CR(az); CR(fov);
 k.dist = max(k.dist, 1.2f); k.pitch = clamp(k.pitch, 2.f, 60.f);
 return k;
}
inline float win(float t, float a, float b, float r = .35f) { return ease(a, a + r, t) * (1 - ease(b - r, b, t)); }
inline V lin(unsigned hex) { V c = rgb(hex); return V(powf(c.x, 2.2f), powf(c.y, 2.2f), powf(c.z, 2.2f)); }

enum { FLOOR = 1, TRAY, STEEL, CELL, CELLTOP, BUSBAR, MODULE, CABLE, INVBOX, IGBT, CAP, STATOR, COPPER, ROTOR = COPPER + 8, MAGN, MAGS,
       SHAFT, GEAR, TYRE, RIM, HUB, DISC, OBCM, POST, SCREEN, LED, PLUG, PORTM, FIELD, FABRIC, DASH, HOUSING,
       PDC, PU, PV, PW, PREGEN, PAC, PPOW,
       GBODY, GEDGE, GLIGHT, GTAIL, NMAT };

// SOC model shared with overlay.py
inline float socAt(float t) { return .62f + .02f * ease(39.6f, 45.0f, t) + .06f * ease(46.4f, 50.6f, t) + .16f * ease(51.2f, 55.3f, t); }

struct EV : Lab {
 float t, ang, spd, rotor, field, reveal, bodyVis, fDrive, fRegen, fAC, fDC, soc, cableOn, acPost, dcPost, fieldVis;
 float hl[NMAT] = {0};
 std::string anchors;
 V keyDir, fillDir, rimL, rimR, eye;
 vector<V> pDC, pDCn, pPh[3], pMechA, pMechB, pExt, pPortObc, pObcPack, pPortPack;
 EV(int w, int h, int f, bool anchorOnly) : Lab(w, h), t(f / 30.f) {
   spans = true;
   int fi = DANG.empty() ? 0 : min<int>(f, DANG.size() - 1);
   ang = DANG.empty() ? t * 1.2f : DANG[fi]; spd = DSPD.empty() ? .4f : DSPD[fi];
   rotor = -9 * ang;
   fRegen = win(t, 39.4f, 45.2f, .5f);
   field = rotor + (fRegen > .5f ? .55f : -.55f);
   reveal = ease(5.4f, 7.2f, t) * (1 - ease(60.2f, 61.6f, t) * 0);
   bodyVis = 1 - .55f * win(t, 17.6f, 38.9f, 1.2f);
   fDrive = win(t, 1.2f, 7.0f, .6f) + win(t, 9.6f, 38.9f, .5f) + win(t, 56.6f, 62.5f, .6f);
   fAC = win(t, 46.2f, 50.7f, .4f); fDC = win(t, 51.0f, 55.5f, .4f);
   soc = socAt(t);
   cableOn = win(t, 45.7f, 56.2f, .5f);
   acPost = win(t, 45.4f, 50.8f, .5f); dcPost = ease(50.5f, 51.1f, t) * (1 - ease(56.0f, 56.8f, t));
   fieldVis = win(t, 25.2f, 32.6f, .6f);
   hl[CELL] = hl[CELLTOP] = win(t, 8.0f, 12.4f); hl[MODULE] = win(t, 8.6f, 12.4f);
   hl[INVBOX] = win(t, 17.2f, 21.0f); hl[STATOR] = win(t, 25.6f, 28.4f); hl[ROTOR] = hl[MAGN] = hl[MAGS] = win(t, 27.8f, 30.2f);
   hl[GEAR] = win(t, 33.2f, 36.6f); hl[SHAFT] = win(t, 35.4f, 38.4f); hl[OBCM] = win(t, 46.4f, 50.4f);
   buildPaths();
   Key k = camAt(t);
   float yw = k.yaw * pi / 180, pt = k.pitch * pi / 180;
   V aim = {k.ax, k.ay, k.az};
   eye = aim + V(sinf(yw) * cosf(pt), sinf(pt), cosf(yw) * cosf(pt)) * k.dist;
   cam.look(eye, aim, k.fov, 0);
   if (anchorOnly) { emitAnchors(w, h); return; }
   build();
   float ap = 4.0f * ease(7.0f, 2.0f, k.dist) + 1.0f;
   stock = {cam.focus, .55f + .06f * k.dist, ap, .20f, .24f, .010f, .80f, .86f, 1.5f};
   keyDir = unit(V(-.50f, 1, .70f)); fillDir = unit(V(.9f, .35f, .6f)); rimL = unit(V(-1, .35f, -.55f)); rimR = unit(V(1, .45f, -.5f));
   sun = {keyDir, {0, .5f, 0}, 13.0f, 3072, .004f};
   width = .05f;
   render();
 }
 static vector<V> bezPts(V a, V b, V c, V d, int n = 24) { vector<V> o; for (int i = 0; i <= n; i++) o.push_back(bez(a, b, c, d, float(i) / n)); return o; }
 static vector<V> cat(vector<V> a, const vector<V> &b) { a.insert(a.end(), b.begin(), b.end()); return a; }
 // cable routes (shared by geometry and particles)
 vector<V> cDC(float z) const { return bezPts({PX0 - .02f, .24f, z}, {PX0 - .14f, .30f, z}, {-0.70f, .60f, z}, {-0.75f, .60f, z}); }
 vector<V> cPh(int k) const { float z = .08f + .10f * k; return bezPts({-1.15f, .60f, z}, {-1.32f, .60f, z}, {-1.30f, .38f, z}, {-1.125f, .38f, z}); }
 vector<V> cExt() const { return bezPts({-3.74f, .95f, 1.25f}, {-3.40f, -.30f, 1.35f}, {-2.40f, .05f, 1.25f}, PORT + V(0, 0, .02f), 40); }
 vector<V> cPortObc() const { return bezPts(PORT, PORT + V(.02f, -.14f, -.22f), {-1.80f, .62f, .62f}, OBCC + V(0, .05f, .13f)); }
 vector<V> cObcPack() const { return bezPts(OBCC + V(.14f, 0, .06f), {-1.35f, .62f, .52f}, {-1.00f, .36f, .52f}, {PX0 - .02f, .24f, .52f}); }
 vector<V> cPortPack() const { return bezPts(PORT, {-1.60f, .86f, .80f}, {-1.05f, .42f, .62f}, {PX0 - .02f, .24f, .60f}); }
 void buildPaths() {
   pDC = cat({{.85f, .30f, .30f}, {PX0 + .04f, .30f, .30f}}, cDC(.30f));
   pDCn = cDC(.40f); std::reverse(pDCn.begin(), pDCn.end());
   for (int k = 0; k < 3; k++) pPh[k] = cPh(k);
   pMechA = {{MX, MY, .34f}, {MX, MY, -.02f}, {IX1, MY, -.02f}, {IX1, MY, -.10f}, {FX, MY, -.10f}, {FX, MY, .74f}};
   pMechB = {{MX, MY, .34f}, {MX, MY, -.02f}, {IX1, MY, -.02f}, {IX1, MY, -.10f}, {FX, MY, -.10f}, {FX, MY, -.74f}};
   pExt = cExt(); pPortObc = cPortObc(); pObcPack = cObcPack(); pPortPack = cPortPack();
 }
 V along(const vector<V> &P, float u) const {
   float tot = 0; for (size_t i = 1; i < P.size(); i++) tot += len(P[i] - P[i - 1]);
   float s = sat(u) * tot;
   for (size_t i = 1; i < P.size(); i++) { float l = len(P[i] - P[i - 1]); if (s <= l || i == P.size() - 1) return mix(P[i - 1], P[i], sat(s / max(l, 1e-6f))); s -= l; }
   return P.back();
 }
 float plen(const vector<V> &P) const { float tot = 0; for (size_t i = 1; i < P.size(); i++) tot += len(P[i] - P[i - 1]); return tot; }
 // ---------- anchors ----------
 void emitAnchors(int w, int h) {
   auto put = [&](const char *n, V p) { V s = cam.screen(p, w, h); char b[160]; snprintf(b, 160, "\"%s\":[%.1f,%.1f,%.3f],", n, s.x, s.y, s.z); anchors += b; };
   put("pack", {.55f, PY1, PZ}); put("module", {.30f, PY1 + .02f, .33f}); put("cell", {-.05f, PY1 + .07f, .50f}); put("packC", {.15f, PY1, 0});
   put("dcbus", along(cDC(.30f), .55f)); put("inverter", INV + V(0, .10f, .18f)); put("igbt", INV + V(.10f, .05f, .10f));
   put("phase", along(cPh(2), .45f)); put("motor", {MX, MY + .17f, .30f}); put("stator", V(MX, MY, .34f) + V(.145f * cosf(2.4f), .145f * sinf(2.4f), 0));
   put("coil", V(MX, MY, .34f) + V(.10f * cosf(-.5f), .10f * sinf(-.5f), 0)); put("rotor", V(MX, MY, .34f) + V(.045f * cosf(field + 2.4f), .045f * sinf(field + 2.4f), 0));
   put("fieldTip", V(MX, MY, .355f) + V(cosf(field), sinf(field), 0) * .06f);
   put("pinion", {MX, MY + .05f, -.02f}); put("gearInt", {IX1, MY + .16f, -.02f}); put("gearFinal", {FX, MY + .20f, -.10f}); put("axle", {FX, MY, -.45f}); put("axleL", {FX, MY, .45f});
   put("wheelR", {AXR, WR, TRK + .1f}); put("wheelRR", {AXR, WR, -TRK - .1f}); put("wheelF", {AXF, WR, TRK + .1f});
   put("obc", OBCC + V(0, .05f, .13f)); put("port", PORT); put("acpost", {-3.90f, 1.05f, 1.32f}); put("dcpost", {-3.83f, 1.30f, 1.56f});
   put("cableExt", along(cExt(), .45f)); put("dcfast", along(cPortPack(), .5f)); put("obcpack", along(cObcPack(), .5f));
   put("car", {0, 1.2f, 0}); put("carTop", {0, 1.50f, 0});
   printf("{\"t\":%.4f,\"ang\":%.4f,\"spd\":%.4f,\"rotor\":%.4f,\"field\":%.4f,%s\"focal\":%.1f}\n", t, ang, spd, rotor, field, anchors.c_str(), cam.focal(w));
 }
 // ---------- geometry helpers ----------
 void gearXY(V c, float r, int teeth, float wdt, float rot, Ink ink) {
   live.tube(c - Z * wdt * .5f, c + Z * wdt * .5f, r - .004f, r - .004f, ink, 48);
   float pitch = tau * r / teeth;
   for (int k = 0; k < teeth; k++) { float a = rot + k * tau / teeth; V d = X * cosf(a) + Y * sinf(a), tg = X * -sinf(a) + Y * cosf(a);
     live.block(c + d * (r + .004f), d * .010f, tg * (pitch * .24f), Z * wdt * .5f, ink); }
   live.tube(c - Z * (wdt * .5f + .004f), c + Z * (wdt * .5f + .004f), r * .35f, r * .35f, Ink(lin(0x6d7278), GEAR), 24);
 }
 void wheel(float xw, int sd) {
   auto &s = live; V c = {xw, WR, sd * TRK}; V o = Z * float(sd);
   Ink ty(lin(0x111214), TYRE);
   s.tube(c - Z * .10f, c + Z * .10f, WR, WR, ty, 56, false);
   s.arc(c + Z * .10f, X, Y, .225f, WR - .012f, 0, tau, ty, 56); s.arc(c - Z * .10f, X, Y, .225f, WR - .012f, 0, tau, ty, 56);
   s.torus(c + Z * .10f, X, Y, WR - .018f, .018f, ty, 56, 6); s.torus(c - Z * .10f, X, Y, WR - .018f, .018f, ty, 56, 6);
   for (int g = -1; g <= 1; g++) s.torus(c + Z * (.045f * g), X, Y, WR + .001f, .006f, Ink(lin(0x050506), TYRE), 56, 4);
   // rim
   Ink rm(lin(0xb9bec4), RIM);
   s.ring(c + o * .055f, X, Y, .205f, .228f, 0, tau, .17f, rm, 48);
   float a0 = -ang;
   for (int k = 0; k < 5; k++) { float a = a0 + k * tau / 5; V d = X * cosf(a) + Y * sinf(a), tg = X * -sinf(a) + Y * cosf(a);
     s.block(c + o * .09f + d * .13f, d * .08f, tg * .028f, Z * .018f, rm); }
   s.tube(c + o * .07f, c + o * .11f, .06f, .055f, Ink(lin(0x8a8f95), HUB), 24);
   s.tube(c + o * .02f, c + o * .035f, .17f, .17f, Ink(lin(0x5a5e64), DISC), 40);
   s.box(c + o * .04f + V(-.12f, .09f, 0) * (xw > 0 ? -1.f : 1.f), V(.08f, .12f, .05f), Ink(lin(0x3a3d42), STEEL));
 }
 // ear-clipping triangulation of a simple polygon (x,y)
 static vector<std::array<int, 3>> earclip(const vector<std::pair<float, float>> &P) {
   vector<int> idx(P.size()); for (size_t i = 0; i < P.size(); i++) idx[i] = i;
   float A = 0; for (size_t i = 0; i < P.size(); i++) { auto a = P[i], b = P[(i + 1) % P.size()]; A += a.first * b.second - b.first * a.second; }
   if (A < 0) std::reverse(idx.begin(), idx.end());
   vector<std::array<int, 3>> out; int guard = 0;
   auto crs = [&](int a, int b, int c) { return (P[b].first - P[a].first) * (P[c].second - P[a].second) - (P[b].second - P[a].second) * (P[c].first - P[a].first); };
   while (idx.size() > 3 && guard++ < 100000) {
     bool cut = false; int n = idx.size();
     for (int i = 0; i < n; i++) { int a = idx[(i + n - 1) % n], b = idx[i], c = idx[(i + 1) % n];
       if (crs(a, b, c) <= 1e-7f) continue;
       bool inside = false;
       for (int j : idx) { if (j == a || j == b || j == c) continue; if (crs(a, b, j) >= 0 && crs(b, c, j) >= 0 && crs(c, a, j) >= 0) { inside = true; break; } }
       if (inside) continue;
       out.push_back({a, b, c}); idx.erase(idx.begin() + i); cut = true; break; }
     if (!cut) break;
   }
   if (idx.size() == 3) out.push_back({idx[0], idx[1], idx[2]});
   return out;
 }
 static float zhalf(float y) { return y < 1.0f ? .92f : mix(.92f, .70f, sat((y - 1.0f) / .45f)); }
 void body() {
   auto &g = ghost;
   vector<std::pair<float, float>> K = {{2.30f, .30f}, {2.34f, .56f}, {2.24f, .80f}, {1.95f, .88f}, {1.05f, 1.03f}, {.80f, 1.16f}, {.35f, 1.43f}, {-.10f, 1.47f},
                                        {-.85f, 1.41f}, {-1.45f, 1.16f}, {-1.95f, 1.05f}, {-2.25f, .97f}, {-2.36f, .76f}, {-2.32f, .30f}};
   vector<std::pair<float, float>> P;
   // smooth upper outline by chaikin
   vector<std::pair<float, float>> U = K;
   for (int it = 0; it < 3; it++) { vector<std::pair<float, float>> N; N.push_back(U[0]);
     for (size_t i = 0; i + 1 < U.size(); i++) { auto a = U[i], b = U[i + 1]; N.push_back({.75f * a.first + .25f * b.first, .75f * a.second + .25f * b.second}); N.push_back({.25f * a.first + .75f * b.first, .25f * a.second + .75f * b.second}); }
     N.push_back(U.back()); U = N; }
   P = U;
   // bottom edge with wheel arches (rear -> front)
   auto arch = [&](float cx) { for (int k = 0; k <= 16; k++) { float a = pi - pi * k / 16; P.push_back({cx + .42f * cosf(a), .32f + .42f * sinf(a)}); } };
   P.push_back({-1.95f, .30f}); arch(AXR); P.push_back({-1.0f, .24f}); P.push_back({1.0f, .24f}); arch(AXF); P.push_back({1.95f, .30f});
   auto tri = earclip(P);
   Ink gb(V(0), GBODY);
   for (int sd = -1; sd <= 1; sd += 2) for (auto &tr : tri) {
     V a(P[tr[0]].first, P[tr[0]].second, sd * zhalf(P[tr[0]].second)), b(P[tr[1]].first, P[tr[1]].second, sd * zhalf(P[tr[1]].second)), c(P[tr[2]].first, P[tr[2]].second, sd * zhalf(P[tr[2]].second));
     g.tri(a, b, c, gb); }
   int n = P.size();
   for (int i = 0; i < n; i++) { auto a = P[i], b = P[(i + 1) % n];
     V a0(a.first, a.second, zhalf(a.second)), a1(a.first, a.second, -zhalf(a.second)), b0(b.first, b.second, zhalf(b.second)), b1(b.first, b.second, -zhalf(b.second));
     // rounded shoulder: pull the strip slightly inward at the middle
     g.quad(a0, b0, b1, a1, gb); }
   Ink e(V(1), GEDGE);
   for (int sd = -1; sd <= 1; sd += 2) {
     for (int i = 0; i < n; i++) { auto a = P[i], b = P[(i + 1) % n]; if (a.second < .27f && b.second < .27f) continue;
       g.rod(V(a.first, a.second, sd * (zhalf(a.second) + .004f)), V(b.first, b.second, sd * (zhalf(b.second) + .004f)), .0065f, e, 5, false); }
     g.rod(V(-1.62f, 1.03f, sd * .925f), V(1.02f, 1.03f, sd * .925f), .006f, e, 5, false);            // belt line
     g.rod(V(.95f, .30f, sd * .925f), V(.95f, 1.02f, sd * .925f), .004f, e, 5, false);                // door seams
     g.rod(V(-.25f, .26f, sd * .925f), V(-.25f, 1.02f, sd * .925f), .004f, e, 5, false);
     g.rod(V(-1.25f, .78f, sd * .925f), V(-1.25f, 1.02f, sd * .925f), .004f, e, 5, false);
     g.box(V(2.22f, .74f, sd * .66f), V(.10f, .05f, .34f), Ink(V(1), GLIGHT));
     g.box(V(-2.31f, .86f, sd * .62f), V(.08f, .05f, .30f), Ink(V(1), GTAIL));
   }
   g.box(V(-2.33f, .86f, 0), V(.04f, .015f, .95f), Ink(V(1), GTAIL));
 }
 void interior() {
   float iv = 1 - win(t, 7.0f, 56.4f, .9f); if (iv < .02f) return;
   auto &s = live; Ink fb(lin(0x1a1b1e), FABRIC);
   auto Y_ = [&](V p) { return V(p.x, .30f + (p.y - .30f) * iv, p.z); };
   auto bx = [&](V c, V d, Ink k) { s.box(Y_(c), V(d.x, d.y * iv, d.z), k); };
   for (int sd = -1; sd <= 1; sd += 2) {
     bx({.15f, .44f, sd * .38f}, {.50f, .12f, .46f}, fb);
     s.beam(Y_({-.12f, .48f, sd * .38f}), Y_({-.22f, 1.05f, sd * .38f}), .44f, .10f, fb, Z);
     bx({-.24f, 1.12f, sd * .38f}, {.08f, .12f, .24f}, fb);
   }
   bx({-.42f, .42f, 0}, {.48f, .12f, 1.30f}, fb);
   s.beam(Y_({-.70f, .46f, 0}), Y_({-.80f, 1.0f, 0}), 1.30f, .10f, fb, Z);
   bx({1.05f, .82f, 0}, {.40f, .16f, 1.60f}, Ink(lin(0x15161a), DASH));
   V sw = Y_({.72f, .95f, .38f}); V ax = unit(V(1, .55f, 0));
   s.torus(sw, Z, unit(cross(ax, Z)) * -1.f, .17f * iv, .018f, Ink(lin(0x101113), DASH), 36, 6);
   s.rod(sw, sw + ax * .28f * iv, .025f, Ink(lin(0x101113), DASH), 10);
 }
 void flow(const vector<V> &P, int n, float speed, float dir, float r, int mat, float amt, float phaseMod = -1) {
   if (amt <= .01f) return;
   float L = plen(P);
   for (int i = 0; i < n; i++) {
     float u = fract(i / float(n) + dir * t * speed / L + 10.f);
     float rr = r * amt * (.75f + .25f * sinf(i * 1.7f));
     if (phaseMod >= 0) rr *= .45f + .55f * fabsf(sinf(field * 1.f - phaseMod - u * 3.f));
     live.ball(along(P, u), V(rr), Ink(V(1), mat), 8, 5);
   }
 }
 void build() {
   auto &s = live;
   s.box({0, -.25f, 0}, {60, .5f, 60}, Ink(lin(0x1c1e22), FLOOR));
   body(); interior();
   for (int sd = -1; sd <= 1; sd += 2) { wheel(AXF, sd); wheel(AXR, sd); }
   // front axle / suspension hint
   s.rod({AXF, WR, -.70f}, {AXF, WR, .70f}, .022f, Ink(lin(0x5a5e64), STEEL), 12);
   // ---- battery pack ----
   {
     Ink tr(lin(0x3a3e44), TRAY);
     float cx = (PX0 + PX1) * .5f, lx = PX1 - PX0;
     s.box({cx, PY0 + .01f, 0}, {lx + .06f, .02f, 2 * PZ + .06f}, tr);
     s.box({cx, (PY0 + PY1) * .5f, PZ + .025f}, {lx + .06f, PY1 - PY0, .02f}, tr);
     s.box({cx, (PY0 + PY1) * .5f, -PZ - .025f}, {lx + .06f, PY1 - PY0, .02f}, tr);
     s.box({PX0 - .025f, (PY0 + PY1) * .5f, 0}, {.02f, PY1 - PY0, 2 * PZ + .06f}, tr);
     s.box({PX1 + .025f, (PY0 + PY1) * .5f, 0}, {.02f, PY1 - PY0, 2 * PZ + .06f}, tr);
     s.box({PX0 - .055f, .23f, .35f}, {.05f, .07f, .30f}, Ink(lin(0x2a2c30), TRAY)); // HV junction box
     for (int mx = 0; mx < 5; mx++) for (int mz = 0; mz < 2; mz++) {
       float x0 = PX0 + .03f + mx * .345f, z0 = (mz ? .02f : -PZ + .02f); float mxl = .32f, mzl = PZ - .04f;
       Ink md(lin(0x24384f), MODULE);
       s.box({x0 + mxl * .5f, PY0 + .025f, z0 + mzl * .5f}, {mxl, .03f, mzl}, md);
       s.box({x0 + .005f, PY0 + .07f, z0 + mzl * .5f}, {.01f, .10f, mzl}, md);
       s.box({x0 + mxl - .005f, PY0 + .07f, z0 + mzl * .5f}, {.01f, .10f, mzl}, md);
       for (int cxk = 0; cxk < 6; cxk++) for (int czk = 0; czk < 11; czk++) {
         float x = x0 + .035f + cxk * .05f, z = z0 + .03f + czk * .054f;
         s.rod({x, PY0 + .04f, z}, {x, PY0 + .135f, z}, .021f, Ink(lin(0x1f6b8a), CELL), 10, false);
         s.rod({x, PY0 + .135f, z}, {x, PY0 + .142f, z}, .016f, Ink(V(x, z, 0), CELLTOP), 8, true);
       }
       for (int czk = 0; czk < 11; czk++) { float z = z0 + .03f + czk * .054f; s.box({x0 + mxl * .5f, PY0 + .146f, z}, {mxl - .03f, .004f, .012f}, Ink(lin(0xb87333), BUSBAR)); }
     }
   }
   // ---- HV cables ----
   Ink hv(lin(0xff6a10), CABLE);
   for (float z : {.30f, .40f}) { auto P = cDC(z); s.spline(P[0], bez(P[0], P[0], P[0], P[0], 0) + (P[8] - P[0]) * 1.5f, P[16] + (P[16] - P[24]) * 0, P[24], .018f, hv, 20, 8); }
   for (int k = 0; k < 3; k++) { auto P = cPh(k); s.wire(20, 8, [&](float u) { return along(P, u); }, .014f, hv); }
   // ---- inverter ----
   {
     Ink ib(lin(0x4a4f56), INVBOX);
     s.box(INV, {.40f, .03f, .36f}, ib);
     s.box(INV + V(0, .07f, -.175f), {.40f, .14f, .01f}, ib);
     s.box(INV + V(-.195f, .05f, 0), {.01f, .10f, .36f}, ib); s.box(INV + V(.195f, .05f, 0), {.01f, .10f, .36f}, ib);
     s.box(INV + V(0, .018f, 0), {.36f, .006f, .32f}, Ink(lin(0x1e4d2b), INVBOX)); // control board
     for (int k = 0; k < 3; k++) for (int r = 0; r < 2; r++) s.box(INV + V(-.11f + .11f * k, .035f, -.06f + .12f * r), {.08f, .025f, .07f}, Ink(V(k, r, 0), IGBT));
     s.tube(INV + V(.13f, .02f, .10f), INV + V(.13f, .12f, .10f), .035f, .035f, Ink(lin(0x2b2d31), CAP), 18);
     s.tube(INV + V(.13f, .02f, -.02f), INV + V(.13f, .12f, -.02f), .035f, .035f, Ink(lin(0x2b2d31), CAP), 18);
     for (int k = 0; k < 3; k++) s.box(INV + V(-.11f + .11f * k, .052f, 0), {.02f, .006f, .30f}, Ink(lin(0xb87333), BUSBAR));
   }
   // ---- motor ----
   {
     V M = {MX, MY, 0};
     Ink hs(lin(0x8d9299), HOUSING);
     s.tube(M + Z * .0f, M + Z * .345f, .178f, .178f, hs, 48, false);
     s.arc(M + Z * .0f, X, Y, .0f, .178f, 0, tau, hs, 48);
     for (int k = 0; k < 6; k++) s.torus(M + Z * (.04f + .055f * k), X, Y, .18f, .006f, hs, 48, 5);
     s.ring(M + Z * .18f, X, Y, .125f, .165f, 0, tau, .30f, Ink(lin(0x5d636b), STATOR), 48);
     for (int k = 0; k < 6; k++) {
       float a = k * tau / 6; V d = X * cosf(a) + Y * sinf(a), tg = X * -sinf(a) + Y * cosf(a);
       s.block(M + Z * .18f + d * .105f, d * .022f, tg * .016f, Z * .15f, Ink(lin(0x5d636b), STATOR));
       s.block(M + Z * .18f + d * .085f, d * .006f, tg * .030f, Z * .15f, Ink(lin(0x5d636b), STATOR));
       s.block(M + Z * .18f + d * .107f, d * .016f, tg * .030f, Z * .158f, Ink(lin(0xc06a2c), COPPER + k));
     }
     // rotor (2-pole permanent magnet) + shaft
     float r0 = rotor;
     s.ring(M + Z * .18f, X, Y, .022f, .070f, r0 - pi * .5f, r0 + pi * .5f, .28f, Ink(lin(0xc23a30), MAGN), 24);
     s.ring(M + Z * .18f, X, Y, .022f, .070f, r0 + pi * .5f, r0 + pi * 1.5f, .28f, Ink(lin(0x2f5fc0), MAGS), 24);
     for (int k = 0; k < 8; k++) { float a = r0 + k * tau / 8; s.rod(M + Z * .041f + (X * cosf(a) + Y * sinf(a)) * .05f, M + Z * .041f + (X * cosf(a) + Y * sinf(a)) * .05f + Z * .002f, .004f, Ink(lin(0x8a8f95), ROTOR), 6); }
     s.rod(M - Z * .16f, M + Z * .37f, .022f, Ink(lin(0xa0a5aa), SHAFT), 16);
     if (fieldVis > .01f) {
       V d = X * cosf(field) + Y * sinf(field), tg = X * -sinf(field) + Y * cosf(field); V c = M + Z * .356f;
       float a = fieldVis;
       s.block(c - d * .01f, d * .055f, tg * .006f * a, Z * .002f, Ink(V(1), FIELD));
       s.tri(c + d * .045f + tg * .02f * a, c + d * .075f, c + d * .045f - tg * .02f * a, Ink(V(1), FIELD));
       s.tri(c + d * .045f - tg * .02f * a, c + d * .075f, c + d * .045f + tg * .02f * a, Ink(V(1), FIELD));
     }
   }
   // ---- reduction gears (9:1 in two 3:1 stages) + half shafts ----
   {
     Ink gk(lin(0xb8bcc0), GEAR), gk2(lin(0x9ca1a6), GEAR);
     gearXY({MX, MY, -.02f}, .055f, 8, .05f, rotor, gk);
     gearXY({IX1, MY, -.02f}, .165f, 24, .05f, 3 * ang + pi / 24, gk2);
     gearXY({IX1, MY, -.10f}, .07f, 10, .06f, 3 * ang, gk);
     gearXY({FX, MY, -.10f}, .21f, 30, .06f, -ang + pi / 30, gk2);
     s.rod({IX1, MY, -.16f}, {IX1, MY, .03f}, .018f, Ink(lin(0xa0a5aa), SHAFT), 12);
     s.rod({FX, MY, -TRK + .1f}, {FX, MY, TRK - .1f}, .024f, Ink(lin(0xa0a5aa), SHAFT), 14);
     for (int sd = -1; sd <= 1; sd += 2) { s.ball({FX, MY, sd * .30f}, V(.045f), Ink(lin(0x222326), STEEL), 14, 8); s.ball({FX, MY, sd * .62f}, V(.045f), Ink(lin(0x222326), STEEL), 14, 8); }
   }
   // ---- onboard charger, port, charge-side cables ----
   {
     Ink ob(lin(0x5a6068), OBCM);
     s.box(OBCC, {.28f, .10f, .26f}, ob);
     for (int k = 0; k < 7; k++) s.box(OBCC + V(-.12f + .04f * k, .055f, 0), {.008f, .02f, .24f}, ob);
     s.tube(PORT - Z * .05f, PORT + Z * .005f, .055f, .055f, Ink(lin(0x1a1b1e), PORTM), 24);
     s.wire(24, 8, [&](float u) { return along(cPortObc(), u); }, .013f, hv);
     s.wire(24, 8, [&](float u) { return along(cObcPack(), u); }, .015f, hv);
     s.wire(24, 8, [&](float u) { return along(cPortPack(), u); }, .019f, hv);
   }
   // ---- chargers (generic, no branding) ----
   if (acPost > .01f) {
     float S = acPost; V b = {-3.90f, 0, 1.25f};
     s.rod(b, b + V(0, .80f * S, 0), .05f, Ink(lin(0x3a3d42), POST), 14);
     s.box(b + V(0, .95f * S, 0), V(.30f, .36f, .14f).x * V(0) + V(.14f, .36f, .30f) * S, Ink(lin(0xe6e8ea), POST));
     s.box(b + V(.152f * S, 1.02f * S, 0), V(.01f, .02f, .10f) * S, Ink(V(1), LED));
   }
   if (dcPost > .01f) {
     float S = dcPost; V b = {-4.05f, 0, 1.35f};
     s.box(b + V(0, .85f * S, 0), V(.56f, 1.70f, .42f) * S, Ink(lin(0x30343a), POST));
     s.box(b + V(.282f * S, 1.35f * S, 0), V(.01f, .26f, .30f) * S, Ink(V(.5f), SCREEN));
     s.box(b + V(.282f * S, 1.62f * S, 0), V(.012f, .03f, .34f) * S, Ink(V(2), LED));
   }
   if (cableOn > .01f) {
     auto P = cExt(); float thick = fDC > .01f || t > 50.8f ? .030f : .022f;
     int nn = max(2, int(40 * cableOn));
     s.wire(nn, 8, [&](float u) { return along(P, u * cableOn); }, thick, Ink(lin(0x15161a), PLUG));
     if (cableOn > .98f) { s.box(PORT + V(0, -.02f, .07f), {.09f, .12f, .10f}, Ink(lin(0x222327), PLUG)); }
   }
   // ---- energy flow ----
   float fd = sat(fDrive), fr = sat(fRegen);
   flow(pDC, 34, .55f, 1, .016f, PDC, fd); flow(pDCn, 16, .55f, 1, .012f, PDC, fd * .7f);
   for (int k = 0; k < 3; k++) flow(pPh[k], 12, .45f, 1, .015f, PU + k, fd, k * tau / 3);
   flow(pMechA, 26, .50f, 1, .016f, PPOW, fd * win(t, 1.0f, 999, .5f)); flow(pMechB, 26, .50f, 1, .016f, PPOW, fd);
   flow(pDC, 34, .55f, -1, .016f, PREGEN, fr);
   for (int k = 0; k < 3; k++) flow(pPh[k], 12, .45f, -1, .015f, PREGEN, fr, k * tau / 3);
   flow(pMechA, 26, .50f, -1, .016f, PREGEN, fr); flow(pMechB, 26, .50f, -1, .016f, PREGEN, fr);
   flow(pExt, 30, .45f, 1, .020f, PAC, fAC, 0); flow(pPortObc, 10, .35f, 1, .015f, PAC, fAC, 0); flow(pObcPack, 22, .40f, 1, .016f, PDC, fAC);
   flow(pExt, 40, 1.1f, 1, .026f, PDC, fDC); flow(pPortPack, 30, 1.0f, 1, .022f, PDC, fDC);
 }
 // ---------- lighting (from the engine film) ----------
 V sky(V ray) const {
   float y = ray.y; V c = mix(lin(0x1d1f24), lin(0x060709), sat(y * 2.0f + .2f));
   auto blob = [&](V d, float w, V col) { float k = dot(ray, unit(d)); return col * expf(-(1 - k) / w); };
   c += blob({-.9f, .25f, -1}, .0015f, V(1.0f, .62f, .30f) * .10f) + blob({.7f, .32f, -1}, .003f, V(.55f, .75f, 1.0f) * .12f) + blob({-.3f, .1f, -1}, .04f, V(.25f, .28f, .35f) * .25f);
   return c;
 }
 V env(V R, float rough) const {
   float w = .012f + rough * rough * .9f, nrm = powf(.012f / w, .55f);
   V c = sky(R) * .6f;
   auto lobe = [&](V d, float sharp) { return expf(-(1 - dot(R, d)) / (w * sharp)); };
   c += V(1.0f, .96f, .9f) * 6.0f * lobe(keyDir, 1.6f) * nrm;
   c += V(.85f, .92f, 1.0f) * 4.0f * lobe(rimR, .35f) * nrm;
   c += V(1.0f, .9f, .8f) * 2.0f * lobe(rimL, .5f) * nrm;
   c += V(.9f, .95f, 1.0f) * .8f * lobe(Y, 4.f) * powf(.012f / w, .3f);
   if (R.y < 0) c = mix(c, lin(0x1a1c20) * .25f, sat(-R.y * 6));
   return c;
 }
 struct Mat { V albedo; float rough = .5f, metal = 0, f0 = .04f, wrap = 0, trans = 0; };
 V glow(V p) const { // energy light spill near the drive unit / inverter
   float k = sat(fDrive) * .25f + fRegen * .25f; if (k <= .01f) return O;
   float d2 = len2(p - (INV + V(0, .05f, 0)));
   return (fRegen > .5f ? V(.3f, 1.f, .5f) : V(1.f, .7f, .25f)) * (k / (1 + d2 * 40));
 }
 V shade(const Pixel &p, const Mat &m) const {
   V n = p.n, v = -p.ray; float nv = max(1e-3f, dot(n, v));
   float ao = sq(max(.2f, 1 - p.ao * .65f));
   float ndl = dot(n, keyDir);
   float diffK = sat((ndl + m.wrap) / (1 + m.wrap)) * p.l;
   V F0 = mix(V(m.f0), m.albedo, m.metal);
   float a = max(.06f, m.rough * m.rough); V hv = unit(keyDir + v); float nh = sat(dot(n, hv)), nl = sat(ndl);
   float d = a * a / (pi * sq(nh * nh * (a * a - 1) + 1)); float k = a * .5f; float G = nl / (nl * (1 - k) + k) * nv / (nv * (1 - k) + k);
   V Fh = F0 + (V(1) - F0) * powf(1 - sat(dot(hv, v)), 5);
   V specK = Fh * min(40.f, d * G / (4 * nv * max(nl, 1e-3f))) * nl * p.l * 2.2f;
   V Fv = F0 + (V(max(1 - m.rough, F0.x)) - F0) * powf(1 - nv, 5);
   V R = reflect(p.ray, n);
   V kd = m.albedo * (1 - m.metal);
   V amb = mix(lin(0x2a2c30) * .35f, V(.20f, .22f, .26f), .5f + .5f * n.y) * ao;
   V fill = V(.55f, .62f, .75f) * .35f * sat(dot(n, fillDir));
   V rimc = V(.9f, .95f, 1.0f) * 1.2f * sat(dot(n, rimR)) + V(1, .85f, .7f) * .5f * sat(dot(n, rimL));
   V gl = glow(p.p);
   V col = kd * (V(1, .96f, .9f) * 3.0f * diffK + amb + fill * ao + rimc * .25f * ao + gl);
   col += m.albedo * m.metal * gl * .6f;
   col += specK + Fv * env(R, m.rough) * (.25f + .75f * ao);
   return col;
 }
 V accent(int m) const { return m == GEAR || m == SHAFT ? V(1, .75f, .3f) : V(.4f, .8f, 1.f); }
 V surface(const Pixel &p, const Raster &r) const {
   (void)r; V c = p.ink.color, q = p.p; int m = p.ink.mat;
   float rim = .65f + .45f * p.nv;
   if (m == PDC) return V(2.6f, 1.7f, .35f) * rim;
   if (m == PU) return V(2.6f, .7f, .45f) * rim;
   if (m == PV) return V(.6f, 2.4f, .8f) * rim;
   if (m == PW) return V(.5f, 1.1f, 2.8f) * rim;
   if (m == PREGEN) return V(.35f, 2.5f, .9f) * rim;
   if (m == PAC) return V(.45f, 1.5f, 2.8f) * rim;
   if (m == PPOW) return V(1.7f, 1.05f, .22f) * rim;
   if (m == FIELD) return V(.8f, 1.6f, 3.2f) * (.8f + .4f * p.nv) * fieldVis;
   if (m == LED) return (acPost > dcPost ? V(.3f, 1.6f, .7f) : V(.4f, 1.4f, 2.6f)) * c.x * (1.3f + .5f * sinf(t * 5));
   if (m == SCREEN) { float bars = sat(fract(q.y * 18) * 3 - 1.5f) * (q.y < 1.42f ? 1.f : 0.f); return V(.05f, .12f, .2f) + V(.25f, .9f, .5f) * bars * .4f * (fract(q.x * 3 + .5f) < soc ? 1.f : .2f); }
   if (m == FLOOR) {
     float dist = ang * WR;
     float nn = .85f + .15f * fb((q.x + dist) * 1.3f, q.z * 1.3f) + .05f * noise((q.x + dist) * 20, q.z * 20);
     Mat fm{lin(0x24272c) * nn, .32f, 0, .04f};
     V col = shade(p, fm);
     float r2 = sq(q.x) * .03f + sq(q.z) * .05f; col *= expf(-r2 * 1.3f) * 1.1f + .04f;
     float shadowBlob = expf(-(sq(q.x / 2.3f) * 2.2f + sq(q.z / .95f) * 2.2f)); col *= 1 - .45f * shadowBlob * shadowBlob;
     return col;
   }
   V col; Mat M;
   if (m == CELLTOP) {
     M = {lin(0xd8dce0), .3f, .9f, .04f}; col = shade(p, M);
     float xf = (c.x - PX0) / (PX1 - PX0);
     float charge = (fAC + fDC + fRegen) > .02f ? sat((soc - xf * .9f - .02f) * 25) : 0.f;
     float pulse = sat(fDrive) * (.5f + .5f * sinf(t * 6 - xf * 9 - c.y * 5));
     col += V(.3f, 1.5f, .6f) * charge * .9f * max(fAC + fDC, fRegen) + V(1.6f, 1.0f, .25f) * pulse * .25f;
   }
   else if (m == IGBT) {
     M = {lin(0x2b2d31), .4f, .2f, .04f}; col = shade(p, M);
     int k = int(c.x + .5f), hi = int(c.y + .5f);
     float sgn = sinf(field - k * tau / 3);
     float on = (hi ? sgn > 0 : sgn < 0) ? 1.f : 0.f;
     float act = max(sat(fDrive), fRegen) * win(t, 9.0f, 46.0f, .8f) + sat(fDrive) * ease(56.0f, 57.0f, t);
     V cc = fRegen > .5f ? V(.3f, 2.2f, .8f) : (k == 0 ? V(2.6f, .7f, .45f) : k == 1 ? V(.6f, 2.4f, .8f) : V(.5f, 1.1f, 2.8f));
     col += cc * on * act * .55f;
   }
   else if (m >= COPPER && m < COPPER + 6) {
     int k = m - COPPER; float a = k * tau / 6;
     float stripes = .85f + .15f * sinf((len(V(q.x - MX, q.y - MY, 0))) * 900.f);
     M = {c * stripes, .32f, .95f, .04f}; col = shade(p, M);
     float cs = cosf(a - field); float act = max(fieldVis, .35f * sat(fDrive + fRegen));
     V pol = cs > 0 ? V(.35f, .75f, 2.6f) : V(2.6f, .55f, .35f);
     col += pol * (cs * cs) * act * .65f;
   }
   else if (m == MAGN || m == MAGS) { M = {c, .35f, .3f, .05f}; col = shade(p, M); col += c * .25f * fieldVis; }
   else if (m == CELL) { M = {c * (.9f + .1f * noise(q.y * 90, q.x * 40)), .28f, 0, .05f}; col = shade(p, M); }
   else if (m == MODULE) { M = {c, .4f, .3f, .04f}; col = shade(p, M); }
   else if (m == BUSBAR) { M = {c, .3f, .95f, .04f}; col = shade(p, M); }
   else if (m == TRAY || m == INVBOX || m == HOUSING || m == OBCM) { M = {c * (.9f + .1f * noise(q.x * 50 + q.z * 30, q.y * 50)), .42f, .75f, .04f}; col = shade(p, M); }
   else if (m == CABLE) { M = {c, .45f, 0, .05f}; col = shade(p, M); col += V(.05f, .015f, 0); }
   else if (m == STATOR) { float lam = .85f + .15f * sinf(q.z * 700.f); M = {c * lam, .36f, .85f, .04f}; col = shade(p, M); }
   else if (m == GEAR || m == SHAFT || m == STEEL || m == HUB || m == ROTOR) { M = {c, .30f, .9f, .04f}; col = shade(p, M); }
   else if (m == RIM) { M = {c, .22f, .95f, .04f}; col = shade(p, M); }
   else if (m == DISC) { float br = .85f + .15f * sinf(len(V(q.x - (q.x > 0 ? AXF : AXR), q.y - WR, 0)) * 600.f); M = {c * br, .35f, .9f, .04f}; col = shade(p, M); }
   else if (m == TYRE) { M = {c, .78f, 0, .035f}; col = shade(p, M); }
   else if (m == FABRIC || m == DASH || m == PLUG || m == PORTM || m == CAP) { M = {c, .7f, 0, .04f}; col = shade(p, M); }
   else if (m == POST) { M = {c, .35f, .1f, .05f}; col = shade(p, M); }
   else { M = {c, .5f}; col = shade(p, M); }
   float h = (m >= 0 && m < NMAT) ? hl[m] : 0;
   if (h > 0) { float pulse = .75f + .25f * sinf(t * 7); col += accent(m) * (.10f * h * pulse) + accent(m) * .10f * h * q4(1 - p.nv); }
   return col;
 }
 V layer(V val, const Pixel &p, float behind, int mat) const {
   (void)behind; (void)mat; int m = p.ink.mat; V q = p.p;
   if (m == GLIGHT) return mix(val, V(2.4f, 2.5f, 2.7f), .85f * (reveal > .5f ? powf(bodyVis, 8.f) : 1.f));
   if (m == GTAIL) return mix(val, V(2.6f, .25f, .18f), .85f * (reveal > .5f ? powf(bodyVis, 8.f) : 1.f));
   // opaque paint (hook) -> ghost glass
   bool window = q.y > 1.04f && q.x > -1.75f && q.x < 1.15f;
   bool shield = q.y > .95f && ((q.x > .80f && q.x < 1.15f) || (q.x < -1.9f && q.y > 1.0f));
   V opaque;
   { Pixel a = p; a.l = 1; Mat M;
     if (m == GEDGE) M = {lin(0x2b3440), .3f, .6f, .04f};
     else if (window || shield) M = {lin(0x07080a), .05f, 0, .05f};
     else M = {lin(0x2e3846) * (.95f + .05f * noise(q.x * 30, q.y * 30)), .22f, .55f, .05f};
     opaque = shade(a, M);
     if (!(window || shield)) { float F = .04f + .96f * powf(1 - p.nv, 5); opaque += env(reflect(p.ray, p.n), .05f) * F * .9f; } }
   float rim = 1 - p.nv; V R = reflect(p.ray, p.n); float F = .03f + .97f * powf(rim, 5);
   V e = env(R, .08f);
   V tint = window ? V(.80f, .84f, .88f) : V(.92f, .95f, .99f);
   V glass = val * tint * (1 - F) + e * F * .9f + V(.5f, .7f, 1) * (.06f * sq(rim));
   if (m == GEDGE) glass = mix(val, V(.55f, .78f, 1.0f) * .7f, .6f);
   glass = mix(val, glass, bodyVis);
   return mix(opaque, glass, reveal);
 }
 // ---------- render (from the engine film; OpenMP over rows) ----------
 void render() {
   int S = SS;
   Raster main(w * S, h * S), thin(0, 0);
   main.spans = spans; main.draw(live, cam, sun);
   bool layers = !ghost.tris.empty();
   if (layers) { thin = Raster(w * S, h * S); Sun s2 = sun; s2.resolution = 0; thin.draw(ghost, cam, s2); }
   Frame film(w, h); vector<float> depth(w * h, 1e4f);
   vector<float> floorW(w * h, 0.f); vector<V> floorP(w * h);
   int NS = S * S;
#pragma omp parallel for schedule(dynamic, 2)
   for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
     V c = O; float nearest = 1e4f; float fw = 0; V fp = O;
     int done[64] = {0};
     for (int a = 0; a < NS; a++) {
       if (done[a]) continue;
       int ja = (y * S + a / S) * main.w + x * S + a % S;
       int face = main.ids[ja], veil = layers ? thin.ids[ja] : -1;
       if (veil >= 0 && thin.z[ja] <= main.z[ja]) veil = -1;
       int count = 0; float tx = 0, ty = 0, d = 0, e = 0; int j0 = ja;
       for (int b = a; b < NS; b++) {
         if (done[b]) continue;
         int k = (y * S + b / S) * main.w + x * S + b % S;
         int fv = layers ? ((thin.ids[k] >= 0 && thin.z[k] > main.z[k]) ? thin.ids[k] : -1) : -1;
         if (main.ids[k] != face || fv != veil) continue;
         done[b] = 1; count++; tx += x * S + b % S; ty += y * S + b / S; d += main.z[k]; if (veil >= 0) e += thin.z[k];
       }
       tx /= count; ty /= count;
       V v = cam.b.z + (cam.b.x * (tx + .5f - .5f * main.w) + cam.b.y * (.5f * main.h - .5f - ty)) / main.focal, ray = unit(v);
       V val; float z = face >= 0 ? count / d : 1e4f;
       if (face < 0) val = sky(ray);
       else {
         auto &f = live.tris[face]; V p = cam.b.p + v * z;
         V n = f.smooth ? unit(main.normal[j0]) : f.n; if (dot(n, ray) > 0) n = -n;
         float nd = dot(n, sun.dir), l = nd > -.08f ? shadow(p, n, main) : 0;
         Pixel px = {p, n, ray, f.ink, z, -dot(n, ray), nd, l, main.contact(j0, z, width), j0, int(tx), int(ty)};
         val = surface(px, main);
         if (f.ink.mat == FLOOR && veil < 0) { fw += count; fp += p * count; }
       }
       if (veil >= 0) {
         auto &f = ghost.tris[veil]; float D = count / e; V p = cam.b.p + v * D;
         V n = f.smooth ? unit(thin.normal[j0]) : f.n; if (dot(n, ray) > 0) n = -n;
         Pixel px = {p, n, ray, f.ink, D, -dot(n, ray), dot(n, sun.dir), 1, thin.contact(j0, D, width), j0, int(tx), int(ty)};
         val = layer(val, px, z - D, face >= 0 ? live.tris[face].ink.mat : -1);
         z = min(z, D);
       }
       nearest = min(nearest, z); c += val * count;
     }
     film.pix[y * w + x] = c * (1.f / NS); depth[y * w + x] = nearest;
     if (fw > 0) { floorW[y * w + x] = fw / NS; floorP[y * w + x] = fp / fw; }
   }
   {
     vector<V> src = film.pix;
#pragma omp parallel for schedule(dynamic, 8)
     for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
       int i = y * w + x; float fw = floorW[i]; if (fw <= 0) continue;
       V p = floorP[i]; V ray = unit(p - cam.b.p); V R = reflect(ray, Y);
       float F = .04f + .96f * powf(1 - sat(-ray.y), 5); F = min(.30f, F * 1.4f);
       V acc = O; float wsum = 0; float s = .02f;
       for (int k = 0; k < 40; k++) {
         s *= 1.12f; s += .01f; V qq = p + R * s; if (qq.y > 3.0f) break;
         V sc = cam.screen(qq, w, h); if (sc.z <= .2f || sc.x < 0 || sc.y < 0 || sc.x >= w - 1 || sc.y >= h - 1) break;
         int j = int(sc.y) * w + int(sc.x); float dz = sc.z - depth[j];
         if (dz > 0 && dz < .25f + s * .08f && floorW[j] < .5f) {
           float blur = 1.5f + s * 7.f; V cc = O; int nb = 0;
           for (int oy = -1; oy <= 1; oy++) for (int ox = -1; ox <= 1; ox++) { cc += src[clamp(int(sc.y + oy * blur), 0, h - 1) * w + clamp(int(sc.x + ox * blur), 0, w - 1)]; nb++; }
           float fade = expf(-s * 1.1f) * .8f; acc = cc / nb * fade; wsum = 1; break;
         }
       }
       if (wsum > 0) film.pix[i] += acc * F * fw;
     }
   }
   print(film, depth);
 }
 void print(Frame &film, const vector<float> &z) {
   int W = film.w, H = film.h; const Stock &st = stock;
   if (st.aperture > 0) {
     vector<V> src = film.pix;
     V disk[22]; for (int j = 0; j < 22; j++) disk[j] = xy(j * 2.399963f) * sqrtf((j + .45f) / 22);
#pragma omp parallel for schedule(dynamic, 8)
     for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
       int i = x + y * W; float d = z[i]; float r = min(W * .018f, max(0.f, fabsf(d - st.focus) - st.hold) / max(d, .1f) * st.aperture * W / 1024);
       if (r < .5f) continue;
       V val = src[i]; float wt = 1;
       for (V q : disk) { int j = clamp(y + int(roundf(q.y * r)), 0, H - 1) * W + clamp(x + int(roundf(q.x * r)), 0, W - 1);
         if (z[j] + .25f * st.hold < d && fabsf(z[j] - st.focus) < fabsf(d - st.focus) * .65f) continue;
         float a = 1 + 2 * max(0.f, lum(src[j]) - 1.f); val += src[j] * a; wt += a; }
       film.pix[i] = mix(src[i], val / wt, ease(.5f, 1.75f, r));
     }
   }
   film.halo(st.diffusion, st.threshold, .018f); film.halo(st.diffusion * .6f, st.threshold, .005f);
   vector<unsigned char> line(W * 3);
   for (int y = 0; y < H; y++) {
     for (int x = 0; x < W; x++) {
       int i = x + W * y; float vx = (x + .5f) / W - .5f, vy = (y + .5f) / H - .5f;
       V v = film.pix[i] * st.exposure * (1 - st.vignette * (vx * vx + vy * vy) * 2.4f);
       auto aces = [](float a) { a *= .9f; return sat((a * (2.51f * a + .03f)) / (a * (2.43f * a + .59f) + .14f)); };
       V c = V(aces(v.x), aces(v.y), aces(v.z));
       c = V(powf(c.x, 1 / 2.2f), powf(c.y, 1 / 2.2f), powf(c.z, 1 / 2.2f));
       float g = (randf(i * 3 + int(t * 30) * 7919) - .5f) * st.grain * 2;
       c = saturate(c + V(g));
       V o = c * 255.f + .5f; line[3 * x] = o.x; line[3 * x + 1] = o.y; line[3 * x + 2] = o.z;
     }
     fwrite(line.data(), 1, line.size(), stdout);
   }
 }
};

int main(int argc, char **argv) {
 if (argc < 5) return 1;
 int w = atoi(argv[1]), h = atoi(argv[2]), first = atoi(argv[3]), count = atoi(argv[4]);
 bool anchors = argc > 5 && std::string(argv[5]) == "anchors";
 if (getenv("SS")) SS = clamp(atoi(getenv("SS")), 1, 8);
 { const char *tp = getenv("DRIVE"); FILE *fp = fopen(tp ? tp : "drive.txt", "r");
   if (fp) { float a, s; while (fscanf(fp, "%f %f", &a, &s) == 2) { DANG.push_back(a); DSPD.push_back(s); } fclose(fp); } else fprintf(stderr, "drive.txt missing\n"); }
 for (int i = first; i < first + count; i++) { EV e(w, h, i, anchors); fflush(stdout); }
}
