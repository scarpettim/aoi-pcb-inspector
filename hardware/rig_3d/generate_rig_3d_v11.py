#!/usr/bin/env python3
"""
Generatore parametrico 3D v11 — DEFINITIVO (Smart-Compact, 0 colla a mezz'aria, 0 penisole fragili)
5 file .STL 100% piatti, 0 supporti, 0 filettature + Anteprima 3D interattiva.

Migliorie chiave v11 (rispetto a v10):
1. SEDE SOLIDA A TERRA PER FORCELLA TCST1103 (ZERO colla a caldo a mezz'aria!):
   - Fondo pieno solido a Z = 1.6 mm (8 layer di PLA) con culla su misura da 6.7 mm lungo Y
     (TCST1103 largo 6.3 mm: entra dall'alto a misura precisa senza muoversi) e fermo anteriore
     da 1.2 mm sul fondo per bloccarla lungo X (i 4 pin escono puliti verso +X).
   - Gap reale 3.1 mm della TCST1103 a Z_globale = [6.0, 9.1] mm (asse ottico a Z = 7.55 mm).
2. ALETTA RIALZATA AD INCASTRO SU SLITTA (100% ZERO SUPPORTI!):
   - Parete destra slitta da 3.5 mm con asola orizzontale passante 10.4 x 2.05 mm (ponte corto
     da 10.4 mm, zero supporti!) a Z_local = [3.1, 5.15] mm (vasca interna 70x71 mm 100% pulita).
   - Aletta piana (9.5 x 10.0 x 1.8 mm + 1 di scorta) stampata PIATTA sul piatto 05: si incastra
     di 3.5 mm nella slitta e sporge di 6.0 mm a Z_globale = [6.7, 8.5] mm (centrata al 0.05 mm
     nel fascio IR a 7.55 mm, con +0.7 mm sotto e +0.6 mm sopra!).
3. ELIMINATO IL BUCO DI ALLEGGERIMENTO NELL'ALA SINISTRA (ZERO PENISOLE FRAGILI!):
   - Tutta la fascia sinistra X = [0..46 mm] torna 100% PIENA (+2.5 g di PLA appena), e i binari
     orizzontali si fermano a X = 46 mm (corsa di scarico 52.3 mm, lingua centrale lunga solo 50 mm
     e larga 39 mm -> rigidissima!).
4. Confermate tutte le ottimizzazioni v10: PCB 60x60 mm (24 pz nel rack 12+12), orientamento Case
   270° da STL reali, FOV 90° corretto, 2 fori centrali M3 PP-UM2 (63.5 mm), ~-33% PLA rispetto a v9.

Dipendenze: solo numpy.
Uso:        python3 generate_rig_3d_v11.py
"""

import argparse
import json
import math
import struct
import webbrowser
from pathlib import Path

import numpy as np

# ==============================================================================
# 1. PARAMETRI PRINCIPALI v11 DEFINITIVO (IN MILLIMETRI)
# ==============================================================================
OUT_DIR = Path(__file__).resolve().parent / "stl"

# --- Ottica OV7675 & Gabbietta Cults3D (misure esatte da Case-top.stl / Case-bottom.stl) ---
TARGET_WORKING_DIST = 130.0   # Distanza validata nei test QVGA 320x240 (mm)
CASE_L              = 84.0    # Lato lungo Case Cults3D (orientato lungo Y)
CASE_W              = 54.0    # Lato corto Case Cults3D (orientato lungo X)
CASE_H              = 26.0    # Altezza totale Case assemblato (22 bottom + 4 top)
CASE_TOL            = 1.0     # Gioco sede gabbietta (0.5 mm per lato)
CASE_LENS_OFFSET_Z  = 1.0     # Lente incassata ~1.0 mm dietro la faccia esterna di Case-top
CASE_LENS_SHIFT_X   = -0.5    # Shift da Case-top.stl ruotato 270°
CASE_LENS_SHIFT_Y   = 26.0

# --- Slitta compatta su misura per PCB 60x60 mm (+ cartoncino nero 250-300 g/m²) ---
PCB_SIZE         = 60.0       # Confermato da 01_STAMPA_CARTONCINO_PCB_60x60mm.pdf (24 pz)
SLED_W           = 76.0       # Interno 70.0 x 71.0 mm (10 mm gioco dita, tilt fino a ±10.5°!)
SLED_L           = 76.0
SLED_FLOOR_H     = 3.0        # Lamatura 1.5 + fondo 1.5 mm
CARTON_THICK     = 0.35       # Cartoncino nero opaco 250-300 g/m²
SLED_LIP_H       = 3.0        # Totale slitta 6.0 mm (2.65 mm netti sopra cartoncino)
SLED_WALL_T      = 2.5        # Pareti sx, fronte, retro
SLED_WALL_R_T    = 3.5        # Parete destra ispessita per incastro robusto dell'aletta IR!
CLEARANCE        = 0.6

# Aletta IR rialzata ad incastro (stampata piatta sul piatto 05 -> 0 supporti!)
FIN_EXT          = 6.0        # Sporgenza fuori dalla slitta (taglia l'asse ottico TCST1103 di +1.7 mm)
FIN_INSERT       = SLED_WALL_R_T  # 3.5 mm di impegno pieno dentro la parete destra
FIN_THICK        = 1.8        # Spessore aletta (entra nel gap da 3.1 mm con +0.7/+0.6 mm di luce!)
FIN_W_Y          = 10.0       # Larghezza aletta lungo Y
FIN_Y_CENTER_LOC = 67.0       # Centro aletta in coordinate locali slitta -> Y_glob = 133.6 mm!
FIN_Z0_LOC       = 3.2        # Z_glob = 3.5 + 3.2 = 6.7 mm (sopra torretta inf. 6.0 mm!)
FIN_Z1_LOC       = FIN_Z0_LOC + FIN_THICK  # 5.0 mm -> Z_glob = 8.5 mm (sotto torretta sup. 9.1 mm!)
FIN_SLOT_H       = 2.05       # Altezza asola sulla slitta (Z_loc = 3.1 .. 5.15 mm)
FIN_SLOT_W       = 10.4       # Larghezza asola sulla slitta (ponte 10.4 mm -> 0 supporti!)

# --- Pioli a fungo allungati (anti-sollevamento) & Binari passanti ---
PIN_D           = 4.0
PIN_HOLE_D      = 4.25
PIN_HEAD_D      = 7.0
PIN_HEAD_H      = 1.4
PIN_HEAD_HOLE_D = 7.5
PIN_CBORE_D     = 1.5
PIN_PROTRUDE    = 6.0         # Attraversa base 3.5 mm + 2.5 mm extra (7.5 mm luce da terra)
PIN_Y1_LOCAL    = 16.0
PIN_Y2_LOCAL    = 60.0        # Interasse 44 mm
GROOVE_W        = 4.8
H_GROOVE_X0     = 46.0        # Accorciato a 46 mm: 52.3 mm corsa scarico, lingua centrale 50 mm (rigidissima!)

# --- Base sagomata a L compatta (3.5 mm, ala sx 100% piena!) & 5 Piedini ---
BASE_FLOOR_H    = 3.5
FOOT_H          = 10.0
FOOT_D          = 11.0
FOOT_PEG_D      = 6.0
FOOT_HOLE_D     = 6.35
L_CUT_X         = 52.0
L_CUT_Y         = 58.0

WALL_T          = 5.0
WALL_H          = 7.0
DISCHARGE_X     = 60.0
ENTRY_Y         = 66.0

# --- Fori standard (zero filetti: viti M3 + dadi esagonali) ---
LED_HOLE_D      = 5.2
M3_HOLE_D       = 3.4
PERF_HOLE_D     = 3.4

# --- Quote derivate ---
TRACK_W         = SLED_W + CLEARANCE                # 76.6 mm
TRACK_L         = SLED_L + CLEARANCE                # 76.6 mm
X_CHAN_L        = DISCHARGE_X                       # 60.0 mm
X_CHAN_R        = X_CHAN_L + TRACK_W                # 136.6 mm
X_CENTER        = (X_CHAN_L + X_CHAN_R) / 2.0       # 98.3 mm (asse ottico X)

X_WALL_R_IN     = X_CHAN_R + 8.0                    # 144.6 mm
X_WALL_R_OUT    = X_WALL_R_IN + WALL_T              # 149.6 mm
BASE_W          = 176.0

Y_STOP          = ENTRY_Y + TRACK_L                 # 142.6 mm
Y_CENTER        = (ENTRY_Y + Y_STOP) / 2.0          # 104.3 mm (asse ottico Y)
BASE_L          = Y_STOP + WALL_T                   # 147.6 mm

Y_SLED_STOP_REAR = Y_STOP - SLED_L                  # 66.6 mm
Y_PIN1_STOP      = Y_SLED_STOP_REAR + PIN_Y1_LOCAL  # 82.6 mm
Y_PIN2_STOP      = Y_SLED_STOP_REAR + PIN_Y2_LOCAL  # 126.6 mm

# Culla SOLIDA su misura per Vishay TCST1103 (6.3 mm largo -> culla 6.7 mm, fondo pieno Z=1.6 mm!)
FORK_Y_CENTER   = Y_SLED_STOP_REAR + FIN_Y_CENTER_LOC  # 133.6 mm (coincide col centro aletta!)
FORK_CRADLE_W   = 6.7                                  # 6.3 mm TCST1103 + 0.2 mm gioco/lato
FORK_Y0         = round(FORK_Y_CENTER - FORK_CRADLE_W / 2.0, 2)  # 130.25 mm
FORK_Y1         = round(FORK_Y_CENTER + FORK_CRADLE_W / 2.0, 2)  # 136.95 mm
FORK_FLOOR_Z    = 1.6                                  # Fondo solido 1.6 mm (0 colla a mezz'aria!)
FORK_X_FRONT    = 138.0                                # Punte torrette TCST1103 (fermo 1.2 mm a X=136.8..137.8)

# Rack verticale porta-PCB nel corridoio destro (2 slot da 7.5 x 64.0 mm -> 12+12 = 24 PCB 60x60!)
RACK_Y0, RACK_Y1       = 18.0, 82.0
RACK_S1_X0, RACK_S1_X1 = 153.6, 161.1
RACK_S2_X0, RACK_S2_X1 = 164.5, 172.0

# Colonna verticale snella (9 x 30 mm) + Flange alte (24 mm) + Incavo 2.0 mm nella base
COL_X0, COL_X1  = 157.0, 166.0
COL_Y0, COL_Y1  = 89.3, 119.3
COL_BOLT_Y1     = 96.3
COL_BOLT_Y2     = 112.3
FLANGE_H        = 24.0
FLANGE_Z1       = BASE_FLOOR_H + FLANGE_H           # 27.5 mm
BASE_BOLT_Z     = BASE_FLOOR_H + 15.5               # 19.0 mm
FLANGE_T        = 4.5

# Quote Z globali
ARM_THICK       = 5.0
ARM_RIM_H       = 4.0
Z_PCB_SURFACE   = BASE_FLOOR_H + SLED_FLOOR_H + CARTON_THICK     # 6.85 mm
Z_LENS_TARGET   = Z_PCB_SURFACE + TARGET_WORKING_DIST            # 136.85 mm
Z_ARM_TOP       = Z_LENS_TARGET - CASE_LENS_OFFSET_Z             # 135.85 mm
Z_ARM_BOT       = Z_ARM_TOP - ARM_THICK                          # 130.85 mm
COL_TOP_Z       = Z_ARM_TOP + 12.0                               # 147.85 mm

# FOV ESATTO OV7675 CORRETTO DI 90° (160 px lungo X, 120 px lungo Y)
FOV_X_MM        = round(TARGET_WORKING_DIST * (1.60 / 1.75), 1)  # 118.9 mm
FOV_Y_MM        = round(TARGET_WORKING_DIST * (1.20 / 1.75), 1)  # 89.1 mm

# Millefori PP-UM2 tagliata a meta' (28.0 x 73.5 mm) con 2 fori centrali M3 (interasse 63.5 mm)
PERF_W, PERF_H  = 28.0, 73.5
PERF_Z0         = 31.0
PERF_Z1         = PERF_Z0 + PERF_H                  # 104.5 mm
PERF_HZ1        = 36.0
PERF_HZ2        = 99.5

# Centro scatola Cults3D sul braccio (270°: lente ESATTAMENTE su X_CENTER=98.3, Y_CENTER=104.3!)
CASE_CX         = X_CENTER - CASE_LENS_SHIFT_X      # 98.8 mm
CASE_CY         = Y_CENTER - CASE_LENS_SHIFT_Y      # 78.3 mm
CASE_IX0        = CASE_CX - (CASE_W + CASE_TOL) / 2.0
CASE_IX1        = CASE_CX + (CASE_W + CASE_TOL) / 2.0
CASE_IY0        = CASE_CY - (CASE_L + CASE_TOL) / 2.0
CASE_IY1        = CASE_CY + (CASE_L + CASE_TOL) / 2.0
ARM_RIM_T       = 4.0
CASE_OX0        = CASE_IX0 - ARM_RIM_T
CASE_OX1        = CASE_IX1 + ARM_RIM_T

GROVE_X         = CASE_CX + (48.0 - 27.0)           # 119.8 mm
GROVE_D11_Y     = CASE_CY - (27.0 - 42.0)           # 93.3 mm
GROVE_A67_Y     = CASE_CY - (11.7 - 42.0)           # 108.6 mm
USB_X           = CASE_CX + (54.0 - 27.0)           # 125.8 mm
USB_Y           = CASE_CY - (57.0 - 42.0)           # 63.3 mm

LED_G_X         = 156.2
LED_R_X         = 169.4

FEET_XY = [
    (9.0,           L_CUT_Y + 9.0),
    (9.0,           BASE_L - 9.0),
    (L_CUT_X + 9.0, 9.0),
    (BASE_W - 9.0,  9.0),
    (BASE_W - 9.0,  BASE_L - 9.0),
]


# ==============================================================================
# 2. MOTORE MESH 3D WATERTIGHT (SOLO NUMPY -> STL BINARIO, ZERO ARTIFATTI)
# ==============================================================================
def _rect_angles(u0, v0, u1, v1, cu, cv, segs=32):
    base = list(np.linspace(0.0, 2.0 * math.pi, segs, endpoint=False))
    corners = [
        math.atan2(v0 - cv, u0 - cu) % (2.0 * math.pi),
        math.atan2(v0 - cv, u1 - cu) % (2.0 * math.pi),
        math.atan2(v1 - cv, u1 - cu) % (2.0 * math.pi),
        math.atan2(v1 - cv, u0 - cu) % (2.0 * math.pi),
    ]
    pts = sorted(base + corners)
    dedup = [pts[0]]
    for a in pts[1:]:
        if a - dedup[-1] > 1e-4:
            dedup.append(a)
    if (2.0 * math.pi - dedup[-1]) + dedup[0] <= 1e-4:
        dedup.pop()
    return dedup


class MeshBuilder:
    def __init__(self):
        self.tris = []

    def add_tri(self, p0, p1, p2):
        self.tris.append((p0, p1, p2))

    def add_quad(self, p0, p1, p2, p3):
        self.tris.append((p0, p1, p2))
        self.tris.append((p0, p2, p3))

    def add_box(self, x0, y0, z0, x1, y1, z1):
        if x1 <= x0 + 1e-6 or y1 <= y0 + 1e-6 or z1 <= z0 + 1e-6:
            return
        v000 = (x0, y0, z0); v100 = (x1, y0, z0)
        v110 = (x1, y1, z0); v010 = (x0, y1, z0)
        v001 = (x0, y0, z1); v101 = (x1, y0, z1)
        v111 = (x1, y1, z1); v011 = (x0, y1, z1)
        self.add_quad(v000, v010, v110, v100)
        self.add_quad(v001, v101, v111, v011)
        self.add_quad(v000, v100, v101, v001)
        self.add_quad(v110, v010, v011, v111)
        self.add_quad(v010, v000, v001, v011)
        self.add_quad(v100, v110, v111, v101)

    def add_cylinder_z(self, cx, cy, r, z0, z1, segs=32):
        angles = np.linspace(0, 2 * math.pi, segs, endpoint=False)
        bot = [(cx + r * math.cos(a), cy + r * math.sin(a), z0) for a in angles]
        top = [(cx + r * math.cos(a), cy + r * math.sin(a), z1) for a in angles]
        c_bot, c_top = (cx, cy, z0), (cx, cy, z1)
        for i in range(segs):
            j = (i + 1) % segs
            self.add_quad(bot[i], bot[j], top[j], top[i])
            self.add_tri(c_bot, bot[j], bot[i])
            self.add_tri(c_top, top[i], top[j])

    def add_rect_with_hole_z(self, x0, y0, x1, y1, cx, cy, r, z0, z1, segs=32):
        angles = _rect_angles(x0, y0, x1, y1, cx, cy, segs)
        in_bot = [(cx + r * math.cos(a), cy + r * math.sin(a), z0) for a in angles]
        in_top = [(cx + r * math.cos(a), cy + r * math.sin(a), z1) for a in angles]
        out_bot, out_top = [], []
        for a in angles:
            dx, dy = math.cos(a), math.sin(a)
            ts = []
            if dx > 1e-9:  ts.append((x1 - cx) / dx)
            if dx < -1e-9: ts.append((x0 - cx) / dx)
            if dy > 1e-9:  ts.append((y1 - cy) / dy)
            if dy < -1e-9: ts.append((y0 - cy) / dy)
            t = min(v for v in ts if v > 0)
            px, py = cx + t * dx, cy + t * dy
            out_bot.append((px, py, z0))
            out_top.append((px, py, z1))
        n = len(angles)
        for i in range(n):
            j = (i + 1) % n
            self.add_quad(in_top[i], out_top[i], out_top[j], in_top[j])
            self.add_quad(out_bot[i], in_bot[i], in_bot[j], out_bot[j])
            self.add_quad(out_bot[i], out_bot[j], out_top[j], out_top[i])
            self.add_quad(in_bot[j], in_bot[i], in_top[i], in_top[j])

    def add_rect_with_hole_y(self, x0, z0, x1, z1, cx, cz, r, y0, y1, segs=32):
        angles = _rect_angles(x0, z0, x1, z1, cx, cz, segs)
        in_f = [(cx + r * math.cos(a), y0, cz + r * math.sin(a)) for a in angles]
        in_b = [(cx + r * math.cos(a), y1, cz + r * math.sin(a)) for a in angles]
        out_f, out_b = [], []
        for a in angles:
            dx, dz = math.cos(a), math.sin(a)
            ts = []
            if dx > 1e-9:  ts.append((x1 - cx) / dx)
            if dx < -1e-9: ts.append((x0 - cx) / dx)
            if dz > 1e-9:  ts.append((z1 - cz) / dz)
            if dz < -1e-9: ts.append((z0 - cz) / dz)
            t = min(v for v in ts if v > 0)
            px, pz = cx + t * dx, cz + t * dz
            out_f.append((px, y0, pz))
            out_b.append((px, y1, pz))
        n = len(angles)
        for i in range(n):
            j = (i + 1) % n
            self.add_quad(in_f[i], out_f[i], out_f[j], in_f[j])
            self.add_quad(out_b[i], in_b[i], in_b[j], out_b[j])
            self.add_quad(out_f[i], out_b[i], out_b[j], out_f[j])
            self.add_quad(in_f[i], in_f[j], in_b[j], in_b[i])

    def add_rect_with_hole_x(self, y0, z0, y1, z1, cy, cz, r, x0, x1, segs=32):
        angles = _rect_angles(y0, z0, y1, z1, cy, cz, segs)
        in_l = [(x0, cy + r * math.cos(a), cz + r * math.sin(a)) for a in angles]
        in_r = [(x1, cy + r * math.cos(a), cz + r * math.sin(a)) for a in angles]
        out_l, out_r = [], []
        for a in angles:
            dy, dz = math.cos(a), math.sin(a)
            ts = []
            if dy > 1e-9:  ts.append((y1 - cy) / dy)
            if dy < -1e-9: ts.append((y0 - cy) / dy)
            if dz > 1e-9:  ts.append((z1 - cz) / dz)
            if dz < -1e-9: ts.append((z0 - cz) / dz)
            t = min(v for v in ts if v > 0)
            py, pz = cy + t * dy, cz + t * dz
            out_l.append((x0, py, pz))
            out_r.append((x1, py, pz))
        n = len(angles)
        for i in range(n):
            j = (i + 1) % n
            self.add_quad(in_r[i], out_r[i], out_r[j], in_r[j])
            self.add_quad(out_l[i], in_l[i], in_l[j], out_l[j])
            self.add_quad(out_l[i], out_l[j], out_r[j], out_r[i])
            self.add_quad(in_l[j], in_l[i], in_r[i], in_r[j])

    def add_strip_y_with_holes_z(self, x0, x1, y0, y1, z0, z1, holes):
        holes = sorted(holes, key=lambda h: h[3])
        cur_y = y0
        for (cx, cy, r, hy0, hy1) in holes:
            if hy0 > cur_y:
                self.add_box(x0, cur_y, z0, x1, hy0, z1)
            self.add_rect_with_hole_z(x0, hy0, x1, hy1, cx, cy, r, z0, z1)
            cur_y = hy1
        if cur_y < y1:
            self.add_box(x0, cur_y, z0, x1, y1, z1)

    def to_numpy(self) -> np.ndarray:
        return np.asarray(self.tris, dtype=np.float32)

    def bounds(self):
        arr = self.to_numpy().reshape(-1, 3)
        mn, mx = arr.min(axis=0), arr.max(axis=0)
        return mn, mx, mx - mn

    def volume_cm3(self) -> float:
        arr = self.to_numpy().astype(np.float64)
        v0, v1, v2 = arr[:, 0], arr[:, 1], arr[:, 2]
        return abs(float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))))) / 6000.0

    def save_stl(self, path: Path, zero_z: bool = False) -> None:
        arr = self.to_numpy().copy()
        if zero_z:
            arr[:, :, 2] -= arr[:, :, 2].min()
        n = len(arr)
        v0, v1, v2 = arr[:, 0], arr[:, 1], arr[:, 2]
        normals = np.cross(v1 - v0, v2 - v0)
        norms = np.linalg.norm(normals, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        normals /= norms

        header = f"AOI PCB Rig v11 - {path.name}".encode("ascii")[:80].ljust(80, b" ")
        with open(path, "wb") as f:
            f.write(header)
            f.write(struct.pack("<I", n))
            for i in range(n):
                f.write(struct.pack(
                    "<12fH",
                    normals[i, 0], normals[i, 1], normals[i, 2],
                    v0[i, 0], v0[i, 1], v0[i, 2],
                    v1[i, 0], v1[i, 1], v1[i, 2],
                    v2[i, 0], v2[i, 1], v2[i, 2],
                    0
                ))


# ==============================================================================
# 3. COSTRUZIONE DEI 5 PEZZI PIATTI v11 (0 SUPPORTI, 0 FILETTI, 0 ZONE FRAGILI)
# ==============================================================================
def build_base() -> MeshBuilder:
    """01_base_L_compact.stl: Ala sx 100% piena e rigida, culla solida TCST1103 (Z=1.6), 2 slot PCB."""
    m = MeshBuilder()
    f_r = FOOT_HOLE_D / 2.0
    led_r = LED_HOLE_D / 2.0
    gw = GROOVE_W / 2.0
    gx0, gx1 = X_CENTER - gw, X_CENTER + gw
    gy1_0, gy1_1 = Y_PIN1_STOP - gw, Y_PIN1_STOP + gw
    gy2_0, gy2_1 = Y_PIN2_STOP - gw, Y_PIN2_STOP + gw

    # Fascia 1 (X = 0..16, Y >= L_CUT_Y): 2 fori piedini ala scarico
    m.add_strip_y_with_holes_z(0.0, 16.0, L_CUT_Y, BASE_L, 0.0, BASE_FLOOR_H, [
        (9.0, L_CUT_Y + 9.0, f_r, L_CUT_Y + 3.0, L_CUT_Y + 15.0),
        (9.0, BASE_L - 9.0,  f_r, BASE_L - 15.0, BASE_L - 3.0),
    ])

    # Fascia 2A (X = 16..H_GROOVE_X0=46, Y >= L_CUT_Y): 100% PIENA! Ancoraggio granitico per i binari!
    m.add_box(16.0, L_CUT_Y, 0.0, H_GROOVE_X0, BASE_L, BASE_FLOOR_H)

    # Fascia 2B (X = H_GROOVE_X0..L_CUT_X=52): inizio solchi orizzontali
    m.add_box(H_GROOVE_X0, L_CUT_Y, 0.0, L_CUT_X, gy1_0, BASE_FLOOR_H)
    m.add_box(H_GROOVE_X0, gy1_1,   0.0, L_CUT_X, gy2_0, BASE_FLOOR_H)
    m.add_box(H_GROOVE_X0, gy2_1,   0.0, L_CUT_X, BASE_L, BASE_FLOOR_H)

    # Fascia 3 (X = L_CUT_X..70): piedino fronte-sx (61, 9) + solchi H1/H2
    m.add_strip_y_with_holes_z(L_CUT_X, 70.0, 0.0, gy1_0, 0.0, BASE_FLOOR_H, [
        (L_CUT_X + 9.0, 9.0, f_r, 3.0, 15.0),
    ])
    m.add_box(L_CUT_X, gy1_1, 0.0, 70.0, gy2_0, BASE_FLOOR_H)
    m.add_box(L_CUT_X, gy2_1, 0.0, 70.0, BASE_L, BASE_FLOOR_H)

    # Fascia 4 (X = 70..136.8): solco verticale passante + raccordo H1/H2
    xs = [70.0, gx0, gx1, 136.8]
    ys = [0.0, 16.0, gy1_0, gy1_1, gy2_0, gy2_1, BASE_L]
    for ix in range(len(xs) - 1):
        xa, xb = xs[ix], xs[ix + 1]
        xm = 0.5 * (xa + xb)
        for iy in range(len(ys) - 1):
            ya, yb = ys[iy], ys[iy + 1]
            ym = 0.5 * (ya + yb)
            in_vert = (gx0 <= xm <= gx1) and (16.0 <= ym <= gy2_1)
            in_h1   = (xm <= gx1) and (gy1_0 <= ym <= gy1_1)
            in_h2   = (xm <= gx1) and (gy2_0 <= ym <= gy2_1)
            if not (in_vert or in_h1 or in_h2):
                m.add_box(xa, ya, 0.0, xb, yb, BASE_FLOOR_H)

    # Fascia 5 (X = 136.8..X_WALL_R_OUT=149.6): CULLA SOLIDA SU MISURA PER TCST1103 (0 colla a mezz'aria!)
    # - Fondo pieno Z = 0..1.6 mm sotto tutta la forcella (100% piatta sul piatto di stampa!)
    # - Pareti laterali in Y a 130.25 e 136.95 (culla 6.7 mm precisa sul corpo da 6.3 mm!)
    # - Piccolo gradino di battuta anteriore (X=136.8..137.8, Z=1.6..2.8 mm) così non scivola verso la slitta!
    m.add_box(136.8, 0.0,     0.0, X_WALL_R_OUT, FORK_Y0, BASE_FLOOR_H)
    m.add_box(136.8, FORK_Y0, 0.0, X_WALL_R_OUT, FORK_Y1, FORK_FLOOR_Z)
    m.add_box(136.8, FORK_Y0, FORK_FLOOR_Z, 137.8, FORK_Y1, 2.8)  # Battuta anteriore bassa (< 3.5 mm!)
    m.add_box(136.8, FORK_Y1, 0.0, X_WALL_R_OUT, BASE_L,  BASE_FLOOR_H)

    # --- ZONA DESTRA (X = 149.6..176.0): 2 Slot PCB 60x60 + Incavo Colonna + 2 Piedini ---
    pk_x0, pk_x1 = COL_X0 - 0.3, COL_X1 + 0.3
    pk_y0, pk_y1 = COL_Y0 - 0.3, COL_Y1 + 0.3
    pk_z = 1.5

    m.add_box(X_WALL_R_OUT, 0.0, 0.0, 159.0, RACK_Y0, BASE_FLOOR_H)
    m.add_strip_y_with_holes_z(159.0, BASE_W, 0.0, RACK_Y0, 0.0, BASE_FLOOR_H, [
        (BASE_W - 9.0, 9.0, f_r, 3.0, 15.0),
    ])
    m.add_box(X_WALL_R_OUT, RACK_Y0, 0.0, RACK_S1_X0, RACK_Y1, BASE_FLOOR_H)
    m.add_box(RACK_S1_X1,   RACK_Y0, 0.0, RACK_S2_X0, RACK_Y1, BASE_FLOOR_H)
    m.add_box(RACK_S2_X1,   RACK_Y0, 0.0, BASE_W,     RACK_Y1, BASE_FLOOR_H)

    m.add_box(X_WALL_R_OUT, RACK_Y1, 0.0, BASE_W, pk_y0, BASE_FLOOR_H)
    m.add_box(X_WALL_R_OUT, pk_y0, 0.0, pk_x0,  pk_y1, BASE_FLOOR_H)
    m.add_box(pk_x0,        pk_y0, 0.0, pk_x1,  pk_y1, pk_z)
    m.add_box(pk_x1,        pk_y0, 0.0, BASE_W, pk_y1, BASE_FLOOR_H)
    m.add_box(X_WALL_R_OUT, pk_y1, 0.0, 159.0, BASE_L, BASE_FLOOR_H)
    m.add_strip_y_with_holes_z(159.0, BASE_W, pk_y1, BASE_L, 0.0, BASE_FLOOR_H, [
        (BASE_W - 9.0, BASE_L - 9.0, f_r, BASE_L - 15.0, BASE_L - 3.0),
    ])

    # Bordo esterno "L grande" (5.0 x 7.0 mm) — la parete destra abbraccia stretta la TCST1103!
    m.add_box(16.0, Y_STOP, BASE_FLOOR_H, X_WALL_R_OUT, BASE_L, BASE_FLOOR_H + WALL_H)
    m.add_box(X_WALL_R_IN, 0.0,     BASE_FLOOR_H, X_WALL_R_OUT, FORK_Y0, BASE_FLOOR_H + WALL_H)
    m.add_box(X_WALL_R_IN, FORK_Y1, BASE_FLOOR_H, X_WALL_R_OUT, Y_STOP,  BASE_FLOOR_H + WALL_H)

    # Flange ALTE fissaggio colonna (Z = 3.5..27.5 mm, fori M3 a Z = 19.0 mm)
    for (fx0, fx1) in [(COL_X0 - 0.3 - FLANGE_T, COL_X0 - 0.3), (COL_X1 + 0.3, COL_X1 + 0.3 + FLANGE_T)]:
        m.add_rect_with_hole_x(COL_Y0,   BASE_FLOOR_H, Y_CENTER, FLANGE_Z1, COL_BOLT_Y1, BASE_BOLT_Z, M3_HOLE_D / 2.0, fx0, fx1)
        m.add_rect_with_hole_x(Y_CENTER, BASE_FLOOR_H, COL_Y1,   FLANGE_Z1, COL_BOLT_Y2, BASE_BOLT_Z, M3_HOLE_D / 2.0, fx0, fx1)

    # Frontalino porta-LED 5 mm diffusi (solido 3.5 mm, fori Ø 5.2 mm)
    led_mid = 0.5 * (X_WALL_R_OUT + BASE_W)
    m.add_rect_with_hole_y(X_WALL_R_OUT, BASE_FLOOR_H, led_mid, 18.0, LED_G_X, 11.0, led_r, 0.0, 3.5)
    m.add_rect_with_hole_y(led_mid,      BASE_FLOOR_H, BASE_W,  18.0, LED_R_X, 11.0, led_r, 0.0, 3.5)

    return m


def build_sled() -> MeshBuilder:
    """02_slitta_telaio.stl: 76x76 mm (interno 70x71 pulito), asola passante destra per aletta IR rialzata."""
    m = MeshBuilder()
    cx = SLED_W / 2.0
    frame_w = 7.5
    spine_hw = 6.0
    z_step = SLED_FLOOR_H - PIN_CBORE_D  # 1.5 mm

    m.add_box(0.0,              0.0,              0.0, frame_w,          SLED_L,          SLED_FLOOR_H)
    m.add_box(SLED_W - frame_w, 0.0,              0.0, SLED_W,           SLED_L,          SLED_FLOOR_H)
    m.add_box(frame_w,          0.0,              0.0, SLED_W - frame_w, frame_w,         SLED_FLOOR_H)
    m.add_box(frame_w,          SLED_L - frame_w, 0.0, SLED_W - frame_w, SLED_L,          SLED_FLOOR_H)

    sx0, sx1 = cx - spine_hw, cx + spine_hw
    m.add_strip_y_with_holes_z(sx0, sx1, frame_w, SLED_L - frame_w, 0.0, z_step, [
        (cx, PIN_Y1_LOCAL, PIN_HOLE_D / 2.0, PIN_Y1_LOCAL - 5.0, PIN_Y1_LOCAL + 5.0),
        (cx, PIN_Y2_LOCAL, PIN_HOLE_D / 2.0, PIN_Y2_LOCAL - 5.0, PIN_Y2_LOCAL + 5.0),
    ])
    m.add_strip_y_with_holes_z(sx0, sx1, frame_w, SLED_L - frame_w, z_step, SLED_FLOOR_H, [
        (cx, PIN_Y1_LOCAL, PIN_HEAD_HOLE_D / 2.0, PIN_Y1_LOCAL - 5.0, PIN_Y1_LOCAL + 5.0),
        (cx, PIN_Y2_LOCAL, PIN_HEAD_HOLE_D / 2.0, PIN_Y2_LOCAL - 5.0, PIN_Y2_LOCAL + 5.0),
    ])

    z_top = SLED_FLOOR_H + SLED_LIP_H  # 6.0 mm
    # Pareti fronte (-Y), retro (+Y) e sinistra (-X)
    m.add_box(0.0, 0.0,                  SLED_FLOOR_H, SLED_W,      SLED_WALL_T, z_top)
    m.add_box(0.0, SLED_L - SLED_WALL_T, SLED_FLOOR_H, SLED_W,      SLED_L,      z_top)
    m.add_box(0.0, SLED_WALL_T,          SLED_FLOOR_H, SLED_WALL_T, SLED_L - SLED_WALL_T, z_top)

    # Parete destra (+X, spessa 3.5 mm) con ASOLA ORIZZONTALE PASSANTE per l'aletta IR rialzata!
    # Ponte di soli 10.4 mm (si stampa senza supporti su qualsiasi FDM!)
    rx0 = SLED_W - SLED_WALL_R_T  # 72.5 mm
    sy0 = FIN_Y_CENTER_LOC - FIN_SLOT_W / 2.0  # 61.8 mm
    sy1 = FIN_Y_CENTER_LOC + FIN_SLOT_W / 2.0  # 72.2 mm
    sz0 = FIN_Z0_LOC - 0.1                     # 3.10 mm
    sz1 = sz0 + FIN_SLOT_H                     # 5.15 mm

    m.add_box(rx0, SLED_WALL_T, SLED_FLOOR_H, SLED_W, sy0,                  z_top)
    m.add_box(rx0, sy1,         SLED_FLOOR_H, SLED_W, SLED_L - SLED_WALL_T, z_top)
    m.add_box(rx0, sy0,         SLED_FLOOR_H, SLED_W, sy1,                  sz0)
    m.add_box(rx0, sy0,         sz1,          SLED_W, sy1,                  z_top)

    # Doppia linguetta piana compatta con gradino unghia
    m.add_box(cx - 14.0, -15.0, 0.0, cx + 14.0, 0.0, 2.2)
    m.add_box(cx - 14.0, -15.0, 2.2, cx + 14.0, -12.0, 3.8)
    m.add_box(-15.0, 46.0, 0.0, 0.0, 70.0, 2.2)
    m.add_box(-15.0, 46.0, 2.2, -12.0, 70.0, 3.8)

    return m


def build_column() -> MeshBuilder:
    """03_colonna_verticale.stl: Snella 9x30 mm, 2 fori M3 centrali (63.5 mm) + traliccio cavi."""
    m = MeshBuilder()
    z_bot = 1.7
    r_m3 = M3_HOLE_D / 2.0
    r_pf = PERF_HOLE_D / 2.0
    rail_y = 6.5

    m.add_rect_with_hole_x(COL_Y0,   z_bot, Y_CENTER, FLANGE_Z1, COL_BOLT_Y1, BASE_BOLT_Z, r_m3, COL_X0, COL_X1)
    m.add_rect_with_hole_x(Y_CENTER, z_bot, COL_Y1,   FLANGE_Z1, COL_BOLT_Y2, BASE_BOLT_Z, r_m3, COL_X0, COL_X1)

    m.add_box(COL_X0, COL_Y0, FLANGE_Z1, COL_X1, COL_Y1, PERF_HZ1 - 4.0)
    m.add_rect_with_hole_x(COL_Y0, PERF_HZ1 - 4.0, COL_Y1, PERF_HZ1 + 4.0, Y_CENTER, PERF_HZ1, r_pf, COL_X0, COL_X1)
    m.add_box(COL_X0, COL_Y0,          PERF_HZ1 + 4.0, COL_X1, COL_Y0 + rail_y, PERF_HZ2 - 4.0)
    m.add_box(COL_X0, COL_Y1 - rail_y, PERF_HZ1 + 4.0, COL_X1, COL_Y1,          PERF_HZ2 - 4.0)
    m.add_rect_with_hole_x(COL_Y0, PERF_HZ2 - 4.0, COL_Y1, PERF_HZ2 + 4.0, Y_CENTER, PERF_HZ2, r_pf, COL_X0, COL_X1)

    z_cur = PERF_HZ2 + 4.0
    w_bot = z_cur + 3.5
    w_top = Z_ARM_BOT - 3.5
    m.add_box(COL_X0, COL_Y0,          z_cur, COL_X1, COL_Y1,          w_bot)
    m.add_box(COL_X0, COL_Y0,          w_bot, COL_X1, COL_Y0 + rail_y, w_top)
    m.add_box(COL_X0, COL_Y1 - rail_y, w_bot, COL_X1, COL_Y1,          w_top)
    m.add_box(COL_X0, COL_Y0,          w_top, COL_X1, COL_Y1,          Z_ARM_BOT)

    z_bolt_top = Z_ARM_TOP + 6.0
    m.add_rect_with_hole_x(COL_Y0,   Z_ARM_BOT, Y_CENTER, COL_TOP_Z, COL_BOLT_Y1, z_bolt_top, r_m3, COL_X0, COL_X1)
    m.add_rect_with_hole_x(Y_CENTER, Z_ARM_BOT, COL_Y1,   COL_TOP_Z, COL_BOLT_Y2, z_bolt_top, r_m3, COL_X0, COL_X1)

    return m


def build_camera_arm() -> MeshBuilder:
    """04_braccio_camera.stl: Compatto 5 mm, sbalzo corto, Grove aperti sotto, USB libera su +X."""
    m = MeshBuilder()
    z0, z1 = Z_ARM_BOT, Z_ARM_TOP
    z_rim = z1 + ARM_RIM_H

    ix0, ix1 = CASE_IX0, CASE_IX1
    iy0, iy1 = CASE_IY0, CASE_IY1
    ox0, ox1 = CASE_OX0, CASE_OX1
    oy0, oy1 = iy0 - ARM_RIM_T, iy1 + ARM_RIM_T

    wx0, wx1 = 76.5, 124.2
    wy0, wy1 = 41.0, 115.5

    m.add_box(ox0, oy0, z0, ox1, wy0, z1)
    m.add_box(ox0, wy1, z0, ox1, oy1, z1)
    m.add_box(ox0, wy0, z0, wx0, wy1, z1)
    m.add_box(wx1, wy0, z0, ox1, wy1, z1)

    m.add_box(ox0, oy0, z1, ox1, iy0, z_rim)
    m.add_box(ox0, iy1, z1, ox1, oy1, z_rim)
    m.add_box(ox0, iy0, z1, ix0, iy1, z_rim)
    m.add_box(ix1, iy0,   z1, ox1, 50.0,  z_rim)
    m.add_box(ix1, 117.0, z1, ox1, iy1,   z_rim)

    cx0, cx1 = COL_X0 - 0.3, COL_X1 + 0.3
    cy0, cy1 = COL_Y0 - 0.3, COL_Y1 + 0.3
    by0, by1 = cy0 - 4.2, cy1 + 4.2
    slot_x0, slot_x1 = 136.0, 146.5
    slot_y0, slot_y1 = 94.0, 114.6

    m.add_box(ox1,     by0,     z0, slot_x0,        by1,     z1)
    m.add_box(slot_x1, by0,     z0, cx0 - FLANGE_T, by1,     z1)
    m.add_box(slot_x0, by0,     z0, slot_x1,        slot_y0, z1)
    m.add_box(slot_x0, slot_y1, z0, slot_x1,        by1,     z1)

    z_bolt = z1 + 6.0
    r_m3 = M3_HOLE_D / 2.0
    m.add_box(cx0 - FLANGE_T, by0, z0, cx1 + FLANGE_T, cy0, COL_TOP_Z)
    m.add_box(cx0 - FLANGE_T, cy1, z0, cx1 + FLANGE_T, by1, COL_TOP_Z)
    for (fx0, fx1) in [(cx0 - FLANGE_T, cx0), (cx1, cx1 + FLANGE_T)]:
        m.add_rect_with_hole_x(cy0,      z0, Y_CENTER, COL_TOP_Z, COL_BOLT_Y1, z_bolt, r_m3, fx0, fx1)
        m.add_rect_with_hole_x(Y_CENTER, z0, cy1,      COL_TOP_Z, COL_BOLT_Y2, z_bolt, r_m3, fx0, fx1)

    return m


def build_feet_and_pins_assembly() -> MeshBuilder:
    m = MeshBuilder()
    for (fx, fy) in FEET_XY:
        m.add_cylinder_z(fx, fy, FOOT_D / 2.0, -FOOT_H, 0.0)
        m.add_cylinder_z(fx, fy, FOOT_PEG_D / 2.0, 0.0, BASE_FLOOR_H - 0.5)
    z_step = BASE_FLOOR_H + SLED_FLOOR_H - PIN_CBORE_D
    for py in [Y_PIN1_STOP, Y_PIN2_STOP]:
        m.add_cylinder_z(X_CENTER, py, PIN_D / 2.0,      BASE_FLOOR_H - PIN_PROTRUDE, z_step)
        m.add_cylinder_z(X_CENTER, py, PIN_HEAD_D / 2.0, z_step,                      z_step + PIN_HEAD_H)
    return m


def build_feet_pins_and_fin_print_plate() -> MeshBuilder:
    """05_piedini_pioli_e_aletta.stl: 5 piedini + 2 pioli a fungo + 2 alette IR piatte (1 + 1 scorta, 0 supporti!)."""
    m = MeshBuilder()
    # 5 piedini
    for i in range(5):
        cx = 8.0 + i * 15.0
        m.add_cylinder_z(cx, 8.0, FOOT_D / 2.0,     0.0,    FOOT_H)
        m.add_cylinder_z(cx, 8.0, FOOT_PEG_D / 2.0, FOOT_H, FOOT_H + BASE_FLOOR_H - 0.5)
    # 2 pioli a fungo capovolti
    shaft_len = PIN_PROTRUDE + (SLED_FLOOR_H - PIN_CBORE_D)
    for i in range(2):
        cx = 8.0 + i * 14.0
        m.add_cylinder_z(cx, 26.0, PIN_HEAD_D / 2.0, 0.0,        PIN_HEAD_H)
        m.add_cylinder_z(cx, 26.0, PIN_D / 2.0,      PIN_HEAD_H, PIN_HEAD_H + shaft_len)
    # 2 alette IR piatte (9.5 x 10.0 x 1.8 mm -> 1 uso + 1 scorta, stampate 100% piatte su Z=0!)
    fin_len = FIN_INSERT + FIN_EXT  # 9.5 mm
    for i in range(2):
        x0 = 36.0 + i * 14.0
        m.add_box(x0, 21.0, 0.0, x0 + fin_len, 21.0 + FIN_W_Y, FIN_THICK)
    return m


# ==============================================================================
# 4. CALCOLO PERCORSI E LUNGHEZZE ESATTE DEI CAVI
# ==============================================================================
def compute_wire_specs():
    px = COL_X1 + 3.0       # 169.0 mm
    z_j1 = PERF_Z1 - 5.5    # 99.0 mm
    z_j2 = PERF_Z1 - 10.5   # 94.0 mm
    z_j3 = PERF_Z0 + 5.0    # 36.0 mm
    # Pin TCST1103 escono dalla faccia posteriore (X=148.8) a Z=3.75 e Z=11.35 mm!
    harnesses = [
        ("Grove A6/A7: +3.3V (Rosso)", "#ef4444", 0.52, 35,
         [[px+2.0, Y_CENTER+7.5, z_j1], [px+1.0, Y_CENTER+7.5, 114.0], [154.0, Y_CENTER+5.5, 118.0],
          [126.5, GROVE_A67_Y+2.0, 123.5], [GROVE_X, GROVE_A67_Y+2.0, Z_ARM_TOP-0.5]]),
        ("Grove A6/A7: GND (Nero)",    "#475569", 0.52, 35,
         [[px+2.0, Y_CENTER+4.5, z_j1], [px+1.0, Y_CENTER+4.5, 114.0], [154.0, Y_CENTER+4.0, 118.0],
          [126.5, GROVE_A67_Y+0.5, 123.5], [GROVE_X, GROVE_A67_Y+0.5, Z_ARM_TOP-0.5]]),
        ("Grove A6/A7: A6 LED-V",      "#22c55e", 0.48, 35,
         [[px+2.0, Y_CENTER+1.5, z_j1], [px+1.0, Y_CENTER+1.5, 114.0], [154.0, Y_CENTER+2.5, 118.0],
          [126.5, GROVE_A67_Y-1.0, 123.5], [GROVE_X, GROVE_A67_Y-1.0, Z_ARM_TOP-0.5]]),
        ("Grove A6/A7: A7 LED-R",      "#f97316", 0.48, 35,
         [[px+2.0, Y_CENTER-1.5, z_j1], [px+1.0, Y_CENTER-1.5, 114.0], [154.0, Y_CENTER+1.0, 118.0],
          [126.5, GROVE_A67_Y-2.5, 123.5], [GROVE_X, GROVE_A67_Y-2.5, Z_ARM_TOP-0.5]]),
        ("Grove D11: Trigger IR",      "#facc15", 0.52, 35,
         [[px+2.0, Y_CENTER-6.0, z_j1], [px+1.0, Y_CENTER-6.0, 114.0], [154.0, Y_CENTER-6.0, 118.0],
          [126.5, GROVE_D11_Y, 123.5], [GROVE_X, GROVE_D11_Y, Z_ARM_TOP-0.5]]),

        ("TCST1103: Collettore -> P2", "#f59e0b", 0.58, 30,
         [[px+1.5, Y_CENTER+1.0, z_j2], [px+1.0, 120.5, 62.0], [157.0, 130.5, 20.0], [149.2, FORK_Y_CENTER-1.3, 11.3]]),
        ("TCST1103: LED IR + (220Ω)",  "#ef4444", 0.48, 30,
         [[px+1.5, Y_CENTER+3.5, z_j2], [px+1.0, 122.0, 62.0], [158.0, 132.5, 18.0], [149.2, FORK_Y_CENTER+1.3, 3.8]]),
        ("TCST1103: GND (E+D)",        "#64748b", 0.48, 30,
         [[px+1.5, Y_CENTER-1.5, z_j2], [px+1.0, 121.2, 60.0], [159.0, 131.5, 16.0], [149.2, FORK_Y_CENTER,     7.5]]),

        ("LED Rosso (A7) +440Ω",       "#ef4444", 0.48, 35,
         [[px+1.5, Y_CENTER-4.0, z_j3], [174.0, 86.0, 8.0], [174.0, 48.0, 4.6], [174.0, 8.0, 6.5], [LED_R_X, 4.0, 11.0]]),
        ("LED Verde (A6) +440Ω",       "#22c55e", 0.48, 35,
         [[px+1.5, Y_CENTER-7.0, z_j3], [172.8, 86.0, 8.0], [172.8, 48.0, 4.6], [172.8, 8.0, 6.5], [LED_G_X, 4.0, 11.0]]),
        ("LED GND comune (V+R)",       "#64748b", 0.48, 35,
         [[px+1.5, Y_CENTER-1.0, z_j3], [175.0, 86.0, 8.0], [175.0, 48.0, 4.6], [175.0, 6.5, 6.5], [LED_R_X, 4.0, 9.5], [LED_G_X, 4.0, 9.5]]),
    ]

    result = []
    for name, col, rad, margin, pts in harnesses:
        arr = np.asarray(pts, dtype=float)
        length_mm = float(np.sum(np.linalg.norm(np.diff(arr, axis=0), axis=1)))
        result.append({
            "name": name,
            "color": col,
            "radius": rad,
            "net_mm": round(length_mm, 0),
            "cut_cm": int(math.ceil((length_mm + margin) / 10.0)),
            "pts": pts,
        })
    return result


# ==============================================================================
# 5. VISUALIZZATORE 3D INTERATTIVO v11 (DEFINITIVO)
# ==============================================================================
def write_interactive_preview(html_path: Path, parts: dict, wires: list, stats: dict):
    def mesh_to_flat(mb: MeshBuilder):
        return np.round(mb.to_numpy().reshape(-1), 2).tolist()

    def dims_str(mb: MeshBuilder):
        _, _, sz = mb.bounds()
        return f"{sz[0]:.1f} × {sz[1]:.1f} × {sz[2]:.1f} mm"

    payload = {
        "meshes": {k: mesh_to_flat(v) for k, v in parts.items()},
        "dims":   {k: dims_str(v) for k, v in parts.items()},
        "wires":  wires,
        "stats":  stats,
        "params": {
            "x_sled_stop":  X_CHAN_L + CLEARANCE / 2.0,
            "y_sled_stop":  Y_SLED_STOP_REAR,
            "z_sled":       BASE_FLOOR_H,
            "sled_floor_h": SLED_FLOOR_H,
            "carton_thick": CARTON_THICK,
            "pcb_size":     PCB_SIZE,
            "x_center":     X_CENTER,
            "y_center":     Y_CENTER,
            "case_cx":      CASE_CX,
            "case_cy":      CASE_CY,
            "case_w":       CASE_W,
            "case_l":       CASE_L,
            "case_h":       CASE_H,
            "grove_x":      GROVE_X,
            "grove_d11_y":  GROVE_D11_Y,
            "grove_a67_y":  GROVE_A67_Y,
            "usb_x":        USB_X,
            "usb_y":        USB_Y,
            "z_pcb":        Z_PCB_SURFACE,
            "z_lens":       Z_LENS_TARGET,
            "working_dist": TARGET_WORKING_DIST,
            "fov_x":        FOV_X_MM,
            "fov_y":        FOV_Y_MM,
            "fork_y":       FORK_Y_CENTER,
            "fork_floor_z": FORK_FLOOR_Z,
            "fork_x_front": FORK_X_FRONT,
            "fin_ext":      FIN_EXT,
            "fin_insert":   FIN_INSERT,
            "fin_thick":    FIN_THICK,
            "fin_w_y":      FIN_W_Y,
            "fin_y_loc":    FIN_Y_CENTER_LOC,
            "fin_z0_loc":   FIN_Z0_LOC,
            "col_x1":       COL_X1,
            "perf_z0":      PERF_Z0,
            "perf_w":       PERF_W,
            "perf_h":       PERF_H,
            "perf_hz1":     PERF_HZ1,
            "perf_hz2":     PERF_HZ2,
            "sled_w":       SLED_W,
            "sled_l":       SLED_L,
            "z_arm_bot":    Z_ARM_BOT,
            "z_arm_top":    Z_ARM_TOP,
            "foot_h":       FOOT_H,
            "led_g_x":      LED_G_X,
            "led_r_x":      LED_R_X,
            "rack_s1_x":    0.5 * (RACK_S1_X0 + RACK_S1_X1),
            "rack_s2_x":    0.5 * (RACK_S2_X0 + RACK_S2_X1),
            "rack_y_mid":   0.5 * (RACK_Y0 + RACK_Y1),
            "base_w":       BASE_W,
            "base_l":       BASE_L,
        }
    }

    html = f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8" />
<title>Stazione AOI PCB v11 — Definitivo (TCST1103 su culla solida · 0 penisole fragili)</title>
<style>
  body {{ margin: 0; overflow: hidden; font-family: -apple-system, BlinkMacSystemFont, sans-serif; background: #0f172a; color: #e2e8f0; }}
  #hud {{
    position: absolute; top: 12px; left: 12px; width: 346px; max-height: 94vh; overflow-y: auto;
    background: rgba(15, 23, 42, 0.93); border: 1px solid #334155;
    border-radius: 10px; padding: 13px; backdrop-filter: blur(8px);
  }}
  h2 {{ margin: 0 0 8px 0; font-size: 14.5px; color: #38bdf8; }}
  h3 {{ margin: 11px 0 6px 0; font-size: 10.8px; text-transform: uppercase; letter-spacing: 0.05em; color: #94a3b8; }}
  .btn-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }}
  button {{
    background: #1e293b; color: #e2e8f0; border: 1px solid #334155; border-radius: 6px;
    padding: 5.5px 7px; font-size: 11.2px; cursor: pointer; text-align: left;
  }}
  button:hover {{ background: #334155; }}
  button.active {{ background: #0284c7; border-color: #38bdf8; color: #fff; font-weight: 600; }}
  button.elec {{ border-color: #16a34a; color: #86efac; grid-column: span 2; }}
  button.elec.active {{ background: #15803d; border-color: #4ade80; color: #fff; }}
  .row {{ margin: 6px 0; font-size: 12px; }}
  label {{ display: flex; align-items: center; gap: 8px; cursor: pointer; }}
  input[type=range] {{ width: 100%; accent-color: #38bdf8; }}
  .info-box {{ font-size: 11.2px; color: #cbd5e1; background: #1e293b; border-radius: 6px; padding: 8px; margin-top: 7px; line-height: 1.48; }}
  .wire-tbl {{ width: 100%; border-collapse: collapse; font-size: 10.5px; margin-top: 4px; }}
  .wire-tbl td {{ padding: 2.5px 3px; border-bottom: 1px solid #334155; }}
  .wire-tbl td:last-child {{ text-align: right; font-family: ui-monospace, monospace; color: #38bdf8; font-weight: 600; }}
  .dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; }}
  .pill-save {{ display: inline-block; background: rgba(34,197,94,0.18); color: #4ade80; border: 1px solid #16a34a; border-radius: 4px; padding: 1px 6px; font-size: 10.5px; font-weight: 700; }}
</style>
</head>
<body>
<div id="hud">
  <h2>Stazione AOI PCB v11 <span class="pill-save">-{stats['saving_pct']:.0f}% PLA</span></h2>

  <h3>Vista / Isola Singolo Elemento</h3>
  <div class="btn-grid" id="viewBtns">
    <button data-mode="assembly" class="active">Assieme Completo</button>
    <button data-mode="exploded">Vista Esplosa</button>
    <button data-mode="base">01 Base Solida</button>
    <button data-mode="sled">02 Slitta (Asola IR)</button>
    <button data-mode="col">03 Colonna (9×30)</button>
    <button data-mode="arm">04 Braccio (5 mm)</button>
    <button data-mode="feet">05 Piedini/Pioli/Aletta</button>
    <button data-mode="circuit" class="elec">⚡ Circuito PP-UM2, TCST, Grove &amp; USB</button>
  </div>

  <div class="info-box" id="partInfo"></div>

  <div id="simControls">
    <h3>Simulazione Slitta (Aletta Rialzata ad Incastro)</h3>
    <input id="slide" type="range" min="0" max="200" value="100" />
    <div id="slideLabel" style="font-size:11.5px;color:#4ade80;font-weight:600;margin-top:2px;">In analisi (Aletta centrata nel gap TCST1103!)</div>

    <h3>Elementi Visivi</h3>
    <div class="row"><label><input type="checkbox" id="chkCircuit" checked /> Circuito PP-UM2, Grove, TCST &amp; USB</label></div>
    <div class="row"><label><input type="checkbox" id="chkCase" checked /> Gabbietta Cults3D 270° (STL reali)</label></div>
    <div class="row"><label><input type="checkbox" id="chkFov" checked /> Cono FOV 90° ({FOV_X_MM:.0f}×{FOV_Y_MM:.0f} mm)</label></div>
    <div class="row"><label><input type="checkbox" id="chkPcb" checked /> 24 PCB 60×60 (slitta + rack 12+12)</label></div>
  </div>

  <h3>Taglio Cavi (con agio saldatura)</h3>
  <div class="info-box" style="margin-top:4px; padding:6px 8px;">
    <table class="wire-tbl" id="wireTable"></table>
  </div>
</div>

<script type="importmap">
{{ "imports": {{
  "three": "https://unpkg.com/three@0.164.1/build/three.module.js",
  "three/addons/": "https://unpkg.com/three@0.164.1/examples/jsm/"
}} }}
</script>
<script type="module">
import * as THREE from 'three';
import {{ OrbitControls }} from 'three/addons/controls/OrbitControls.js';

const DATA = {json.dumps(payload)};
const P = DATA.params;

const wTbl = document.getElementById('wireTable');
const groupedWires = [
  ["Grove A6/A7 (4 fili)",  "#a855f7", DATA.wires[0].net_mm, DATA.wires[0].cut_cm + " cm ×4"],
  ["Grove D11 (Trigger)",   "#facc15", DATA.wires[4].net_mm, DATA.wires[4].cut_cm + " cm ×1"],
  ["Forcella TCST (3 fili)","#f59e0b", DATA.wires[5].net_mm, DATA.wires[5].cut_cm + " cm ×3"],
  ["LED Rosso + GND",       "#ef4444", DATA.wires[8].net_mm, DATA.wires[8].cut_cm + " cm ×2"],
  ["LED Verde (A6)",        "#22c55e", DATA.wires[9].net_mm, DATA.wires[9].cut_cm + " cm ×1"],
];
wTbl.innerHTML = groupedWires.map(([n, c, net, cut]) =>
  `<tr><td><i class="dot" style="background:${{c}}"></i>${{n}}</td><td style="color:#94a3b8">${{Math.round(net/10)}}cm</td><td>${{cut}}</td></tr>`
).join('');

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0f172a);
const camera = new THREE.PerspectiveCamera(42, window.innerWidth / window.innerHeight, 1, 2500);
const renderer = new THREE.WebGLRenderer({{ antialias: true }});
renderer.setSize(window.innerWidth, window.innerHeight);
document.body.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
scene.add(new THREE.AmbientLight(0xffffff, 0.7));
const d1 = new THREE.DirectionalLight(0xffffff, 0.9); d1.position.set(200, 340, 200); scene.add(d1);
const d2 = new THREE.DirectionalLight(0x93c5fd, 0.45); d2.position.set(-200, 140, -160); scene.add(d2);
const grid = new THREE.GridHelper(380, 19, 0x334155, 0x1e293b);
grid.position.y = -P.foot_h;
scene.add(grid);

function toThree(x, y, z) {{ return new THREE.Vector3(x, z, -y); }}

// Righello verticale Z (0..18 cm)
const zRuler = new THREE.Group();
const rx = P.base_w + 16, ry = P.y_center;
zRuler.add(new THREE.Line(
  new THREE.BufferGeometry().setFromPoints([toThree(rx, ry, 0), toThree(rx, ry, 180)]),
  new THREE.LineBasicMaterial({{ color: 0x38bdf8 }})
));
for (let cm = 0; cm <= 18; cm++) {{
  const zMm = cm * 10;
  const tl = (cm % 5 === 0) ? 6 : 3;
  zRuler.add(new THREE.Line(
    new THREE.BufferGeometry().setFromPoints([toThree(rx - tl, ry, zMm), toThree(rx + tl, ry, zMm)]),
    new THREE.LineBasicMaterial({{ color: cm % 5 === 0 ? 0x38bdf8 : 0x64748b }})
  ));
  const cv = document.createElement('canvas'); cv.width = 128; cv.height = 48;
  const cx = cv.getContext('2d');
  cx.fillStyle = (cm % 5 === 0) ? '#38bdf8' : '#94a3b8';
  cx.font = 'bold 26px -apple-system, sans-serif';
  cx.fillText(`${{cm}} cm`, 8, 34);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({{ map: new THREE.CanvasTexture(cv), transparent: true }}));
  sp.scale.set(22, 8.5, 1); sp.position.copy(toThree(rx + 18, ry, zMm));
  zRuler.add(sp);
}}
scene.add(zRuler);

function makeMesh(flatVerts, colorHex, roughness=0.6) {{
  const g = new THREE.BufferGeometry();
  const pos = new Float32Array(flatVerts.length);
  for (let i = 0; i < flatVerts.length; i += 3) {{
    pos[i]     = flatVerts[i];
    pos[i + 1] = flatVerts[i + 2];
    pos[i + 2] = -flatVerts[i + 1];
  }}
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.computeVertexNormals();
  return new THREE.Mesh(g, new THREE.MeshStandardMaterial({{ color: colorHex, roughness, metalness: 0.1 }}));
}}

function addWire(group, ptsCad, colorHex, radius=0.52) {{
  const curve = new THREE.CatmullRomCurve3(ptsCad.map(p => toThree(p[0], p[1], p[2])));
  group.add(new THREE.Mesh(
    new THREE.TubeGeometry(curve, 26, radius, 8, false),
    new THREE.MeshStandardMaterial({{ color: colorHex, roughness: 0.4 }})
  ));
}}

const baseMesh = makeMesh(DATA.meshes.base, 0x1e293b, 0.78);
const sledMesh = makeMesh(DATA.meshes.sled, 0x334155, 0.72);
const colMesh  = makeMesh(DATA.meshes.col,  0x94a3b8, 0.55);
const armMesh  = makeMesh(DATA.meshes.arm,  0x64748b, 0.55);
const feetMesh = makeMesh(DATA.meshes.feet, 0x475569, 0.65);

const sledGroup = new THREE.Group();
sledGroup.add(sledMesh);

// Aletta IR rialzata ad incastro (stampata su piatto 05 e infilata nell'asola della slitta!)
const finLen = P.fin_insert + P.fin_ext;
const finClipMesh = new THREE.Mesh(
  new THREE.BoxGeometry(finLen, P.fin_thick, P.fin_w_y),
  new THREE.MeshStandardMaterial({{ color: 0xf59e0b, roughness: 0.5 }})
);
finClipMesh.position.set(
  P.sled_w - P.fin_insert + finLen / 2,
  P.fin_z0_loc + P.fin_thick / 2,
  -P.fin_y_loc
);
sledGroup.add(finClipMesh);

const mediaGroup = new THREE.Group();
const cartonMesh = new THREE.Mesh(
  new THREE.BoxGeometry(69.5, P.carton_thick, 70.5),
  new THREE.MeshStandardMaterial({{ color: 0x09090b, roughness: 0.95 }})
);
cartonMesh.position.set(P.sled_w / 2 - 0.5, P.sled_floor_h + P.carton_thick / 2, -P.sled_l / 2);
const pcbMesh = new THREE.Mesh(
  new THREE.BoxGeometry(P.pcb_size, 0.45, P.pcb_size),
  new THREE.MeshStandardMaterial({{ color: 0xa7d79d, roughness: 0.75 }})
);
pcbMesh.position.set(P.sled_w / 2 - 0.5, P.sled_floor_h + P.carton_thick + 0.25, -P.sled_l / 2);
pcbMesh.rotation.y = 0.14;
mediaGroup.add(cartonMesh, pcbMesh);
sledGroup.add(mediaGroup);

// 24 Cartoncini PCB 60x60 mm nei 2 slot del rack
const rackCardsGroup = new THREE.Group();
const matSheet1 = new THREE.MeshStandardMaterial({{ color: 0xa7d79d, roughness: 0.78 }});
const matSheet2 = new THREE.MeshStandardMaterial({{ color: 0xe2e8f0, roughness: 0.78 }});
for (let i = 0; i < 6; i++) {{
  const c1 = new THREE.Mesh(new THREE.BoxGeometry(0.45, P.pcb_size, P.pcb_size), matSheet1);
  c1.position.copy(toThree(P.rack_s1_x - 2.2 + i * 0.9, P.rack_y_mid, -P.foot_h + P.pcb_size / 2));
  c1.rotation.z = -0.05;
  const c2 = new THREE.Mesh(new THREE.BoxGeometry(0.45, P.pcb_size, P.pcb_size), matSheet2);
  c2.position.copy(toThree(P.rack_s2_x - 2.2 + i * 0.9, P.rack_y_mid, -P.foot_h + P.pcb_size / 2));
  c2.rotation.z = -0.05;
  rackCardsGroup.add(c1, c2);
}}

// --- GRUPPO "CIRCUITO IR PP-UM2, TCST1103 SU CULLA SOLIDA (Z=1.6), GROVE & USB" ---
const circuitGroup = new THREE.Group();

// 1. Forcella Vishay TCST1103 APPOGGIATA 100% PIATTA SUL FONDO SOLIDO Z=1.6 mm!
const forkMat = new THREE.MeshStandardMaterial({{ color: 0x111827, roughness: 0.38 }});
const zf = P.fork_floor_z; // 1.6 mm (fondo solido!)
const fx0 = P.fork_x_front; // 138.0 mm
const forkBack = new THREE.Mesh(new THREE.BoxGeometry(3.1, 11.9, 6.3), forkMat);
forkBack.position.copy(toThree(fx0 + 7.7 + 1.55, P.fork_y, zf + 5.95));
const forkBotT = new THREE.Mesh(new THREE.BoxGeometry(7.7, 4.4, 6.3), forkMat); // Z = 1.6 .. 6.0 mm
forkBotT.position.copy(toThree(fx0 + 3.85, P.fork_y, zf + 2.2));
const forkTopT = new THREE.Mesh(new THREE.BoxGeometry(7.7, 4.4, 6.3), forkMat); // Z = 9.1 .. 13.5 mm
forkTopT.position.copy(toThree(fx0 + 3.85, P.fork_y, zf + 9.7));
circuitGroup.add(forkBack, forkBotT, forkTopT);

const irBeam = new THREE.Mesh(
  new THREE.CylinderGeometry(0.55, 0.55, 3.1, 12),
  new THREE.MeshBasicMaterial({{ color: 0x22c55e }})
);
irBeam.position.copy(toThree(fx0 + 2.6, P.fork_y, zf + 5.95)); // Asse ottico esatto a Z = 7.55 mm!
circuitGroup.add(irBeam);

// 2. Millefori PP-UM2 (28 x 73.5 mm)
const px = P.col_x1 + 3.0;
const pzMid = P.perf_z0 + P.perf_h / 2.0;
const perfBoard = new THREE.Mesh(
  new THREE.BoxGeometry(1.6, P.perf_h, P.perf_w),
  new THREE.MeshStandardMaterial({{ color: 0x166534, roughness: 0.6 }})
);
perfBoard.position.copy(toThree(px, P.y_center, pzMid));
circuitGroup.add(perfBoard);

const spacerMat = new THREE.MeshStandardMaterial({{ color: 0xd97706, metalness: 0.75, roughness: 0.25 }});
for (const sz of [P.perf_hz1, P.perf_hz2]) {{
  const sp = new THREE.Mesh(new THREE.CylinderGeometry(2.4, 2.4, 3.0, 14), spacerMat);
  sp.rotation.z = Math.PI / 2;
  sp.position.copy(toThree(P.col_x1 + 1.5, P.y_center, sz));
  circuitGroup.add(sp);
}}

const chip = new THREE.Mesh(new THREE.BoxGeometry(4.0, 10.0, 7.8), new THREE.MeshStandardMaterial({{ color: 0x0f172a, roughness: 0.4 }}));
chip.position.copy(toThree(px + 2.8, P.y_center, pzMid + 4));
const trimmer = new THREE.Mesh(new THREE.BoxGeometry(5.0, 9.5, 5.0), new THREE.MeshStandardMaterial({{ color: 0x2563eb, roughness: 0.4 }}));
trimmer.position.copy(toThree(px + 3.3, P.y_center - 3.5, pzMid - 14));
const trimScrew = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.5, 1.4, 16), new THREE.MeshStandardMaterial({{ color: 0xfacc15, metalness: 0.7 }}));
trimScrew.rotation.z = Math.PI / 2;
trimScrew.position.copy(toThree(px + 6.0, P.y_center - 3.5, pzMid - 11.5));
const cap1uF = new THREE.Mesh(new THREE.CylinderGeometry(2.45, 2.45, 10.5, 16), new THREE.MeshStandardMaterial({{ color: 0x0284c7, roughness: 0.3 }}));
cap1uF.rotation.z = Math.PI / 2;
cap1uF.position.copy(toThree(px + 6.0, P.y_center - 9.5, pzMid - 9.5));
circuitGroup.add(chip, trimmer, trimScrew, cap1uF);

const hdrMat = new THREE.MeshStandardMaterial({{ color: 0x0f172a }});
const j1Hdr = new THREE.Mesh(new THREE.BoxGeometry(2.8, 2.5, 18.0), hdrMat);
j1Hdr.position.copy(toThree(px + 2.2, P.y_center, P.perf_z0 + P.perf_h - 5.5));
const j2Hdr = new THREE.Mesh(new THREE.BoxGeometry(2.8, 2.5, 8.0), hdrMat);
j2Hdr.position.copy(toThree(px + 2.2, P.y_center + 1.0, P.perf_z0 + P.perf_h - 10.5));
const j3Hdr = new THREE.Mesh(new THREE.BoxGeometry(2.8, 2.5, 8.0), hdrMat);
j3Hdr.position.copy(toThree(px + 2.2, P.y_center - 4.0, P.perf_z0 + 5.0));
circuitGroup.add(j1Hdr, j2Hdr, j3Hdr);

const gMat = new THREE.MeshStandardMaterial({{ color: 0xf8fafc, roughness: 0.4 }});
const plugA67 = new THREE.Mesh(new THREE.BoxGeometry(3.2, 6.5, 9.0), gMat);
plugA67.position.copy(toThree(P.grove_x, P.grove_a67_y, P.z_arm_top - 2.5));
const plugD11 = new THREE.Mesh(new THREE.BoxGeometry(3.2, 6.5, 9.0), gMat);
plugD11.position.copy(toThree(P.grove_x, P.grove_d11_y, P.z_arm_top - 2.5));
circuitGroup.add(plugA67, plugD11);

const ledG = new THREE.Mesh(new THREE.SphereGeometry(2.5, 16, 16), new THREE.MeshStandardMaterial({{ color: 0x22c55e, emissive: 0x14532d, roughness: 0.5 }}));
ledG.position.copy(toThree(P.led_g_x, -1.8, 11.0));
const ledR = new THREE.Mesh(new THREE.SphereGeometry(2.5, 16, 16), new THREE.MeshStandardMaterial({{ color: 0xef4444, emissive: 0x7f1d1d, roughness: 0.5 }}));
ledR.position.copy(toThree(P.led_r_x, -1.8, 11.0));
circuitGroup.add(ledG, ledR);

DATA.wires.forEach(w => addWire(circuitGroup, w.pts, w.color, w.radius));

const usbPlug = new THREE.Mesh(new THREE.BoxGeometry(17.0, 7.5, 10.5), new THREE.MeshStandardMaterial({{ color: 0xe2e8f0, roughness: 0.4 }}));
usbPlug.position.copy(toThree(P.usb_x + 8.5, P.usb_y, P.z_arm_top + 5.5));
circuitGroup.add(usbPlug);
addWire(circuitGroup, [
  [P.usb_x + 17.0, P.usb_y,        P.z_arm_top + 5.5],
  [P.usb_x + 48.0, P.usb_y - 12.0, P.z_arm_top - 12.0],
  [P.usb_x + 72.0, P.usb_y - 24.0, 50.0],
  [P.usb_x + 92.0, P.usb_y - 34.0, -7.0],
], 0xcbd5e1, 1.8);

const caseGroup = new THREE.Group();
const caseMock = new THREE.Mesh(
  new THREE.BoxGeometry(P.case_w, P.case_h, P.case_l),
  new THREE.MeshStandardMaterial({{ color: 0x0ea5e9, transparent: true, opacity: 0.42, roughness: 0.3 }})
);
caseMock.position.copy(toThree(P.case_cx, P.case_cy, P.z_arm_top + P.case_h / 2.0));
const lensDot = new THREE.Mesh(new THREE.CylinderGeometry(4.2, 4.2, 2.0, 20), new THREE.MeshStandardMaterial({{ color: 0x0f172a, roughness: 0.2 }}));
lensDot.position.copy(toThree(P.x_center, P.y_center, P.z_lens));
caseGroup.add(caseMock, lensDot);

const fovGroup = new THREE.Group();
const apex = toThree(P.x_center, P.y_center, P.z_lens);
const hw = P.fov_x / 2, hh = P.fov_y / 2;
const corners = [
  toThree(P.x_center - hw, P.y_center - hh, P.z_pcb),
  toThree(P.x_center + hw, P.y_center - hh, P.z_pcb),
  toThree(P.x_center + hw, P.y_center + hh, P.z_pcb),
  toThree(P.x_center - hw, P.y_center + hh, P.z_pcb),
];
const lmat = new THREE.LineBasicMaterial({{ color: 0x38bdf8, transparent: true, opacity: 0.78 }});
for (let i = 0; i < 4; i++) {{
  fovGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([apex, corners[i]]), lmat));
  fovGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([corners[i], corners[(i+1)%4]]), lmat));
}}

scene.add(baseMesh, sledGroup, colMesh, armMesh, feetMesh, circuitGroup, caseGroup, fovGroup, rackCardsGroup);

const partMap = {{
  base:    {{ obj: baseMesh,     title: "01_base_L_compact.stl",          note: "Ala sx 100% piena (0 penisole fragili), culla solida TCST1103 (Z=1.6 mm), 2 slot 60×60." }},
  sled:    {{ obj: sledGroup,    title: "02_slitta_telaio.stl",           note: "76×76 mm (interno 70×71), parete dx 3.5 mm con asola passante per aletta IR (arancione)." }},
  col:     {{ obj: colMesh,      title: "03_colonna_verticale.stl",       note: "9×30 mm, 2 fori M3 centrali (63.5 mm) + ampia finestra cavi 17×20 mm." }},
  arm:     {{ obj: armMesh,      title: "04_braccio_camera.stl",          note: "5 mm spessore, sbalzo corto, Grove aperti sotto, varco USB 67 mm su +X." }},
  feet:    {{ obj: feetMesh,     title: "05_piedini_pioli_e_aletta.stl",  note: "5 piedini Ø11×10 + 2 pioli fungo + 2 alette IR piatte (1 + 1 scorta). 0 supporti." }},
  circuit: {{ obj: circuitGroup, title: "Circuito PP-UM2, TCST & Cavi",   note: "TCST1103 appoggiata 100% piatta su Z=1.6 mm (gap 6.0..9.1 mm, aletta 6.7..8.5 mm)." }},
}};

function focusObject(obj) {{
  const box = new THREE.Box3().setFromObject(obj);
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const maxDim = Math.max(size.x, size.y, size.z, 45);
  controls.target.copy(center);
  camera.position.set(center.x + maxDim * 1.35, center.y + maxDim * 0.9, center.z + maxDim * 1.35);
  controls.update();
}}

function updateSled(val) {{
  let x = P.x_sled_stop, y = P.y_sled_stop;
  const lbl = document.getElementById('slideLabel');
  if (val <= 100) {{
    y = P.y_sled_stop - (100 - val) * 0.56;
    if (val >= 95) {{
      lbl.textContent = "In analisi (Aletta 6.7..8.5 mm centrata nel gap 6.0..9.1 mm!)";
      lbl.style.color = "#4ade80";
      irBeam.material.color.setHex(0x22c55e);
    }} else {{
      lbl.textContent = "Ingresso lungo solco passante (+Y)";
      lbl.style.color = "#38bdf8";
      irBeam.material.color.setHex(0xef4444);
    }}
  }} else {{
    x = P.x_sled_stop - (val - 100) * 0.51;
    lbl.textContent = "Scarico laterale a 90° (-X, corsa 52 mm)";
    lbl.style.color = "#fbbf24";
    irBeam.material.color.setHex(0xef4444);
  }}
  sledGroup.position.set(x, P.z_sled, -y);
}}

function setMode(mode) {{
  document.querySelectorAll('#viewBtns button').forEach(b => b.classList.toggle('active', b.dataset.mode === mode));
  [baseMesh, colMesh, armMesh, feetMesh, circuitGroup].forEach(o => o.position.set(0, 0, 0));

  const info = document.getElementById('partInfo');
  const sim = document.getElementById('simControls');

  if (mode === 'assembly' || mode === 'exploded') {{
    [baseMesh, sledGroup, colMesh, armMesh, feetMesh].forEach(o => o.visible = true);
    zRuler.visible = (mode === 'assembly');
    circuitGroup.visible = document.getElementById('chkCircuit').checked;
    fovGroup.visible = (mode === 'assembly') && document.getElementById('chkFov').checked;
    caseGroup.visible = (mode === 'assembly') && document.getElementById('chkCase').checked;
    const showPcb = document.getElementById('chkPcb').checked;
    mediaGroup.visible = showPcb;
    rackCardsGroup.visible = (mode === 'assembly') && showPcb;
    sim.style.display = (mode === 'assembly') ? 'block' : 'none';
    updateSled(Number(document.getElementById('slide').value));

    if (mode === 'exploded') {{
      feetMesh.position.set(0, -24, 0);
      sledGroup.position.y += 28;
      colMesh.position.set(24, 14, 0);
      circuitGroup.position.set(46, 14, 0);
      armMesh.position.set(0, 38, 0);
      info.innerHTML = "<b>Vista Esplosa v11 Definitiva</b><br/>5 STL piatti • 0 supporti • 0 filettature • ~" + DATA.stats.pla_g.toFixed(0) + " g PLA totali.";
      controls.target.set(P.x_center + 18, 72, -P.y_center);
      camera.position.set(290, 200, 310);
    }} else {{
      info.innerHTML = `<b>Assieme v11 Definitivo</b><br/>Culla solida TCST1103 (Z=1.6 mm) • Aletta rialzata ad incastro • Ala sx 100% piena.<br/>Volume <b>${{DATA.stats.vol_cm3.toFixed(0)}} cm³</b> (~<b>${{DATA.stats.pla_g.toFixed(0)}} g PLA</b>, -${{DATA.stats.saving_pct.toFixed(0)}}% vs v9!).`;
      controls.target.set(P.x_center + 6, 62, -P.y_center + 6);
      camera.position.set(255, 175, 265);
    }}
    controls.update();
    return;
  }}

  sim.style.display = 'none';
  zRuler.visible = false;
  fovGroup.visible = false;
  caseGroup.visible = false;
  mediaGroup.visible = false;
  rackCardsGroup.visible = false;
  Object.entries(partMap).forEach(([k, p]) => p.obj.visible = (k === mode));
  if (mode === 'sled') sledGroup.position.set(0, 0, 0);
  const sel = partMap[mode];
  const dimLine = DATA.dims[mode] ? `Dimensioni: <b>${{DATA.dims[mode]}}</b><br/>` : '';
  info.innerHTML = `<b>${{sel.title}}</b><br/>${{dimLine}}${{sel.note}}`;
  focusObject(sel.obj);
}}

document.querySelectorAll('#viewBtns button').forEach(btn =>
  btn.addEventListener('click', () => setMode(btn.dataset.mode))
);
document.getElementById('slide').addEventListener('input', e => updateSled(Number(e.target.value)));
document.getElementById('chkCircuit').addEventListener('change', e => circuitGroup.visible = e.target.checked);
document.getElementById('chkCase').addEventListener('change', e => caseGroup.visible = e.target.checked);
document.getElementById('chkFov').addEventListener('change', e => fovGroup.visible = e.target.checked);
document.getElementById('chkPcb').addEventListener('change', e => {{
  mediaGroup.visible = e.target.checked;
  rackCardsGroup.visible = e.target.checked;
}});

setMode('assembly');

window.addEventListener('resize', () => {{
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
}});

(function animate() {{
  requestAnimationFrame(animate);
  controls.update();
  renderer.render(scene, camera);
}})();
</script>
</body>
</html>
"""
    html_path.write_text(html, encoding="utf-8")


# ==============================================================================
# 6. ESECUZIONE PRINCIPALE
# ==============================================================================
def generate_rig(out_dir: Path | None = None, open_browser: bool = True) -> dict:
    """Generate the 5 watertight v11 STL files and interactive Three.js preview."""
    stl_dir = Path(out_dir) if out_dir is not None else OUT_DIR
    stl_dir.mkdir(parents=True, exist_ok=True)
    print("Generazione Stazione AOI PCB v11 DEFINITIVA (Culla solida TCST1103 + Aletta ad incastro + Ala sx piena)...")

    parts = {
        "base": build_base(),
        "sled": build_sled(),
        "col":  build_column(),
        "arm":  build_camera_arm(),
        "feet": build_feet_and_pins_assembly(),
    }
    feet_print = build_feet_pins_and_fin_print_plate()
    wires = compute_wire_specs()

    files = [
        ("01_base_L_compact.stl",         parts["base"], True),
        ("02_slitta_telaio.stl",          parts["sled"], True),
        ("03_colonna_verticale.stl",      parts["col"],  True),
        ("04_braccio_camera.stl",         parts["arm"],  True),
        ("05_piedini_pioli_e_aletta.stl", feet_print,    True),
    ]

    tot_vol = 0.0
    for fname, mesh, zero_z in files:
        fpath = stl_dir / fname
        mesh.save_stl(fpath, zero_z=zero_z)
        _, _, sz = mesh.bounds()
        vol = mesh.volume_cm3()
        tot_vol += vol
        pla_g = vol * 1.24 * 0.70
        print(f"  [OK] {fname:29s} | {sz[0]:5.1f} x {sz[1]:5.1f} x {sz[2]:5.1f} mm | {vol:5.1f} cm³ (~{pla_g:4.1f} g PLA)")

    v9_vol = 241.32
    saving_pct = (1.0 - tot_vol / v9_vol) * 100.0
    tot_pla_g = tot_vol * 1.24 * 0.70
    print(f"\n  => TOTALE v11: {tot_vol:.1f} cm³ (~{tot_pla_g:.0f} g PLA) vs v9: {v9_vol:.1f} cm³ (~210 g) -> RISPARMIO -{saving_pct:.1f}%!")

    stats = {"vol_cm3": round(tot_vol, 2), "pla_g": round(tot_pla_g, 1), "saving_pct": round(saving_pct, 1)}
    html_parent = stl_dir.parent if out_dir is None else stl_dir
    f_html = html_parent / "preview_rig_3d_v11.html"
    write_interactive_preview(f_html, parts, wires, stats)
    print(f"  [OK] Anteprima 3D interattiva -> {f_html}")
    if open_browser:
        webbrowser.open(f_html.as_uri())
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate parametric 3D-printable AOI rig v11 STL meshes.")
    ap.add_argument("--out-dir", type=Path, default=None, help="Output directory for STL and preview HTML.")
    ap.add_argument("--no-browser", action="store_true", help="Skip launching the interactive HTML preview.")
    args = ap.parse_args()
    generate_rig(out_dir=args.out_dir, open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
