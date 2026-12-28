#!/usr/bin/env python3
"""
Visualizzatore Interattivo Circuito Analogico IR v4 (PP-UM2 v4 · RKT6V-10K + 1µF MLCC)
Stazione AOI PCB — Arduino Nano 33 BLE Sense + TinyML Shield + TCST1103 + MCP6002

Dipendenze: NESSUNA (solo libreria standard Python 3).
Uso:        python3 view_circuit_3d_v4.py

Novita' v3 rispetto a v2:
1. PIEDINI PASSANTI SU TUTTI I COMPONENTI (60 fori): ogni resistenza, condensatore,
   chip DIP-8, trimmer, header e test point attraversa fisicamente la millefori e
   sporge di 2.2 mm sul lato saldature con il relativo cono di stagno argentato.
2. ETICHETTE COMPLETE SU TUTTI I COMPONENTI & BLOCCHI: R_IR 220Ω, R_f 1kΩ,
   V_bias 30kΩ (3x10k), R_b4 10kΩ, C_bias 100nF, C_dec 100nF, R_filt 10kΩ,
   C_filt 1µF, Rh 30kΩ (3x10k), TRIM 10kΩ, LED-V/R 440Ω (2x220), J1/J2/J3, TP1-4.
3. SERIGRAFIA COORDINATE + SAGOME ANCHE SUL LATO SALDATURE (BOTTOM): girando la
   scheda sotto vedi numeri Col 0..9 / Righe 0..26, pin P1..P8 del chip e sagome
   dei componenti stampati dritti e leggibili, allineati ai piedini passanti!
4. CABLAGGIO ORDINATO E CATALOGATO IN 5 STADI + 3 TIPI DI PISTA:
   - Rail +3.3V esteso dritto su Col 0 (r=2..18) e Rail GND su Col 9 (r=2..25)
   - ZERO incroci diagonali disordinati: tutti i 10 ponticelli sono dritti/ortogonali
   - Filtri interattivi per isolare 1 stadio alla volta (1. Alim, 2. IR+TIA, 3. RC,
     4. Schmitt, 5. LED) e per tipo di pista (Rail filo nudo / Gambi piegati / Fili isolati)
     con lista coordinate foro-per-foro pronta per il saldatore!
"""

import argparse
import webbrowser
from pathlib import Path

OUT_HTML = Path(__file__).resolve().parent / "circuit_viewer_aoi_v4.html"

HTML_CONTENT = r"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8" />
<title>Circuito Analogico IR v4 — PP-UM2 v4 (RKT6V-10K + 1µF MLCC)</title>
<style>
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 0; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #0b1120; color: #e2e8f0;
  }
  header {
    height: 52px; background: #111827; border-bottom: 1px solid #1f2937;
    display: flex; align-items: center; justify-content: space-between; padding: 0 18px;
  }
  header h1 { font-size: 14.5px; margin: 0; color: #38bdf8; font-weight: 600; }
  .tabs { display: flex; gap: 8px; }
  .tab-btn {
    background: #1e293b; color: #cbd5e1; border: 1px solid #334155;
    border-radius: 7px; padding: 7px 14px; font-size: 12.5px; cursor: pointer; font-weight: 500;
  }
  .tab-btn:hover { background: #334155; }
  .tab-btn.active { background: #0284c7; border-color: #38bdf8; color: #fff; font-weight: 600; }

  .view-panel { display: none; width: 100vw; height: calc(100vh - 52px); position: relative; }
  .view-panel.active { display: flex; }

  /* --- TAB 1: SCHEMA + SIMULATORE --- */
  #tab-schema { flex-direction: row; }
  #schema-left {
    width: 345px; min-width: 325px; background: #0f172a; border-right: 1px solid #1e293b;
    padding: 13px; overflow-y: auto; display: flex; flex-direction: column; gap: 11px;
  }
  #schema-main {
    flex: 1; display: flex; flex-direction: column; overflow-y: auto; padding: 13px; gap: 11px;
    background: #0b1120;
  }
  .card {
    background: #111827; border: 1px solid #1f2937; border-radius: 9px; padding: 11px;
  }
  .card h3 {
    margin: 0 0 8px 0; font-size: 11px; text-transform: uppercase;
    letter-spacing: 0.06em; color: #94a3b8;
  }
  .ctrl-row { margin-bottom: 9px; font-size: 12.2px; }
  .ctrl-row label { display: flex; justify-content: space-between; margin-bottom: 3px; }
  .ctrl-row input[type=range] { width: 100%; accent-color: #38bdf8; }
  .ctrl-row select {
    width: 100%; background: #1e293b; color: #e2e8f0; border: 1px solid #334155;
    border-radius: 5px; padding: 5px 8px; font-size: 11.8px;
  }
  .metric-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
  .metric {
    background: #1e293b; border-radius: 6px; padding: 6px 8px; border-left: 3px solid #38bdf8;
  }
  .metric .k { font-size: 10px; color: #94a3b8; }
  .metric .v { font-size: 13.5px; font-weight: 700; margin-top: 2px; font-family: ui-monospace, monospace; }
  .badge {
    display: inline-block; padding: 5px 8px; border-radius: 5px; font-size: 11.2px; font-weight: 600;
    margin-top: 7px; line-height: 1.35;
  }
  .badge.ok { background: rgba(34, 197, 94, 0.16); color: #4ade80; border: 1px solid #16a34a; }
  .badge.warn { background: rgba(239, 68, 68, 0.18); color: #f87171; border: 1px solid #dc2626; }

  #svg-wrap {
    background: #0f172a; border: 1px solid #1e293b; border-radius: 10px; padding: 8px;
    display: flex; justify-content: center; align-items: center;
  }
  #svg-wrap svg { width: 100%; max-width: 1120px; height: auto; }
  #scope-wrap {
    background: #0f172a; border: 1px solid #1e293b; border-radius: 10px; padding: 10px 14px;
  }
  #scope-canvas { width: 100%; height: 185px; display: block; background: #060b14; border-radius: 6px; }

  /* --- TAB 2: RENDER 3D --- */
  #tab-3d { position: relative; }
  #canvas3d { width: 100%; height: 100%; display: block; }
  #hud3d {
    position: absolute; top: 12px; left: 12px; width: 345px; max-height: calc(100vh - 76px);
    overflow-y: auto; background: rgba(15, 23, 42, 0.94); border: 1px solid #334155;
    border-radius: 10px; padding: 12px; backdrop-filter: blur(8px);
  }
  #hud3d h3 {
    margin: 11px 0 6px 0; font-size: 10.8px; text-transform: uppercase;
    letter-spacing: 0.05em; color: #94a3b8;
  }
  #hud3d h3:first-child { margin-top: 0; }
  .btn-row { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }
  .stage-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }
  .vbtn, .sbtn {
    background: #1e293b; color: #e2e8f0; border: 1px solid #334155; border-radius: 6px;
    padding: 5.5px 7px; font-size: 11.2px; cursor: pointer; text-align: center;
  }
  .vbtn:hover, .sbtn:hover { background: #334155; }
  .vbtn.active, .sbtn.active { background: #0284c7; border-color: #38bdf8; color: #fff; font-weight: 600; }
  .sbtn.all { grid-column: span 2; }
  .chk { display: flex; align-items: center; gap: 7px; font-size: 11.8px; margin: 5px 0; cursor: pointer; }
  .stage-detail {
    font-size: 11px; line-height: 1.48; color: #cbd5e1; background: #1e293b;
    padding: 8px 9px; border-radius: 6px; margin-top: 7px; border-left: 3px solid #38bdf8;
  }
  .stage-detail ul { margin: 4px 0 0 0; padding-left: 16px; }
  .stage-detail li { margin-bottom: 3px; }
  .pill {
    display: inline-block; padding: 1px 5px; border-radius: 4px; font-size: 9.8px; font-weight: 700;
    margin-right: 3px;
  }
  .p-rail { background: rgba(239,68,68,0.22); color: #fca5a5; }
  .p-leg  { background: rgba(251,191,36,0.20); color: #fde047; }
  .p-jmp  { background: rgba(56,189,248,0.20); color: #7dd3fc; }
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }
  code { background: #0f172a; padding: 1px 4px; border-radius: 3px; font-size: 10.6px; color: #7dd3fc; }
</style>
</head>
<body>
<header>
  <h1>Stazione AOI PCB — Circuito Analogico IR v4 (PP-UM2 v4 · RKT6V-10K + 1µF MLCC)</h1>
  <div class="tabs">
    <button class="tab-btn active" data-tab="tab-schema">1. Schema Elettrico &amp; Simulatore</button>
    <button class="tab-btn" data-tab="tab-3d">2. Mappa Saldatura 3D PP-UM2 (28×73.5 mm)</button>
  </div>
</header>

<!-- ========================= TAB 1: SCHEMA ========================= -->
<section id="tab-schema" class="view-panel active">
  <aside id="schema-left">
    <div class="card">
      <h3>Simulazione Slitta &amp; Datasheet TCST1103</h3>
      <div class="ctrl-row">
        <label><span>Occlusione Aletta IR</span><strong id="lbl-occ" style="color:#38bdf8">0% (Libera)</strong></label>
        <input id="sl-occ" type="range" min="0" max="100" value="0" />
      </div>
      <div class="ctrl-row">
        <label><span>Trimmer Soglia V<sub>ref</sub></span><strong id="lbl-vref" style="color:#facc15">1.80 V</strong></label>
        <input id="sl-vref" type="range" min="0.50" max="2.80" step="0.02" value="1.80" />
      </div>
      <div class="ctrl-row">
        <label><span>CTR TCST1103 (@ I<sub>F</sub>=10.0 mA, Fig. 9)</span></label>
        <select id="sel-ctr">
          <option value="0.10">Minimo garantito (10% — I_C ≈ 1.00 mA)</option>
          <option value="0.19" selected>Tipico Fig. 9 @ 10mA (19% — I_C ≈ 1.90 mA)</option>
          <option value="0.24">Alto (24% — I_C ≈ 2.40 mA)</option>
          <option value="0.30">Estremo (30% — test saturazione!)</option>
        </select>
      </div>
      <div class="ctrl-row">
        <label><span>Resistenza TIA R<sub>f</sub></span></label>
        <select id="sel-rf">
          <option value="1000" selected>1 kΩ (1× CF1/4W-1K — default)</option>
          <option value="500">500 Ω (2× 1 kΩ in parallelo — anti-sat.)</option>
        </select>
      </div>
      <div class="ctrl-row">
        <label><span>Partitore V<sub>bias</sub> (= V<sub>CE</sub>)</span></label>
        <select id="sel-vbias">
          <option value="0.825" selected>0.825 V (3×10 kΩ / 10 kΩ — plateau Fig. 8)</option>
          <option value="1.100">1.100 V (2×10 kΩ / 10 kΩ — 3 resistenze)</option>
        </select>
      </div>
    </div>

    <div class="card">
      <h3>Nodi in Tempo Reale (Test Point)</h3>
      <div class="metric-grid">
        <div class="metric" style="border-color:#a855f7">
          <div class="k">V<sub>bias</sub> (P3 = V<sub>CE</sub>)</div>
          <div class="v" id="m-vbias">0.83 V</div>
        </div>
        <div class="metric" style="border-color:#f59e0b">
          <div class="k">TP1: V<sub>OUT1</sub> (Pin 1)</div>
          <div class="v" id="m-vout1">2.73 V</div>
        </div>
        <div class="metric" style="border-color:#38bdf8">
          <div class="k">TP2: V<sub>filt</sub> (Pin 6)</div>
          <div class="v" id="m-vfilt">2.73 V</div>
        </div>
        <div class="metric" style="border-color:#22c55e">
          <div class="k">TP3: D11 (Pin 7)</div>
          <div class="v" id="m-d11">LOW (0.02V)</div>
        </div>
      </div>
      <div style="font-size:11.3px; color:#94a3b8; margin-top:7px; line-height:1.45;">
        LED IR (Fig. 4): V<sub>F</sub>=1.10V, R<sub>IR</sub>=220Ω ⇒ <strong>I<sub>F</sub> = 10.0 mA</strong><br/>
        Soglie Schmitt (R<sub>h</sub>=3×10kΩ = 30kΩ):<br/>
        • Trigger ON (aletta entra): <strong id="m-vtl" style="color:#4ade80">1.68 V</strong><br/>
        • Trigger OFF (aletta esce): <strong id="m-vth" style="color:#facc15">1.93 V</strong> (ΔV<sub>H</sub> = <strong id="m-vh">248 mV</strong>)
      </div>
      <div id="sat-badge" class="badge ok">✓ Nessuna saturazione (zona lineare)</div>
    </div>

    <div class="card">
      <h3>Pinout Reale TCST1103 (Datasheet pag. 1)</h3>
      <div style="font-size:11.3px; color:#cbd5e1; line-height:1.5;">
        • <strong>Nessuna resistenza interna:</strong> R<sub>IR</sub> = 220 Ω è obbligatoria.<br/>
        • <strong>Torretta smussata (LED IR):</strong> <code>+</code> Anodo → 220 Ω; <code>E</code> Catodo → GND.<br/>
        • <strong>Torretta liscia (Detector):</strong> <code>+</code> Collettore → Pin 2 (IN1−); <code>D</code> Emettitore → GND.<br/>
        • <strong>Attenzione alla diagonale:</strong> i due <code>+</code> sono agli angoli opposti!
      </div>
    </div>
  </aside>

  <main id="schema-main">
    <div id="svg-wrap">
      <!-- SCHEMA ELETTRICO COMPLETO SVG -->
      <svg viewBox="0 0 1100 545" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <marker id="arr" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#f59e0b"/>
          </marker>
        </defs>

        <line x1="30" y1="36" x2="1045" y2="36" stroke="#ef4444" stroke-width="2.6"/>
        <text x="34" y="25" fill="#ef4444" font-size="13" font-weight="700">+3.3V (Rail alimentazione ← da Grove A6/A7 pin 3V3)</text>
        <line x1="30" y1="505" x2="1045" y2="505" stroke="#64748b" stroke-width="2.6"/>
        <text x="34" y="525" fill="#94a3b8" font-size="13" font-weight="700">GND (Massa comune ← da Grove A6/A7 pin GND · Test Point TP4)</text>

        <polyline points="1045,36 1045,316 1030,316" fill="none" stroke="#ef4444" stroke-width="2"/>
        <circle cx="1045" cy="36" r="3.5" fill="#ef4444"/>
        <polyline points="1045,505 1045,332 1030,332" fill="none" stroke="#64748b" stroke-width="2"/>
        <circle cx="1045" cy="505" r="3.5" fill="#64748b"/>

        <!-- STADIO 1: TCST1103 -->
        <rect x="30" y="54" width="235" height="432" rx="8" fill="rgba(30,41,59,0.45)" stroke="#334155" stroke-dasharray="5,4"/>
        <text x="40" y="73" fill="#38bdf8" font-size="12" font-weight="700">1. SENSORE IR (VISHAY TCST1103)</text>

        <g transform="translate(42, 376)">
          <rect x="0" y="0" width="210" height="98" rx="5" fill="#0b1120" stroke="#475569"/>
          <text x="8" y="15" fill="#94a3b8" font-size="9.5" font-weight="700">TOP VIEW REALE (smusso = lato LED)</text>
          <polygon points="28,26 178,26 178,86 22,86 22,34" fill="#1e293b" stroke="#cbd5e1" stroke-width="1.3"/>
          <rect x="86" y="26" width="28" height="60" fill="#0b1120" stroke="#64748b"/>
          <circle cx="52" cy="40" r="4" fill="#ef4444"/><text x="36" y="44" fill="#fca5a5" font-size="10" font-weight="700">+</text>
          <text x="58" y="44" fill="#cbd5e1" font-size="8.5">Anodo</text>
          <circle cx="52" cy="74" r="4" fill="#64748b"/><text x="36" y="78" fill="#cbd5e1" font-size="10" font-weight="700">E</text>
          <text x="58" y="78" fill="#94a3b8" font-size="8.5">Catodo</text>
          <circle cx="144" cy="40" r="4" fill="#64748b"/><text x="152" y="44" fill="#cbd5e1" font-size="10" font-weight="700">D</text>
          <text x="116" y="44" fill="#94a3b8" font-size="8.5">Emet.</text>
          <circle cx="144" cy="74" r="4" fill="#f59e0b"/><text x="152" y="78" fill="#fcd34d" font-size="10" font-weight="700">+</text>
          <text x="118" y="78" fill="#fcd34d" font-size="8.5">Coll.</text>
        </g>

        <line x1="82" y1="36" x2="82" y2="105" stroke="#ef4444" stroke-width="2"/>
        <rect x="71" y="105" width="22" height="58" rx="3" fill="#1e293b" stroke="#f59e0b" stroke-width="2"/>
        <text x="98" y="130" fill="#fcd34d" font-size="11.5" font-weight="700">R_IR</text>
        <text x="98" y="145" fill="#cbd5e1" font-size="11">220 Ω</text>
        <text x="98" y="160" fill="#94a3b8" font-size="9.5">(obblig.)</text>
        <text x="37" y="187" fill="#fca5a5" font-size="10.5" font-weight="600">10.0 mA</text>
        <line x1="82" y1="163" x2="82" y2="225" stroke="#e2e8f0" stroke-width="2"/>
        <polygon points="70,225 94,225 82,250" fill="#ef4444" stroke="#fca5a5" stroke-width="1.5"/>
        <line x1="70" y1="250" x2="94" y2="250" stroke="#fca5a5" stroke-width="2"/>
        <text x="38" y="232" fill="#fca5a5" font-size="10.5" font-weight="700">+ (A)</text>
        <text x="38" y="264" fill="#94a3b8" font-size="10.5" font-weight="700">E (K)</text>
        <line x1="82" y1="250" x2="82" y2="365" stroke="#64748b" stroke-width="2"/>
        <polyline points="82,365 36,365 36,505" fill="none" stroke="#64748b" stroke-width="2"/>

        <line x1="108" y1="232" x2="156" y2="232" stroke="#f59e0b" stroke-width="2" stroke-dasharray="3,2" marker-end="url(#arr)"/>
        <line x1="108" y1="244" x2="156" y2="244" stroke="#f59e0b" stroke-width="2" stroke-dasharray="3,2" marker-end="url(#arr)"/>
        <rect id="svg-fin" x="126" y="208" width="12" height="54" rx="2" fill="#22c55e" opacity="0.15" stroke="#22c55e"/>
        <text x="115" y="202" fill="#94a3b8" font-size="10">3.1 mm</text>

        <circle cx="202" cy="238" r="24" fill="#0f172a" stroke="#94a3b8" stroke-width="1.6"/>
        <line x1="192" y1="224" x2="192" y2="252" stroke="#e2e8f0" stroke-width="2.5"/>
        <line x1="192" y1="231" x2="212" y2="216" stroke="#e2e8f0" stroke-width="2"/>
        <line x1="192" y1="245" x2="212" y2="260" stroke="#e2e8f0" stroke-width="2"/>
        <polygon points="212,260 204,257 208,250" fill="#e2e8f0"/>
        <line x1="212" y1="216" x2="212" y2="198" stroke="#f59e0b" stroke-width="2.2"/>
        <line x1="212" y1="260" x2="212" y2="365" stroke="#64748b" stroke-width="2"/>
        <polyline points="212,365 256,365 256,505" fill="none" stroke="#64748b" stroke-width="2"/>
        <text x="164" y="205" fill="#fcd34d" font-size="10.5" font-weight="700">+ (Coll.)</text>
        <text x="160" y="282" fill="#cbd5e1" font-size="10.5" font-weight="700">D (Emet.)</text>

        <!-- STADIO 2: V_BIAS + TIA + C_dec -->
        <rect x="278" y="54" width="265" height="432" rx="8" fill="rgba(30,41,59,0.45)" stroke="#334155" stroke-dasharray="5,4"/>
        <text x="288" y="73" fill="#38bdf8" font-size="12" font-weight="700">2. TIA + V_BIAS + C_dec (MCP6002-A)</text>

        <line x1="316" y1="36" x2="316" y2="292" stroke="#ef4444" stroke-width="1.8"/>
        <rect x="306" y="292" width="20" height="52" rx="3" fill="#1e293b" stroke="#a855f7" stroke-width="1.8"/>
        <text id="svg-rtop" x="283" y="314" fill="#d8b4fe" font-size="10" font-weight="700">30k</text>
        <text id="svg-rtop-sub" x="281" y="328" fill="#a78bfa" font-size="8.5">(3×10k)</text>
        <line x1="316" y1="344" x2="316" y2="394" stroke="#a855f7" stroke-width="2"/>
        <circle cx="316" cy="368" r="3.5" fill="#a855f7"/>
        <rect x="306" y="394" width="20" height="48" rx="3" fill="#1e293b" stroke="#a855f7" stroke-width="1.8"/>
        <text x="283" y="422" fill="#d8b4fe" font-size="10" font-weight="700">10k</text>
        <line x1="316" y1="442" x2="316" y2="505" stroke="#64748b" stroke-width="1.8"/>

        <line x1="316" y1="368" x2="364" y2="368" stroke="#a855f7" stroke-width="1.8"/>
        <line x1="364" y1="368" x2="364" y2="418" stroke="#a855f7" stroke-width="1.8"/>
        <line x1="354" y1="418" x2="374" y2="418" stroke="#facc15" stroke-width="2.5"/>
        <line x1="354" y1="426" x2="374" y2="426" stroke="#facc15" stroke-width="2.5"/>
        <line x1="364" y1="426" x2="364" y2="505" stroke="#64748b" stroke-width="1.8"/>
        <text x="377" y="421" fill="#fef08a" font-size="10" font-weight="700">C_bias</text>
        <text x="377" y="434" fill="#fde047" font-size="9.5">100nF</text>
        <text id="svg-vbias" x="328" y="359" fill="#d8b4fe" font-size="11.5" font-weight="700">0.83V</text>

        <line x1="212" y1="198" x2="400" y2="198" stroke="#f59e0b" stroke-width="2.2"/>
        <circle cx="370" cy="198" r="3.5" fill="#f59e0b"/>
        <polyline points="364,368 382,368 382,238 400,238" fill="none" stroke="#a855f7" stroke-width="2"/>

        <polygon points="400,173 400,263 480,218" fill="#1e293b" stroke="#38bdf8" stroke-width="2.2"/>
        <text x="407" y="203" fill="#f59e0b" font-size="14" font-weight="700">−</text>
        <text x="407" y="243" fill="#a855f7" font-size="14" font-weight="700">+</text>
        <text x="381" y="191" fill="#94a3b8" font-size="10">P2</text>
        <text x="381" y="255" fill="#94a3b8" font-size="10">P3</text>
        <text x="483" y="210" fill="#94a3b8" font-size="10">P1</text>
        <text x="411" y="223" fill="#e2e8f0" font-size="10.5" font-weight="700">U1A</text>

        <line x1="436" y1="36" x2="436" y2="193" stroke="#ef4444" stroke-width="1.6"/>
        <circle cx="436" cy="36" r="3.5" fill="#ef4444"/>
        <text x="441" y="176" fill="#fca5a5" font-size="9.5" font-weight="700">P8 (+3.3V)</text>
        <line x1="436" y1="243" x2="436" y2="505" stroke="#64748b" stroke-width="1.6"/>
        <circle cx="436" cy="505" r="3.5" fill="#64748b"/>
        <text x="441" y="272" fill="#94a3b8" font-size="9.5" font-weight="700">P4 (GND)</text>

        <line x1="436" y1="86" x2="496" y2="86" stroke="#ef4444" stroke-width="1.6"/>
        <circle cx="436" cy="86" r="3" fill="#ef4444"/>
        <line x1="496" y1="86" x2="496" y2="96" stroke="#ef4444" stroke-width="1.6"/>
        <line x1="486" y1="96" x2="506" y2="96" stroke="#facc15" stroke-width="2.5"/>
        <line x1="486" y1="103" x2="506" y2="103" stroke="#facc15" stroke-width="2.5"/>
        <polyline points="496,103 496,114 528,114 528,468 436,468" fill="none" stroke="#64748b" stroke-width="1.4" stroke-dasharray="3,2"/>
        <circle cx="436" cy="468" r="3" fill="#64748b"/>
        <text x="508" y="96" fill="#fef08a" font-size="9.5" font-weight="700">C_dec</text>
        <text x="508" y="108" fill="#fde047" font-size="9">100nF</text>

        <polyline points="370,198 370,136 410,136" fill="none" stroke="#f59e0b" stroke-width="2"/>
        <rect x="410" y="125" width="58" height="22" rx="3" fill="#1e293b" stroke="#f59e0b" stroke-width="2"/>
        <text id="svg-rf" x="418" y="140" fill="#fcd34d" font-size="11.5" font-weight="700">1 kΩ</text>
        <polyline points="468,136 502,136 502,218" fill="none" stroke="#f59e0b" stroke-width="2"/>
        <circle cx="502" cy="218" r="4" fill="#f59e0b"/>
        <line x1="502" y1="218" x2="502" y2="280" stroke="#f59e0b" stroke-width="1.6"/>
        <circle cx="502" cy="283" r="5" fill="#0f172a" stroke="#f59e0b" stroke-width="2"/>
        <text x="484" y="301" fill="#f59e0b" font-size="10.5" font-weight="700">TP1</text>
        <text id="svg-vout1" x="476" y="315" fill="#fcd34d" font-size="11.5" font-weight="700">2.73V</text>

        <!-- STADIO 3: FILTRO RC -->
        <rect x="556" y="54" width="128" height="432" rx="8" fill="rgba(30,41,59,0.45)" stroke="#334155" stroke-dasharray="5,4"/>
        <text x="564" y="73" fill="#38bdf8" font-size="11.5" font-weight="700">3. FILTRO RC</text>
        <text x="564" y="88" fill="#94a3b8" font-size="10.5">fc = 15.9 Hz</text>

        <line x1="480" y1="218" x2="574" y2="218" stroke="#f59e0b" stroke-width="2.2"/>
        <rect x="574" y="207" width="56" height="22" rx="3" fill="#1e293b" stroke="#38bdf8" stroke-width="2"/>
        <text x="585" y="222" fill="#7dd3fc" font-size="11" font-weight="700">10 kΩ</text>
        <line x1="630" y1="218" x2="720" y2="218" stroke="#38bdf8" stroke-width="2.2"/>
        <circle cx="656" cy="218" r="4" fill="#38bdf8"/>
        <line x1="656" y1="218" x2="656" y2="306" stroke="#38bdf8" stroke-width="2"/>
        <line x1="642" y1="306" x2="670" y2="306" stroke="#facc15" stroke-width="2.8"/>
        <line x1="642" y1="316" x2="670" y2="316" stroke="#facc15" stroke-width="2.8"/>
        <text x="590" y="313" fill="#fef08a" font-size="11" font-weight="700">1 µF</text>
        <text x="578" y="326" fill="#fde047" font-size="8.8">MLCC non pol.</text>
        <line x1="656" y1="316" x2="656" y2="505" stroke="#64748b" stroke-width="2"/>
        <line x1="656" y1="218" x2="656" y2="160" stroke="#38bdf8" stroke-width="1.6"/>
        <circle cx="656" cy="157" r="5" fill="#0f172a" stroke="#38bdf8" stroke-width="2"/>
        <text x="643" y="143" fill="#38bdf8" font-size="10.5" font-weight="700">TP2</text>
        <text id="svg-vfilt" x="633" y="129" fill="#7dd3fc" font-size="11.5" font-weight="700">2.73V</text>

        <!-- STADIO 4: SCHMITT -->
        <rect x="698" y="54" width="212" height="432" rx="8" fill="rgba(30,41,59,0.45)" stroke="#334155" stroke-dasharray="5,4"/>
        <text x="708" y="73" fill="#38bdf8" font-size="11.5" font-weight="700">4. SCHMITT (MCP6002-B)</text>

        <polygon points="755,193 755,283 835,238" fill="#1e293b" stroke="#22c55e" stroke-width="2.2"/>
        <text x="762" y="223" fill="#38bdf8" font-size="14" font-weight="700">−</text>
        <text x="762" y="263" fill="#facc15" font-size="14" font-weight="700">+</text>
        <text x="736" y="211" fill="#94a3b8" font-size="10">P6</text>
        <text x="736" y="275" fill="#94a3b8" font-size="10">P5</text>
        <text x="838" y="230" fill="#94a3b8" font-size="10">P7</text>
        <text x="766" y="243" fill="#e2e8f0" font-size="10.5" font-weight="700">U1B</text>
        <line x1="720" y1="218" x2="755" y2="218" stroke="#38bdf8" stroke-width="2.2"/>

        <line x1="724" y1="36" x2="724" y2="335" stroke="#ef4444" stroke-width="1.8"/>
        <rect x="714" y="335" width="20" height="72" rx="3" fill="#1e293b" stroke="#facc15" stroke-width="2"/>
        <text x="698" y="425" fill="#fef08a" font-size="10.2" font-weight="700">RKT6V 10k</text>
        <line x1="724" y1="407" x2="724" y2="505" stroke="#64748b" stroke-width="1.8"/>
        <polyline points="734,371 745,371 745,258 755,258" fill="none" stroke="#facc15" stroke-width="2"/>
        <circle cx="745" cy="258" r="3.5" fill="#facc15"/>
        <text id="svg-vref" x="750" y="374" fill="#facc15" font-size="11" font-weight="700">1.80V</text>

        <polyline points="860,238 860,342 842,342" fill="none" stroke="#22c55e" stroke-width="2"/>
        <rect x="772" y="328" width="70" height="28" rx="3" fill="#1e293b" stroke="#22c55e" stroke-width="1.8"/>
        <text x="780" y="341" fill="#86efac" font-size="10" font-weight="700">Rh 30k</text>
        <text x="780" y="352" fill="#4ade80" font-size="8.5">(3×10k)</text>
        <polyline points="772,342 745,342 745,258" fill="none" stroke="#22c55e" stroke-width="1.8"/>

        <line x1="835" y1="238" x2="935" y2="238" stroke="#22c55e" stroke-width="2.5"/>
        <circle cx="860" cy="238" r="4" fill="#22c55e"/>
        <line x1="882" y1="238" x2="882" y2="178" stroke="#22c55e" stroke-width="1.6"/>
        <circle cx="882" cy="175" r="5" fill="#0f172a" stroke="#22c55e" stroke-width="2"/>
        <text x="869" y="161" fill="#4ade80" font-size="10.5" font-weight="700">TP3</text>
        <text id="svg-d11" x="862" y="146" fill="#4ade80" font-size="11.5" font-weight="700">LOW</text>

        <!-- STADIO 5: SHIELD & LED -->
        <rect x="922" y="54" width="140" height="432" rx="8" fill="rgba(30,41,59,0.55)" stroke="#38bdf8" stroke-width="1.5"/>
        <text x="932" y="73" fill="#38bdf8" font-size="11.5" font-weight="700">5. SHIELD &amp; LED</text>

        <rect x="932" y="214" width="118" height="48" rx="5" fill="#1e293b" stroke="#22c55e" stroke-width="1.8"/>
        <text x="941" y="233" fill="#86efac" font-size="11" font-weight="700">Grove D11</text>
        <text x="941" y="250" fill="#cbd5e1" font-size="10">Pin D11 ← Trigger</text>

        <rect x="932" y="286" width="118" height="62" rx="5" fill="#1e293b" stroke="#a855f7" stroke-width="1.8"/>
        <text x="941" y="305" fill="#d8b4fe" font-size="11" font-weight="700">Grove A6/A7</text>
        <text x="941" y="320" fill="#fca5a5" font-size="9.5">3V3 → Rail +3.3V</text>
        <text x="941" y="333" fill="#cbd5e1" font-size="9.5">GND → Rail GND</text>
        <text x="941" y="345" fill="#cbd5e1" font-size="9.2">A6→Verde | A7→Rosso</text>

        <line x1="958" y1="348" x2="958" y2="378" stroke="#22c55e" stroke-width="1.8"/>
        <rect x="950" y="378" width="16" height="34" rx="2" fill="#1e293b" stroke="#22c55e" stroke-width="1.5"/>
        <text x="926" y="393" fill="#86efac" font-size="9">440Ω</text>
        <text x="924" y="405" fill="#4ade80" font-size="8">2×220</text>
        <circle cx="958" cy="436" r="8" fill="#22c55e" opacity="0.88" stroke="#bbf7d0"/>
        <line x1="958" y1="444" x2="958" y2="505" stroke="#64748b" stroke-width="1.8"/>

        <line x1="1014" y1="348" x2="1014" y2="378" stroke="#ef4444" stroke-width="1.8"/>
        <rect x="1006" y="378" width="16" height="34" rx="2" fill="#1e293b" stroke="#ef4444" stroke-width="1.5"/>
        <text x="1024" y="393" fill="#fca5a5" font-size="9">440Ω</text>
        <text x="1024" y="405" fill="#f87171" font-size="8">2×220</text>
        <circle cx="1014" cy="436" r="8" fill="#ef4444" opacity="0.88" stroke="#fecaca"/>
        <line x1="1014" y1="444" x2="1014" y2="505" stroke="#64748b" stroke-width="1.8"/>
      </svg>
    </div>

    <div id="scope-wrap">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; font-size:12px;">
        <strong>Oscilloscopio Virtuale — Passaggio Slitta (con disturbo 100 Hz simulato su TP1)</strong>
        <span style="color:#94a3b8;">
          <span style="color:#f59e0b">━━ TP1 OUT1</span> &nbsp;
          <span style="color:#38bdf8">━━ TP2 V_filt (RC 15.9 Hz)</span> &nbsp;
          <span style="color:#4ade80">━━ TP3 D11 (Schmitt)</span>
        </span>
      </div>
      <canvas id="scope-canvas" width="980" height="185"></canvas>
    </div>
  </main>
</section>

<!-- ========================= TAB 2: RENDER 3D ========================= -->
<section id="tab-3d" class="view-panel">
  <div id="canvas3d"></div>
  <div id="hud3d">
    <h3>1. Punto di Vista</h3>
    <div class="btn-row">
      <button class="vbtn active" data-cam="iso">Vista 3/4 Top</button>
      <button class="vbtn" data-cam="top">Alto (Componenti)</button>
      <button class="vbtn" data-cam="bot">Sotto (Saldature)</button>
      <button class="vbtn" data-cam="side">Profilo (Piedini)</button>
    </div>

    <h3>2. Guida Saldatura — Isola per Stadio</h3>
    <div class="stage-grid" id="stageBtns">
      <button class="sbtn all active" data-stage="ALL">★ Mostra Tutti i 5 Stadi (Completo)</button>
      <button class="sbtn" data-stage="PWR">1. Alim (+3.3V / GND)</button>
      <button class="sbtn" data-stage="TIA">2. IR + TIA + V_bias</button>
      <button class="sbtn" data-stage="RC">3. Filtro RC (15.9Hz)</button>
      <button class="sbtn" data-stage="SCHMITT">4. Schmitt (Rh 30k)</button>
      <button class="sbtn all" data-stage="LEDS">5. LED Stato (A6 Verde / A7 Rosso)</button>
    </div>

    <div class="stage-detail" id="stageInfo"></div>

    <h3>3. Filtra per Tecnica di Saldatura</h3>
    <label class="chk"><input type="checkbox" id="chk-rails" checked /> <span class="pill p-rail">RAIL</span> 2 Bus filo rame nudo (Col 0 + Col 9)</label>
    <label class="chk"><input type="checkbox" id="chk-legs" checked /> <span class="pill p-leg">GAMBI</span> 22 Piste corte (piedini piegati)</label>
    <label class="chk"><input type="checkbox" id="chk-jumpers" checked /> <span class="pill p-jmp">FILI</span> 10 Ponticelli isolati dritti</label>
    <label class="chk"><input type="checkbox" id="chk-ext" checked /> Cablaggi esterni (TCST1103, 2 LED, Grove)</label>
    <label class="chk"><input type="checkbox" id="chk-labels" checked /> Etichette flottanti (lato Top)</label>
  </div>
</section>

<script type="importmap">
{ "imports": {
  "three": "https://unpkg.com/three@0.164.1/build/three.module.js",
  "three/addons/": "https://unpkg.com/three@0.164.1/examples/jsm/"
} }
</script>

<script>
// ======================== SIMULATORE CIRCUITO (TAB 1) ========================
const VDD = 3.3, V_OH = 3.28, V_OL = 0.02, VF_IR = 1.10;
const I_F = (VDD - VF_IR) / 220.0; // 10.00 mA (Datasheet Fig. 4)
const R_POT = 10000.0, R_H = 30000.0;
let d11State = false;

function updateCircuit() {
  const occ = Number(document.getElementById('sl-occ').value) / 100.0;
  const vrefPot = Number(document.getElementById('sl-vref').value);
  const ctr = Number(document.getElementById('sel-ctr').value);
  const rf = Number(document.getElementById('sel-rf').value);
  const vbias = Number(document.getElementById('sel-vbias').value);

  document.getElementById('lbl-occ').textContent = `${Math.round(occ*100)}% ` + (occ > 0.7 ? "(Aletta dentro)" : occ < 0.2 ? "(Libera)" : "(Parziale)");
  document.getElementById('lbl-vref').textContent = `${vrefPot.toFixed(2)} V`;
  document.getElementById('svg-rf').textContent = rf === 1000 ? "1 kΩ" : "500 Ω";
  document.getElementById('svg-rtop').textContent = vbias < 0.95 ? "30k" : "20k";
  document.getElementById('svg-rtop-sub').textContent = vbias < 0.95 ? "(3×10k)" : "(2×10k)";
  document.getElementById('svg-fin').setAttribute('opacity', (0.12 + 0.85 * occ).toFixed(2));

  const icOpen = I_F * ctr;
  const ic = icOpen * (1.0 - occ);
  const voutIdeal = vbias + ic * rf;
  const vout1 = Math.min(3.275, Math.max(0.02, voutIdeal));
  const vfilt = vout1;

  const alpha = vrefPot / VDD;
  const rth = Math.max(50.0, R_POT * alpha * (1.0 - alpha));
  const vTL = (vrefPot / rth + V_OL / R_H) / (1.0 / rth + 1.0 / R_H);
  const vTH = (vrefPot / rth + V_OH / R_H) / (1.0 / rth + 1.0 / R_H);

  if (!d11State && vfilt < vTL) d11State = true;
  else if (d11State && vfilt > vTH) d11State = false;

  document.getElementById('m-vbias').textContent = `${vbias.toFixed(2)} V`;
  document.getElementById('m-vout1').textContent = `${vout1.toFixed(2)} V`;
  document.getElementById('m-vfilt').textContent = `${vfilt.toFixed(2)} V`;
  document.getElementById('m-d11').textContent = d11State ? "HIGH (3.28V)" : "LOW (0.02V)";
  document.getElementById('m-d11').style.color = d11State ? "#4ade80" : "#94a3b8";
  document.getElementById('m-vtl').textContent = `${vTL.toFixed(2)} V`;
  document.getElementById('m-vth').textContent = `${vTH.toFixed(2)} V`;
  document.getElementById('m-vh').textContent = `${Math.round((vTH - vTL)*1000)} mV`;

  document.getElementById('svg-vbias').textContent = `${vbias.toFixed(2)}V`;
  document.getElementById('svg-vout1').textContent = `${vout1.toFixed(2)}V`;
  document.getElementById('svg-vfilt').textContent = `${vfilt.toFixed(2)}V`;
  document.getElementById('svg-vref').textContent = `${vrefPot.toFixed(2)}V`;
  document.getElementById('svg-d11').textContent = d11State ? "HIGH" : "LOW";
  document.getElementById('svg-d11').setAttribute('fill', d11State ? "#4ade80" : "#94a3b8");

  const badge = document.getElementById('sat-badge');
  const vOpenIdeal = vbias + icOpen * rf;
  if (vOpenIdeal >= 3.275) {
    badge.className = "badge warn";
    badge.textContent = `⚠ Saturazione TIA a luce piena (${vOpenIdeal.toFixed(2)}V → clip 3.28V): metti R_f = 500 Ω (2×1k //)!`;
  } else if (vTL <= vbias + 0.15 || vTH >= vOpenIdeal - 0.15) {
    badge.className = "badge warn";
    badge.textContent = "⚠ Soglia trimmer troppo vicina agli estremi: centra V_ref!";
  } else {
    badge.className = "badge ok";
    badge.textContent = `✓ Circuito OK (lineare ${vbias.toFixed(2)}V ↔ ${vOpenIdeal.toFixed(2)}V, ΔV_H=${Math.round((vTH-vTL)*1000)}mV)`;
  }

  drawScope(vbias, icOpen, rf, vTL, vTH);
}

function drawScope(vbias, icOpen, rf, vTL, vTH) {
  const cv = document.getElementById('scope-canvas');
  const ctx = cv.getContext('2d');
  const W = cv.width, H = cv.height;
  ctx.clearRect(0, 0, W, H);

  ctx.strokeStyle = "#1e293b"; ctx.lineWidth = 1;
  for (let v = 0; v <= 3.5; v += 0.5) {
    const y = H - 18 - (v / 3.6) * (H - 30);
    ctx.beginPath(); ctx.moveTo(40, y); ctx.lineTo(W - 10, y); ctx.stroke();
    ctx.fillStyle = "#64748b"; ctx.font = "10px monospace";
    ctx.fillText(v.toFixed(1) + "V", 6, y + 3);
  }
  const toY = v => H - 18 - (v / 3.6) * (H - 30);

  ctx.fillStyle = "rgba(250, 204, 21, 0.08)";
  ctx.fillRect(40, toY(vTH), W - 50, toY(vTL) - toY(vTH));
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = "#facc15";
  ctx.beginPath(); ctx.moveTo(40, toY(vTH)); ctx.lineTo(W - 10, toY(vTH)); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(40, toY(vTL)); ctx.lineTo(W - 10, toY(vTL)); ctx.stroke();
  ctx.setLineDash([]);

  const N = 500, T_tot = 0.250, dt = T_tot / N, tau = 0.010;
  let vf = Math.min(3.275, vbias + icOpen * rf);
  let state = false;
  const ptsOut1 = [], ptsFilt = [], ptsD11 = [];

  for (let i = 0; i < N; i++) {
    const t = i * dt;
    let occT = 0;
    if (t > 0.060 && t <= 0.068) occT = (t - 0.060) / 0.008;
    else if (t > 0.068 && t <= 0.175) occT = 1.0;
    else if (t > 0.175 && t <= 0.183) occT = 1.0 - (t - 0.175) / 0.008;

    const ripple = 0.08 * Math.sin(2 * Math.PI * 100 * t) * (1.0 - 0.7 * occT);
    const v1 = Math.min(3.275, Math.max(0.02, vbias + icOpen * (1.0 - occT) * rf + ripple));
    vf += (v1 - vf) * (dt / tau);
    if (!state && vf < vTL) state = true;
    else if (state && vf > vTH) state = false;

    const x = 40 + (i / (N - 1)) * (W - 50);
    ptsOut1.push([x, toY(v1)]);
    ptsFilt.push([x, toY(vf)]);
    ptsD11.push([x, toY(state ? 3.28 : 0.02)]);
  }

  function plot(pts, col, lw) {
    ctx.strokeStyle = col; ctx.lineWidth = lw;
    ctx.beginPath();
    pts.forEach((p, idx) => idx ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]));
    ctx.stroke();
  }
  plot(ptsOut1, "#f59e0b", 1.5);
  plot(ptsFilt, "#38bdf8", 2.2);
  plot(ptsD11,  "#4ade80", 2.2);

  ctx.fillStyle = "#94a3b8"; ctx.font = "10.5px sans-serif";
  ctx.fillText("0 ms", 40, H - 4);
  ctx.fillText("60 ms (Aletta entra)", 40 + 0.24*(W-50), H - 4);
  ctx.fillText("175 ms (Aletta esce)", 40 + 0.70*(W-50), H - 4);
  ctx.fillText("250 ms", W - 46, H - 4);
}

['sl-occ', 'sl-vref', 'sel-ctr', 'sel-rf', 'sel-vbias'].forEach(id =>
  document.getElementById(id).addEventListener('input', updateCircuit)
);
updateCircuit();
</script>

<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

let initialized3D = false;
let scene, camera, renderer, controls, extGroup, labelGroup;
const trackItems = []; // { mesh, stage, kind }
let activeStage = 'ALL';

const STAGE_DOCS = {
  ALL: `<strong>Ordine consigliato di saldatura (DRC 100% OK):</strong>
    <ul>
      <li>Monta prima zoccolo DIP-8, resistenze, condensatori, trimmer e header; piega i gambi sul retro per bloccarli.</li>
      <li>Usa i 5 pulsanti sopra (<strong>1 → 5</strong>) nella vista <strong>"Sotto (Saldature)"</strong> per saldare uno stadio alla volta senza errori!</li>
      <li>Sul lato Sotto vedi i <strong>60 piedini passanti</strong> + la <strong>serigrafia specchiata dritta</strong> con coordinate <code>(col, riga)</code> e nomi componenti.</li>
    </ul>`,
  PWR: `<strong>Stadio 1 — Alimentazione (+3.3V &amp; GND):</strong>
    <ul>
      <li><span class="pill p-rail">RAIL</span> Filo rame nudo lungo <strong>Col 0</strong> <code>(0,2)→(0,19)</code> = <strong>+3.3V</strong>.</li>
      <li><span class="pill p-rail">RAIL</span> Filo rame nudo lungo <strong>Col 9</strong> <code>(9,2)→(9,25)</code> = <strong>GND</strong>.</li>
      <li><span class="pill p-leg">GAMBI</span> <code>(0,6)-(1,6)</code>, <code>(6,7)-(6,10)</code>, <code>(8,7)-(9,7)</code>, linea masse <code>(3,17)-(2,18)-(2,20)-(5,20)-(5,21)-(9,21)</code>.</li>
      <li><span class="pill p-jmp">FILI</span> 4 ponticelli dritti: <code>(0,7)→(6,7)</code>, <code>(0,19)→(5,19)</code> (RKT6V), <code>(5,4)→(9,4)</code>, <code>(3,13)→(3,17)</code>.</li>
    </ul>`,
  TIA: `<strong>Stadio 2 — Sensore IR + TIA (U1A) + V_bias:</strong>
    <ul>
      <li><span class="pill p-leg">GAMBI</span> <code>R_IR</code>→<code>J2</code>: <code>(3,5)-(3,4)</code> · <code>J2</code>→<code>R_f</code>: <code>(4,4)-(4,6)</code>.</li>
      <li><span class="pill p-leg">GAMBI</span> <code>OUT1</code>: <code>P1(3,10)-(4,10)-(4,9)-(5,8)TP1</code> + ramo sotto zoccolo <code>(4,10)-(4,14)</code>.</li>
      <li><span class="pill p-leg">GAMBI</span> Serie <code>V_bias 30k</code>: <code>(1,9)-(2,9)</code>, <code>(2,12)-(1,12)</code>, nodo <code>V_bias (1,15)-(3,15)</code>.</li>
      <li><span class="pill p-jmp">FILI</span> 2 ponticelli corti: <code>IN1− (4,6)→P2(3,11)</code> e <code>V_bias P3(3,12)→(3,15)</code>.</li>
    </ul>`,
  RC: `<strong>Stadio 3 — Filtro RC Passa-Basso (15.9 Hz):</strong>
    <ul>
      <li><span class="pill p-leg">GAMBI</span> <code>R_filt (4,17)→TP2(5,16)→(5,12)→P6(6,12)</code> (passa pulito tra le 2 file del DIP-8!).</li>
      <li><span class="pill p-leg">GAMBI</span> <code>(5,17)→(7,17)</code> su <code>C_filt 1µF MLCC</code> (non polarizzato, passo 5 mm: <code>(7,17)</code>↔<code>(9,17)</code> GND!).</li>
      <li><strong>Zero ponticelli isolati</strong> in questo stadio!</li>
    </ul>`,
  SCHMITT: `<strong>Stadio 4 — Comparatore Schmitt (U1B + Rh 30k):</strong>
    <ul>
      <li><span class="pill p-leg">GAMBI</span> Linea <code>D11</code>: <code>J1(7,2)-(7,5)-TP3(8,5)</code> e <code>(7,5)-(7,8)</code>.</li>
      <li><span class="pill p-leg">GAMBI</span> Serie <code>Rh 30k</code>: <code>(7,11)-(8,10)</code>, <code>(8,13)-(7,12)</code> · <code>IN2+</code>: <code>P5(6,13)-(6,15)-(7,15)</code>.</li>
      <li><span class="pill p-jmp">FILI</span> 2 ponticelli corti: <code>OUT2 P7(6,11)→(7,8)</code> e <code>IN2+ (7,15)→(7,20)</code> (cursore RKT6V dritto su Col 7!).</li>
    </ul>`,
  LEDS: `<strong>Stadio 5 — LED di Stato (A6 Verde / A7 Rosso):</strong>
    <ul>
      <li><span class="pill p-jmp">FILI</span> 2 fili isolati dritti paralleli lungo il lato sx: <code>A6 (1,2)→(1,21)</code> e <code>A7 (2,2)→(2,23)</code>.</li>
      <li><span class="pill p-leg">GAMBI</span> Coppie <code>2×220Ω</code>: <code>(4,21)-(4,22)</code>, <code>(7,22)-(7,25)</code> (Verde) · <code>(5,23)-(5,24)</code>, <code>(8,24)-(8,25)</code> (Rosso).</li>
      <li>Catodo comune <code>J3(9,25)</code> già saldato sul Rail GND!</li>
    </ul>`
};

function applyVisibility() {
  const showRails   = document.getElementById('chk-rails').checked;
  const showLegs    = document.getElementById('chk-legs').checked;
  const showJumpers = document.getElementById('chk-jumpers').checked;
  trackItems.forEach(item => {
    const kindOk = (item.kind === 'rail' && showRails) ||
                   (item.kind === 'solder' && showLegs) ||
                   (item.kind === 'jumper' && showJumpers);
    const stageOk = (activeStage === 'ALL' || item.stage === activeStage);
    item.mesh.visible = kindOk && stageOk;
  });
  document.getElementById('stageInfo').innerHTML = STAGE_DOCS[activeStage];
}

function init3D() {
  if (initialized3D) return;
  initialized3D = true;

  const container = document.getElementById('canvas3d');
  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b1120);

  camera = new THREE.PerspectiveCamera(40, container.clientWidth / container.clientHeight, 0.5, 1000);
  camera.position.set(58, 62, 68);

  renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setSize(container.clientWidth, container.clientHeight);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  container.appendChild(renderer.domElement);

  controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 2, 0);
  controls.update();

  scene.add(new THREE.AmbientLight(0xffffff, 0.85));
  const dl1 = new THREE.DirectionalLight(0xffffff, 0.95); dl1.position.set(60, 120, 70); scene.add(dl1);
  const dl2 = new THREE.DirectionalLight(0x93c5fd, 0.75); dl2.position.set(-60, -110, -40); scene.add(dl2);

  // --- MILLEFORI PP-UM2 (28.0 x 73.5 x 1.6 mm, 10 col x 27 righe, passo 2.54 mm) ---
  const PITCH = 2.54;
  const BW = 28.0, BL = 73.5, BT = 1.6;
  const COLS = 10, ROWS = 27;

  function gridPos(c, r) {
    return [(c - (COLS - 1) / 2) * PITCH, (r - (ROWS - 1) / 2) * PITCH];
  }

  // --- TEXTURE LATO TOP (Coordinate + Rail + Etichette stampate sul PCB) ---
  const topCv = document.createElement('canvas');
  topCv.width = 560; topCv.height = 1470;
  const tctx = topCv.getContext('2d');
  tctx.fillStyle = "#166534";
  tctx.fillRect(0, 0, 560, 1470);
  // Bande rail discrete
  tctx.fillStyle = "rgba(239,68,68,0.16)";
  tctx.fillRect(28, 120, 38, 860);
  tctx.fillStyle = "rgba(148,163,184,0.16)";
  tctx.fillRect(494, 120, 38, 1210);

  tctx.fillStyle = "rgba(255,255,255,0.72)";
  tctx.font = "bold 18px monospace";
  tctx.textAlign = "center";
  for (let c = 0; c < COLS; c++) {
    const [gx, _] = gridPos(c, 0);
    const px = (gx / BW + 0.5) * 560;
    tctx.fillText(String(c), px, 21);
    tctx.fillText(String(c), px, 1460);
  }
  tctx.textAlign = "left";
  for (let r = 0; r < ROWS; r += 2) {
    const [_, gz] = gridPos(0, r);
    const pz = (gz / BL + 0.5) * 1470;
    tctx.fillText(String(r), 4, pz + 6);
  }
  tctx.fillStyle = "#fca5a5"; tctx.font = "bold 19px sans-serif";
  tctx.fillText("+3.3V", 12, 74);
  tctx.fillStyle = "#e2e8f0";
  tctx.fillText("GND", 498, 74);

  // --- TEXTURE LATO BOTTOM (SALDATURE): Coordinate + Sagome componenti + Pin P1..P8 dritti! ---
  const botCv = document.createElement('canvas');
  botCv.width = 560; botCv.height = 1470;
  const bctx = botCv.getContext('2d');
  bctx.fillStyle = "#124e2e";
  bctx.fillRect(0, 0, 560, 1470);

  // Helper mappatura (c, r) -> pixel su botCv (face -Y di Three.js: X uguale, Z invertito!)
  function bXY(c, r) {
    const [gx, gz] = gridPos(c, r);
    return [(gx / BW + 0.5) * 560, (0.5 - gz / BL) * 1470];
  }
  // Bande rail sul lato saldature
  const [rx0, ry0] = bXY(0, 19); const [, ry1] = bXY(0, 2);
  bctx.fillStyle = "rgba(239,68,68,0.18)";
  bctx.fillRect(rx0 - 20, ry0 - 15, 40, (ry1 - ry0) + 30);
  const [gx0, gy0] = bXY(9, 25); const [, gy1] = bXY(9, 2);
  bctx.fillStyle = "rgba(148,163,184,0.18)";
  bctx.fillRect(gx0 - 20, gy0 - 15, 40, (gy1 - gy0) + 30);

  // Sagome fantasma dei componenti principali sul lato saldature (cosi' li riconosci subito da sotto!)
  function drawBotBox(c0, r0, c1, r1, label, strokeCol = "rgba(255,255,255,0.45)") {
    const [x0, y0] = bXY(c0, r1);
    const [x1, y1] = bXY(c1, r0);
    bctx.strokeStyle = strokeCol; bctx.lineWidth = 2.5;
    bctx.setLineDash([6, 4]);
    bctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
    bctx.setLineDash([]);
    bctx.fillStyle = strokeCol;
    bctx.font = "bold 17px sans-serif";
    bctx.textAlign = "center";
    bctx.fillText(label, (x0 + x1) / 2, (y0 + y1) / 2 + 6);
  }
  drawBotBox(2.6, 9.6, 6.4, 13.4, "U1 MCP6002", "rgba(56,189,248,0.85)");
  drawBotBox(4.8, 18.7, 7.3, 21.3, "RKT6V 10k", "rgba(250,204,21,0.85)");
  drawBotBox(6.9, 16.4, 9.1, 17.6, "1µF MLCC", "rgba(250,204,21,0.85)");
  drawBotBox(0.5, 5.6, 2.5, 15.4, "V_bias 30k", "rgba(216,180,254,0.7)");
  drawBotBox(6.6, 7.6, 8.4, 15.4, "Rh 30k", "rgba(134,239,172,0.7)");
  drawBotBox(0.6, 20.6, 8.4, 24.4, "LED 440Ω (V / R)", "rgba(252,165,165,0.65)");

  // Numerazione pin P1..P8 dell'MCP6002 vista da sotto!
  bctx.font = "bold 15px monospace"; bctx.fillStyle = "#38bdf8"; bctx.textAlign = "center";
  [[3,10,"P1"],[3,11,"P2"],[3,12,"P3"],[3,13,"P4"],[6,10,"P8"],[6,11,"P7"],[6,12,"P6"],[6,13,"P5"]].forEach(([c,r,t]) => {
    const [px, py] = bXY(c + (c === 3 ? -0.68 : 0.68), r);
    bctx.fillText(t, px, py + 5);
  });
  // Pinout triangolare RKT6V-10K sul lato saldature
  bctx.fillStyle = "#facc15"; bctx.font = "bold 13px monospace"; bctx.textAlign = "center";
  const [twX, twY] = bXY(7, 20); bctx.fillText("W", twX + 16, twY + 5);

  // Numeri colonne & righe sul lato Bottom (cosi' saldi seguendo le coordinate!)
  bctx.fillStyle = "rgba(255,255,255,0.78)";
  bctx.font = "bold 18px monospace"; bctx.textAlign = "center";
  for (let c = 0; c < COLS; c++) {
    const [px, _] = bXY(c, 0);
    bctx.fillText(String(c), px, 22);
    bctx.fillText(String(c), px, 1460);
  }
  bctx.textAlign = "left";
  for (let r = 0; r < ROWS; r += 2) {
    const [_, py] = bXY(0, r);
    bctx.fillText(String(r), 4, py + 6);
  }
  bctx.fillStyle = "#fca5a5"; bctx.font = "bold 18px sans-serif";
  bctx.fillText("+3.3V", 12, 1415);
  bctx.fillStyle = "#e2e8f0";
  bctx.fillText("GND", 498, 1415);

  const sideMat = new THREE.MeshStandardMaterial({ color: 0x14532d, roughness: 0.7 });
  const topMat  = new THREE.MeshStandardMaterial({ map: new THREE.CanvasTexture(topCv), roughness: 0.6 });
  const botMat  = new THREE.MeshStandardMaterial({ map: new THREE.CanvasTexture(botCv), roughness: 0.6 });
  const board = new THREE.Mesh(
    new THREE.BoxGeometry(BW, BT, BL),
    [sideMat, sideMat, topMat, botMat, sideMat, sideMat]
  );
  scene.add(board);

  // Piazzole rame (Bottom) & Fori passanti
  const padGeo = new THREE.CylinderGeometry(0.84, 0.84, 0.08, 10);
  const padMat = new THREE.MeshStandardMaterial({ color: 0xd97706, metalness: 0.8, roughness: 0.3 });
  const holeGeo = new THREE.CylinderGeometry(0.42, 0.42, BT + 0.16, 8);
  const holeMat = new THREE.MeshBasicMaterial({ color: 0x0b1120 });

  const padInst = new THREE.InstancedMesh(padGeo, padMat, COLS * ROWS);
  const holeInst = new THREE.InstancedMesh(holeGeo, holeMat, COLS * ROWS);
  const dummy = new THREE.Object3D();
  let idx = 0;
  for (let c = 0; c < COLS; c++) {
    for (let r = 0; r < ROWS; r++) {
      const [x, z] = gridPos(c, r);
      dummy.position.set(x, -BT / 2 - 0.04, z);
      dummy.updateMatrix(); padInst.setMatrixAt(idx, dummy.matrix);
      dummy.position.set(x, 0, z);
      dummy.updateMatrix(); holeInst.setMatrixAt(idx, dummy.matrix);
      idx++;
    }
  }
  scene.add(padInst, holeInst);

  // 2 Fori M3 fissaggio colonna (Ø3.2 mm, interasse 63.5 mm)
  const m3HoleMat = new THREE.MeshBasicMaterial({ color: 0x0b1120 });
  const m3RingMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.7, roughness: 0.3 });
  for (const mr of [0.5, 25.5]) {
    const [mx, mz] = gridPos(4.5, mr);
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, BT + 0.25, 20), m3HoleMat);
    hole.position.set(mx, 0, mz);
    const ringT = new THREE.Mesh(new THREE.RingGeometry(1.65, 2.65, 24), m3RingMat);
    ringT.rotation.x = -Math.PI / 2; ringT.position.set(mx, BT / 2 + 0.04, mz);
    const ringB = new THREE.Mesh(new THREE.RingGeometry(1.65, 2.65, 24), m3RingMat);
    ringB.rotation.x = Math.PI / 2; ringB.position.set(mx, -BT / 2 - 0.04, mz);
    scene.add(hole, ringT, ringB);
  }

  // --- HELPER PIEDINO PASSANTE + CONO DI STAGNO (visibile girando la millefori!) ---
  const leadSilverMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.92, roughness: 0.18 });
  const leadGoldMat   = new THREE.MeshStandardMaterial({ color: 0xfbbf24, metalness: 0.92, roughness: 0.2 });
  const solderMat     = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.88, roughness: 0.22 });
  const solderConeGeo = new THREE.CylinderGeometry(0.30, 0.82, 0.72, 10);

  function addThroughPin(c, r, topY = BT / 2 + 1.0, botProtrude = 2.2, isGold = false, radius = 0.28) {
    const [x, z] = gridPos(c, r);
    const botY = -BT / 2 - botProtrude;
    const len = topY - botY;
    const pin = new THREE.Mesh(
      isGold ? new THREE.BoxGeometry(radius * 2.1, len, radius * 2.1) : new THREE.CylinderGeometry(radius, radius, len, 8),
      isGold ? leadGoldMat : leadSilverMat
    );
    pin.position.set(x, (topY + botY) / 2, z);
    // Cono di stagno sulla piazzola Bottom
    const cone = new THREE.Mesh(solderConeGeo, solderMat);
    cone.rotation.x = Math.PI; // punta verso il basso (-Y)
    cone.position.set(x, -BT / 2 - 0.36, z);
    scene.add(pin, cone);
  }

  // --- HELPER ETICHETTE 3D (compatte, chiare, non sovrapposte) ---
  labelGroup = new THREE.Group();
  function addLabel(text, x, y, z, color = "#e2e8f0", scale = 10.2) {
    const cv = document.createElement('canvas');
    cv.width = 300; cv.height = 60;
    const cx = cv.getContext('2d');
    cx.fillStyle = "rgba(15,23,42,0.88)";
    cx.fillRect(3, 6, 294, 48);
    cx.strokeStyle = color; cx.lineWidth = 3;
    cx.strokeRect(3, 6, 294, 48);
    cx.fillStyle = color; cx.font = "bold 23px -apple-system, sans-serif";
    cx.textAlign = "center"; cx.fillText(text, 150, 38);
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(cv), transparent: true }));
    sp.position.set(x, y, z);
    sp.scale.set(scale, scale * 0.21, 1);
    labelGroup.add(sp);
  }
  scene.add(labelGroup);

  // --- HELPER RESISTORE THT 1/4W CON PIEDINI PASSANTI ---
  function addResistor(c1, r1, c2, r2, bands) {
    const [x1, z1] = gridPos(c1, r1);
    const [x2, z2] = gridPos(c2, r2);
    const mx = (x1 + x2) / 2, mz = (z1 + z2) / 2;
    const dx = x2 - x1, dz = z2 - z1;
    const len = Math.hypot(dx, dz);
    const ang = Math.atan2(dx, dz);

    const g = new THREE.Group();
    const body = new THREE.Mesh(
      new THREE.CylinderGeometry(1.12, 1.12, 5.8, 14),
      new THREE.MeshStandardMaterial({ color: 0xd6b588, roughness: 0.6 })
    );
    body.rotation.x = Math.PI / 2;
    body.position.set(0, 2.2, 0);
    g.add(body);

    bands.forEach((bcol, bi) => {
      const bm = new THREE.Mesh(
        new THREE.CylinderGeometry(1.15, 1.15, 0.6, 14),
        new THREE.MeshStandardMaterial({ color: bcol, roughness: 0.4 })
      );
      bm.rotation.x = Math.PI / 2;
      bm.position.set(0, 2.2, -1.75 + bi * 1.15);
      g.add(bm);
    });

    for (const s of [-1, 1]) {
      const hLead = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, len / 2, 8), leadSilverMat);
      hLead.rotation.x = Math.PI / 2;
      hLead.position.set(0, 2.2, s * len / 4);
      g.add(hLead);
    }
    g.position.set(mx, BT / 2, mz);
    g.rotation.y = ang;
    scene.add(g);

    // Piedini passanti fino a 2.2 mm sotto la scheda + cono di stagno!
    addThroughPin(c1, r1, BT / 2 + 2.2, 2.1, false, 0.26);
    addThroughPin(c2, r2, BT / 2 + 2.2, 2.1, false, 0.26);
  }

  // --- HELPER PIN HEADER CON PIEDINI DORATI PASSANTI ---
  function addHeader(pinsList, colorHex = 0x0f172a) {
    const plastMat = new THREE.MeshStandardMaterial({ color: colorHex, roughness: 0.5 });
    pinsList.forEach(([c, r]) => {
      const [x, z] = gridPos(c, r);
      const b = new THREE.Mesh(new THREE.BoxGeometry(2.48, 2.5, 2.48), plastMat);
      b.position.set(x, BT / 2 + 1.25, z);
      scene.add(b);
      addThroughPin(c, r, BT / 2 + 7.5, 2.5, true, 0.30);
    });
  }

  // --- 1. HEADERS J1, J2, J3 ---
  addHeader([[0,2],[1,2],[2,2],[7,2],[9,2]]);
  addHeader([[3,4],[4,4],[5,4]], 0x334155);
  addHeader([[7,25],[8,25],[9,25]], 0x334155);
  const [j1x, j1z] = gridPos(1, 2);
  addLabel("J1 Grove", j1x, BT / 2 + 10.5, j1z, "#d8b4fe", 8.5);
  const [j2x, j2z] = gridPos(4, 4);
  addLabel("J2 TCST", j2x, BT / 2 + 10.2, j2z, "#f59e0b", 8.0);
  const [j3x, j3z] = gridPos(8, 25);
  addLabel("J3 LED", j3x + 2, BT / 2 + 10.2, j3z, "#fca5a5", 8.0);

  // --- 2. ZOCCOLO DIP-8 + MCP6002-I/P + TUTTI E 8 I PIEDINI PASSANTI! ---
  const [ux, uz] = gridPos(4.5, 11.5);
  const sock = new THREE.Mesh(
    new THREE.BoxGeometry(8.2, 3.0, 10.2),
    new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.5 })
  );
  sock.position.set(ux, BT / 2 + 1.5, uz);
  const ic = new THREE.Mesh(
    new THREE.BoxGeometry(6.6, 3.2, 9.4),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.35 })
  );
  ic.position.set(ux, BT / 2 + 4.2, uz);
  const notch = new THREE.Mesh(
    new THREE.CylinderGeometry(0.9, 0.9, 0.4, 12),
    new THREE.MeshStandardMaterial({ color: 0x94a3b8 })
  );
  notch.position.set(ux, BT / 2 + 5.8, uz - 4.0);
  scene.add(sock, ic, notch);
  for (const r of [10, 11, 12, 13]) {
    addThroughPin(3, r, BT / 2 + 1.5, 2.6, false, 0.28); // Pin 1..4
    addThroughPin(6, r, BT / 2 + 1.5, 2.6, false, 0.28); // Pin 8..5
  }
  addLabel("MCP6002 (P1 ↑sx)", ux, BT / 2 + 9.5, uz, "#38bdf8", 11.5);

  // --- 3. CONDENSATORI CERAMICI 100 nF + PIEDINI PASSANTI + ETICHETTE ---
  function addCeramicCap(c1, r1, c2, r2, lbl) {
    const [x1, z1] = gridPos(c1, r1);
    const [x2, z2] = gridPos(c2, r2);
    const horiz = (r1 === r2);
    const cx = (x1 + x2) / 2, cz = (z1 + z2) / 2;
    const cap = new THREE.Mesh(
      new THREE.BoxGeometry(horiz ? 4.4 : 2.0, 4.2, horiz ? 2.0 : 4.4),
      new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.35 })
    );
    cap.position.set(cx, BT / 2 + 3.0, cz);
    scene.add(cap);
    addThroughPin(c1, r1, BT / 2 + 1.5, 2.2, false, 0.25);
    addThroughPin(c2, r2, BT / 2 + 1.5, 2.2, false, 0.25);
    addLabel(lbl, cx, BT / 2 + 7.2, cz, "#fef08a", 8.8);
  }
  addCeramicCap(6, 7, 8, 7, "C_dec 100nF");
  addCeramicCap(3, 15, 3, 17, "C_bias 100nF");

  // --- 4. CONDENSATORE 1 uF MLCC NON POLARIZZATO (FG28X5R1H105KRT06, passo 5 mm = 2 fori!) ---
  const [e1x, e1z] = gridPos(7, 17);
  const [e2x, e2z] = gridPos(9, 17);
  const ex = (e1x + e2x) / 2, ez = (e1z + e2z) / 2;
  const mlcc1u = new THREE.Mesh(
    new THREE.BoxGeometry(5.5, 5.5, 3.0),
    new THREE.MeshStandardMaterial({ color: 0xeab308, roughness: 0.32 })
  );
  mlcc1u.position.set(ex, BT / 2 + 3.6, ez);
  scene.add(mlcc1u);
  addThroughPin(7, 17, BT / 2 + 1.5, 2.5, false, 0.26); // V_filt (non polarizzato!)
  addThroughPin(9, 17, BT / 2 + 1.5, 2.2, false, 0.26); // GND (non polarizzato!)
  addLabel("C_filt 1µF MLCC", ex + 1.5, BT / 2 + 9.2, ez, "#fef08a", 10.6);

  // --- 5. TRIMMER ORIZZONTALE RKT6V-10K (pinout triangolare 5x5 mm = 2x2 fori!) ---
  // Pin 1 VDD = (5,19), Pin 2 Wiper = (7,20), Pin 3 GND = (5,21)
  const [tx, tz] = gridPos(6.0, 20.0);
  const trimBase = new THREE.Mesh(
    new THREE.BoxGeometry(6.5, 3.8, 6.8),
    new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.5 })
  );
  trimBase.position.set(tx, BT / 2 + 2.2, tz);
  const rotor = new THREE.Mesh(
    new THREE.CylinderGeometry(2.1, 2.1, 1.2, 20),
    new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.35 })
  );
  rotor.position.set(tx, BT / 2 + 4.3, tz);
  const slot1 = new THREE.Mesh(new THREE.BoxGeometry(2.8, 0.3, 0.55), new THREE.MeshBasicMaterial({ color: 0x0f172a }));
  slot1.position.set(tx, BT / 2 + 4.95, tz);
  const slot2 = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.3, 2.8), new THREE.MeshBasicMaterial({ color: 0x0f172a }));
  slot2.position.set(tx, BT / 2 + 4.95, tz);
  scene.add(trimBase, rotor, slot1, slot2);
  addThroughPin(5, 19, BT / 2 + 1.2, 2.6, false, 0.28); // Pin 1 VDD
  addThroughPin(7, 20, BT / 2 + 1.2, 2.6, false, 0.28); // Pin 2 Wiper (IN2+)
  addThroughPin(5, 21, BT / 2 + 1.2, 2.6, false, 0.28); // Pin 3 GND
  addLabel("RKT6V 10kΩ", tx, BT / 2 + 8.6, tz, "#facc15", 9.8);

  // --- 6. TUTTE E 14 LE RESISTENZE + ETICHETTE RAGGRUPPATE ---
  const R220 = [0xef4444, 0xef4444, 0x78350f, 0xd97706];
  const R1K  = [0x78350f, 0x111827, 0xef4444, 0xd97706];
  const R10K = [0x78350f, 0x111827, 0xf97316, 0xd97706];

  addResistor(0, 5, 3, 5, R220);   // R_IR 220Ω
  addLabel("R_IR 220Ω", ...[gridPos(1.5, 5)[0], BT / 2 + 5.8, gridPos(1.5, 5)[1]], "#fca5a5", 8.8);

  addResistor(4, 6, 4, 9, R1K);    // R_f 1kΩ
  addLabel("R_f 1kΩ", ...[gridPos(4, 7.5)[0], BT / 2 + 5.8, gridPos(4, 7.5)[1]], "#fcd34d", 8.2);

  // Blocco V_bias 30kΩ (3x10k) -> ETICHETTA UNICA!
  addResistor(1, 6,  1, 9,  R10K);
  addResistor(2, 9,  2, 12, R10K);
  addResistor(1, 12, 1, 15, R10K);
  addLabel("V_bias 30kΩ (3×10k)", ...[gridPos(1.2, 10.5)[0] - 2.5, BT / 2 + 6.4, gridPos(1.2, 10.5)[1]], "#d8b4fe", 11.8);

  // R_b4 10kΩ (parte bassa partitore V_bias)
  addResistor(2, 15, 2, 18, R10K);
  addLabel("R_b4 10kΩ", ...[gridPos(1.5, 16.5)[0] - 2.0, BT / 2 + 5.6, gridPos(1.5, 16.5)[1]], "#c084fc", 8.5);

  // R_filt 10kΩ
  addResistor(4, 14, 4, 17, R10K);
  addLabel("R_filt 10kΩ", ...[gridPos(4, 15.5)[0], BT / 2 + 5.6, gridPos(4, 15.5)[1]], "#7dd3fc", 8.8);

  // Blocco Rh 30kΩ (3x10k) -> ETICHETTA UNICA!
  addResistor(7, 8,  7, 11, R10K);
  addResistor(8, 10, 8, 13, R10K);
  addResistor(7, 12, 7, 15, R10K);
  addLabel("Rh 30kΩ (3×10k)", ...[gridPos(7.8, 11.5)[0] + 2.5, BT / 2 + 6.4, gridPos(7.8, 11.5)[1]], "#86efac", 11.0);

  // Coppia LED Verde 440Ω (2x220) -> ETICHETTA UNICA!
  addResistor(1, 21, 4, 21, R220);
  addResistor(4, 22, 7, 22, R220);
  addLabel("LED-V 440Ω (2×220)", ...[gridPos(3.2, 21.4)[0], BT / 2 + 5.8, gridPos(3.2, 21.4)[1]], "#4ade80", 11.2);

  // Coppia LED Rosso 440Ω (2x220) -> ETICHETTA UNICA!
  addResistor(2, 23, 5, 23, R220);
  addResistor(5, 24, 8, 24, R220);
  addLabel("LED-R 440Ω (2×220)", ...[gridPos(5.2, 23.6)[0], BT / 2 + 5.8, gridPos(5.2, 23.6)[1]], "#f87171", 11.2);

  // --- 7. 4 TEST POINT DORATI PASSANTI ---
  const tpDefs = [
    ["TP1 OUT1",   5, 8,  0xf59e0b],
    ["TP2 V_filt", 5, 16, 0x38bdf8],
    ["TP3 D11",    8, 5,  0x4ade80],
    ["TP4 GND",    9, 21, 0x94a3b8],
  ];
  tpDefs.forEach(([lbl, c, r, col]) => {
    const [x, z] = gridPos(c, r);
    const base = new THREE.Mesh(new THREE.BoxGeometry(2.3, 2.5, 2.3), new THREE.MeshStandardMaterial({ color: 0x111827 }));
    base.position.set(x, BT / 2 + 1.25, z);
    scene.add(base);
    addThroughPin(c, r, BT / 2 + 9.2, 2.5, true, 0.30);
    addLabel(lbl, x, BT / 2 + 11.6, z, "#" + col.toString(16).padStart(6, '0'), 8.8);
  });

  // --- 8. PISTE CATALOGATE LATO SALDATURE (2 RAIL NUDO + 22 GAMBI PIEGATI) ---
  const netColors = {
    VDD: 0xef4444, GND: 0x94a3b8, NET_IR_ANODE: 0xf97316, NET_IN1_M: 0xf59e0b,
    NET_OUT1: 0xfbbf24, NET_VB1: 0xc084fc, NET_VB2: 0xc084fc, NET_VBIAS: 0xa855f7,
    NET_VFILT: 0x38bdf8, NET_OUT2: 0x22c55e, NET_RH1: 0x4ade80, NET_RH2: 0x4ade80,
    NET_IN2_P: 0xfacc15, NET_LG_MID: 0x22c55e, NET_LED_G: 0x16a34a,
    NET_LR_MID: 0xf87171, NET_LED_R: 0xdc2626, NET_A6: 0x22c55e, NET_A7: 0xef4444
  };
  const bottomTracks = [
    ["PWR",     "rail",   "VDD",          [[0,2], [0,19]]],
    ["PWR",     "solder", "VDD",          [[0,6], [1,6]]],
    ["PWR",     "solder", "VDD",          [[6,7], [6,10]]],
    ["PWR",     "rail",   "GND",          [[9,2], [9,25]]],
    ["PWR",     "solder", "GND",          [[8,7], [9,7]]],
    ["PWR",     "solder", "GND",          [[3,17], [3,18], [2,18], [2,20], [5,20], [5,21], [9,21]]],
    ["TIA",     "solder", "NET_IR_ANODE", [[3,4], [3,5]]],
    ["TIA",     "solder", "NET_IN1_M",    [[4,4], [4,6]]],
    ["TIA",     "solder", "NET_OUT1",     [[3,10], [4,10], [4,9], [5,9], [5,8]]],
    ["TIA",     "solder", "NET_OUT1",     [[4,10], [4,14]]],
    ["TIA",     "solder", "NET_VB1",      [[1,9], [2,9]]],
    ["TIA",     "solder", "NET_VB2",      [[2,12], [1,12]]],
    ["TIA",     "solder", "NET_VBIAS",    [[1,15], [3,15]]],
    ["RC",      "solder", "NET_VFILT",    [[4,17], [5,17], [5,16], [5,12], [6,12]]],
    ["RC",      "solder", "NET_VFILT",    [[5,17], [7,17]]],
    ["SCHMITT", "solder", "NET_OUT2",     [[7,2], [7,5], [8,5]]],
    ["SCHMITT", "solder", "NET_OUT2",     [[7,5], [7,8]]],
    ["SCHMITT", "solder", "NET_RH1",      [[7,11], [7,10], [8,10]]],
    ["SCHMITT", "solder", "NET_RH2",      [[8,13], [8,12], [7,12]]],
    ["SCHMITT", "solder", "NET_IN2_P",    [[6,13], [6,15], [7,15]]],
    ["LEDS",    "solder", "NET_LG_MID",   [[4,21], [4,22]]],
    ["LEDS",    "solder", "NET_LED_G",    [[7,22], [7,25]]],
    ["LEDS",    "solder", "NET_LR_MID",   [[5,23], [5,24]]],
    ["LEDS",    "solder", "NET_LED_R",    [[8,24], [8,25]]],
  ];

  bottomTracks.forEach(([stage, kind, net, ptsGrid]) => {
    const grp = new THREE.Group();
    const isRail = (kind === 'rail');
    const col = netColors[net] || 0xd97706;
    const rad = isRail ? 0.56 : 0.38;
    const mat = new THREE.MeshStandardMaterial({
      color: col, metalness: isRail ? 0.85 : 0.65, roughness: isRail ? 0.22 : 0.35
    });
    for (let i = 0; i < ptsGrid.length - 1; i++) {
      const [x1, z1] = gridPos(ptsGrid[i][0], ptsGrid[i][1]);
      const [x2, z2] = gridPos(ptsGrid[i+1][0], ptsGrid[i+1][1]);
      const len = Math.hypot(x2 - x1, z2 - z1);
      const seg = new THREE.Mesh(new THREE.CylinderGeometry(rad, rad, len, 10), mat);
      seg.position.set((x1 + x2) / 2, -BT / 2 - (isRail ? 0.55 : 0.42), (z1 + z2) / 2);
      seg.rotation.z = Math.PI / 2;
      seg.rotation.y = -Math.atan2(z2 - z1, x2 - x1);
      grp.add(seg);
    }
    scene.add(grp);
    trackItems.push({ mesh: grp, stage, kind });
  });

  // --- 9. 10 PONTICELLI ISOLATI ORTOGONALI (ZERO DIAGONALI DISORDINATE!) ---
  const jumpers = [
    ["PWR",     "VDD",       [[0,7],  [6,7]],                -2.6],
    ["PWR",     "VDD",       [[0,19], [5,19]],               -2.6],
    ["PWR",     "GND",       [[5,4],  [9,4]],                -2.6],
    ["PWR",     "GND",       [[3,13], [3,17]],               -2.5],
    ["TIA",     "NET_IN1_M", [[4,6],  [3,6],  [3,11]],       -2.8],
    ["TIA",     "NET_VBIAS", [[3,12], [3,15]],               -3.2],
    ["SCHMITT", "NET_OUT2",  [[6,11], [6,8],  [7,8]],        -2.8],
    ["SCHMITT", "NET_IN2_P", [[7,15], [7,20]],               -2.8],
    ["LEDS",    "NET_A6",    [[1,2],  [1,21]],               -3.9],
    ["LEDS",    "NET_A7",    [[2,2],  [2,23]],               -4.5],
  ];
  jumpers.forEach(([stage, net, wpts, yOff]) => {
    const grp = new THREE.Group();
    const yBase = -BT / 2 - 0.5;
    const yFly  = -BT / 2 + yOff;
    const pts3 = [];
    const [sx, sz] = gridPos(wpts[0][0], wpts[0][1]);
    pts3.push(new THREE.Vector3(sx, yBase, sz));
    wpts.forEach(([c, r]) => {
      const [x, z] = gridPos(c, r);
      pts3.push(new THREE.Vector3(x, yFly, z));
    });
    const [ex, ez] = gridPos(wpts[wpts.length - 1][0], wpts[wpts.length - 1][1]);
    pts3.push(new THREE.Vector3(ex, yBase, ez));

    const mat = new THREE.MeshStandardMaterial({ color: netColors[net], roughness: 0.42 });
    for (let i = 0; i < pts3.length - 1; i++) {
      const a = pts3[i], b = pts3[i+1];
      const v = new THREE.Vector3().subVectors(b, a);
      const len = v.length();
      const cyl = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.36, len, 8), mat);
      cyl.position.copy(a).addScaledVector(v, 0.5);
      cyl.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v.clone().normalize());
      grp.add(cyl);
      if (i > 0 && i < pts3.length - 1) {
        const elbow = new THREE.Mesh(new THREE.SphereGeometry(0.37, 8, 8), mat);
        elbow.position.copy(a);
        grp.add(elbow);
      }
    }
    scene.add(grp);
    trackItems.push({ mesh: grp, stage, kind: 'jumper' });
  });

  // --- 10. CABLAGGI ESTERNI (TCST1103, 2 LED entrambi a GND, 2 Grove) ---
  extGroup = new THREE.Group();
  function addWire3D(pts, col, rad = 0.42) {
    const curve = new THREE.CatmullRomCurve3(pts.map(p => new THREE.Vector3(...p)));
    extGroup.add(new THREE.Mesh(
      new THREE.TubeGeometry(curve, 24, rad, 8, false),
      new THREE.MeshStandardMaterial({ color: col, roughness: 0.45 })
    ));
  }

  const gA6 = new THREE.Mesh(new THREE.BoxGeometry(9.0, 6.0, 3.0), new THREE.MeshStandardMaterial({ color: 0xf8fafc }));
  gA6.position.set(-7.5, 6, -54);
  const gD11 = new THREE.Mesh(new THREE.BoxGeometry(9.0, 6.0, 3.0), new THREE.MeshStandardMaterial({ color: 0xf8fafc }));
  gD11.position.set(8.5, 6, -54);
  extGroup.add(gA6, gD11);
  addLabel("Grove A6/A7 (4 fili)", -8.5, 13, -54, "#d8b4fe", 13.0);
  addLabel("Grove D11 (Trigger)",   8.5, 13, -54, "#4ade80", 13.0);

  const [j1_3v, j1z2] = gridPos(0, 2);
  const [j1_a6]  = gridPos(1, 2);
  const [j1_a7]  = gridPos(2, 2);
  const [j1_d11] = gridPos(7, 2);
  const [j1_gnd] = gridPos(9, 2);
  addWire3D([[j1_3v,  5.5, j1z2], [-11, 8, -42], [-10.5, 6, -53]], 0xef4444);
  addWire3D([[j1_gnd, 5.5, j1z2], [  2, 9, -42], [ -8.5, 6, -53]], 0x475569);
  addWire3D([[j1_a6,  5.5, j1z2], [ -7, 7, -42], [ -6.5, 6, -53]], 0x22c55e);
  addWire3D([[j1_a7,  5.5, j1z2], [ -4, 7, -42], [ -4.5, 6, -53]], 0xf97316);
  addWire3D([[j1_d11, 5.5, j1z2], [  7, 7, -42], [  8.5, 6, -53]], 0xfacc15);

  // Forcella Vishay TCST1103
  const fMat = new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.35 });
  const fx = 34, fz = -22;
  const forkBase = new THREE.Mesh(new THREE.BoxGeometry(11.9, 3.1, 6.3), fMat);
  forkBase.position.set(fx, 1.55, fz);
  const forkL = new THREE.Mesh(new THREE.BoxGeometry(4.4, 7.7, 6.3), fMat);
  forkL.position.set(fx - 3.75, 6.95, fz);
  const forkR = new THREE.Mesh(new THREE.BoxGeometry(4.4, 7.7, 6.3), fMat);
  forkR.position.set(fx + 3.75, 6.95, fz);
  const bevel = new THREE.Mesh(new THREE.BoxGeometry(0.4, 7.5, 6.4), new THREE.MeshStandardMaterial({ color: 0xef4444 }));
  bevel.position.set(fx - 6.0, 6.95, fz);
  extGroup.add(forkBase, forkL, forkR, bevel);
  addLabel("TCST1103 (+/E | D/+)", fx, 16, fz, "#f59e0b", 13.8);

  const [j2_led, j2z2] = gridPos(3, 4);
  const [j2_col] = gridPos(4, 4);
  const [j2_gnd] = gridPos(5, 4);
  addWire3D([[j2_led, 5.5, j2z2], [14, 7, j2z2 - 2], [fx - 3.8, 1, fz - 1.3]], 0xef4444);
  addWire3D([[j2_col, 5.5, j2z2], [15, 6, j2z2],     [fx + 3.8, 1, fz + 1.3]], 0xf59e0b);
  addWire3D([[j2_gnd, 5.5, j2z2], [16, 4, j2z2 + 2], [fx - 3.8, 1, fz + 1.3]], 0x64748b);
  addWire3D([[fx - 3.8, 1, fz + 1.3], [fx, 0.4, fz], [fx + 3.8, 1, fz - 1.3]], 0x64748b);

  // 2 LED esterni (entrambi con GND!)
  const lG = new THREE.Mesh(new THREE.SphereGeometry(2.5, 16, 16), new THREE.MeshStandardMaterial({ color: 0x22c55e, emissive: 0x14532d }));
  lG.position.set(-7, 4, 52);
  const lR = new THREE.Mesh(new THREE.SphereGeometry(2.5, 16, 16), new THREE.MeshStandardMaterial({ color: 0xef4444, emissive: 0x7f1d1d }));
  lR.position.set(7, 4, 52);
  extGroup.add(lG, lR);
  addLabel("LED Verde (A6)", -9, 10, 52, "#4ade80", 11.2);
  addLabel("LED Rosso (A7)",  9, 10, 52, "#f87171", 11.2);

  const [j3_g, j3z2] = gridPos(7, 25);
  const [j3_r] = gridPos(8, 25);
  const [j3_k] = gridPos(9, 25);
  addWire3D([[j3_g, 5.5, j3z2], [0,  6, 42], [-7.8, 4, 50]], 0x22c55e);
  addWire3D([[j3_r, 5.5, j3z2], [8,  6, 42], [ 6.2, 4, 50]], 0xef4444);
  addWire3D([[j3_k, 5.5, j3z2], [11, 3, 43], [ 7.8, 3, 50]], 0x64748b);
  addWire3D([[7.8,  3, 50],     [ 0, 2, 48], [-6.2, 3, 50]], 0x64748b);

  scene.add(extGroup);

  // --- CONTROLLI TELECAMERA, STADI & FILTRI ---
  document.querySelectorAll('#hud3d .vbtn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('#hud3d .vbtn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const m = btn.dataset.cam;
      controls.target.set(0, 1, 0);
      if (m === 'iso')  { camera.position.set(58, 62, 68); labelGroup.visible = document.getElementById('chk-labels').checked; }
      if (m === 'top')  { camera.position.set(0.05, 112, 0.5); labelGroup.visible = document.getElementById('chk-labels').checked; }
      if (m === 'bot')  { camera.position.set(0.05, -108, 0.5); labelGroup.visible = false; } // Vista pulita da sotto (usa serigrafia Bottom!)
      if (m === 'side') { camera.position.set(82, 4, 10); labelGroup.visible = document.getElementById('chk-labels').checked; }
      controls.update();
    });
  });

  document.querySelectorAll('#stageBtns .sbtn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('#stageBtns .sbtn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      activeStage = btn.dataset.stage;
      applyVisibility();
    });
  });

  ['chk-rails', 'chk-legs', 'chk-jumpers'].forEach(id =>
    document.getElementById(id).addEventListener('change', applyVisibility)
  );
  document.getElementById('chk-ext').addEventListener('change', e => extGroup.visible = e.target.checked);
  document.getElementById('chk-labels').addEventListener('change', e => labelGroup.visible = e.target.checked);

  applyVisibility();

  window.addEventListener('resize', () => {
    if (!container.clientWidth) return;
    camera.aspect = container.clientWidth / container.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(container.clientWidth, container.clientHeight);
  });

  (function animate() {
    requestAnimationFrame(animate);
    controls.update();
    renderer.render(scene, camera);
  })();
}

// Tab switching
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.view-panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(btn.dataset.tab).classList.add('active');
    if (btn.dataset.tab === 'tab-3d') {
      init3D();
      setTimeout(() => window.dispatchEvent(new Event('resize')), 50);
    }
  });
});
</script>
</body>
</html>
"""

def generate_viewer(out_html: Path | None = None, open_browser: bool = True) -> Path:
    """Write the standalone interactive HTML circuit viewer and optionally open it."""
    target = Path(out_html) if out_html is not None else OUT_HTML
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(HTML_CONTENT, encoding="utf-8")
    print(f"[OK] Visualizzatore circuito v4 (PP-UM2) generato -> {target}")
    if open_browser:
        webbrowser.open(target.as_uri())
    return target


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate interactive PP-UM2 v4 IR circuit viewer HTML.")
    ap.add_argument("--out", type=Path, default=None, help="Output HTML file path.")
    ap.add_argument("--no-browser", action="store_true", help="Do not launch a web browser.")
    args = ap.parse_args()
    generate_viewer(out_html=args.out, open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
