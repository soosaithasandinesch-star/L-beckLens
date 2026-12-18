# -*- coding: utf-8 -*-
"""
Lübeck Lens – Digitaler Stadtführer für die Hansestadt Lübeck
=============================================================
Streamlit-Web-App im Smartphone-Look mit 5 Hauptansichten:

  1. Start        – Hauptmenü mit Foto-Erkennung & Routenplaner
  2. Kamera       – KI-Erkennung (Teachable Machine, mit Demo-Fallback)
  3. Ergebnis     – Detailansicht der erkannten Sehenswürdigkeit
  4. Routenplaner – Individuelle Tour nach Zeit / Distanz / Interessen
  5. Deine Tour   – Karte (folium), Kennzahlen & Zeitplan

Start:      streamlit run app.py
Modelle:    ./model/keras_model.h5  +  ./model/labels.txt
            (Google Teachable Machine Export "Keras" – ohne die Dateien
             läuft die App automatisch im Demo-Modus: "Holstentor · 94 %")
"""

import base64
import io
import math
import re
from datetime import datetime, timedelta
from pathlib import Path
import os
import requests

import streamlit as st
from PIL import Image, ImageOps

# --------------------------------------------------------------------------
# Grundeinstellungen
# --------------------------------------------------------------------------
st.set_page_config(
    page_title="Lübeck Lens – Lübeck entdecken",
    page_icon="🏰",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# Farben des Design-Konzepts
C = {
    "blau":      "#1B4965",   # Hanseatisches Dunkelblau (primär)
    "blau_dunkel": "#0F3D5E",
    "sand":      "#F4E3C1",   # Warmes Sandbeige (sekundär)
    "sand_hell": "#EFE6D5",
    "rot":       "#A62639",   # Backsteinrot (Akzent)
    "bg":        "#F8F9FA",   # Helles Off-White
    "gruen":     "#2E9E5B",
    "gold":      "#E9C46A",
}

MODEL_DIR = Path(__file__).resolve().parent / "model"

# --------------------------------------------------------------------------
# Eingebettete SVG-Icons (lucide-icons, inline – keine externen Dateien)
# --------------------------------------------------------------------------
SVG_CAMERA = (
    '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round"><path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"/><circle cx="12" cy="13" r="3"/></svg>'
)
SVG_PIN = (
    '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round"><path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/></svg>'
)
SVG_STAR = (
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87L18.18 21 12 17.77 5.82 21 7 14.14l-5-4.87 6.91-1.01L12 2z"/></svg>'
)

# Stilisierte Silhouette: Holstentor mit Doppelturm + Treppengiebel (Gold/Beige)
SVG_HOLSTENTOR = """
<svg class="skyline" viewBox="0 0 340 96" xmlns="http://www.w3.org/2000/svg" aria-label="Silhouette Holstentor">
  <g fill="#E9C46A" opacity="0.95">
    <!-- linker Turm -->
    <path d="M62 92 L62 34 Q62 30 66 30 L104 30 Q108 30 108 34 L108 92 Z"/>
    <path d="M60 32 L85 6 L110 32 Z"/>
    <!-- rechter Turm -->
    <path d="M232 92 L232 34 Q232 30 236 30 L274 30 Q278 30 278 34 L278 92 Z"/>
    <path d="M230 32 L255 6 L280 32 Z"/>
    <!-- Mitteltafel mit Treppengiebel -->
    <path d="M108 92 L108 52 L132 52 L132 44 L156 44 L156 38 L184 38 L184 44 L208 44 L208 52 L232 52 L232 92 Z"/>
    <!-- Zinnen -->
    <rect x="112" y="86" width="8" height="6"/><rect x="126" y="86" width="8" height="6"/>
    <rect x="206" y="86" width="8" height="6"/><rect x="220" y="86" width="8" height="6"/>
    <rect x="66" y="86" width="8" height="6"/><rect x="80" y="86" width="8" height="6"/>
    <rect x="94" y="86" width="8" height="6"/>
    <rect x="236" y="86" width="8" height="6"/><rect x="250" y="86" width="8" height="6"/>
    <rect x="264" y="86" width="8" height="6"/>
  </g>
  <!-- Turmfenster -->
  <g fill="#0F3D5E" opacity="0.85">
    <rect x="81" y="40" width="8" height="12" rx="4"/><rect x="81" y="58" width="8" height="12" rx="4"/>
    <rect x="251" y="40" width="8" height="12" rx="4"/><rect x="251" y="58" width="8" height="12" rx="4"/>
  </g>
  <!-- Torbogen -->
  <path d="M156 92 L156 72 Q170 58 184 72 L184 92 Z" fill="#0F3D5E" opacity="0.9"/>
</svg>
"""

# --------------------------------------------------------------------------
# Custom CSS: Smartphone-Layout, Karten, Badges, Navigation
# --------------------------------------------------------------------------
def inject_css() -> None:
    st.markdown(
        """
<style>
/* ---------- Grundgerüst: zentrierter Smartphone-Container ---------- */
html, body, [data-testid="stAppViewContainer"] { background: #E9ECF0; }
.stApp { background: #F8F9FA; }

section.main > div.block-container {
    max-width: 560px !important;
    margin: 0 auto !important;
    padding: 0.6rem 0.9rem 7.5rem 0.9rem !important;
}

/* Streamlit-Chrome ausblenden */
#MainMenu, header[data-testid="stHeader"], footer {visibility: hidden; height: 0 !important;}
section[data-testid="stSidebar"] {display: none !important;}
[data-testid="stDecoration"] {display: none !important;}
[data-testid="stStatusWidget"] {display: none !important;}

* { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto,
    "Helvetica Neue", Arial, sans-serif; }

/* ---------- Typografie ---------- */
h1, h2, h3 { color: #0F3D5E; letter-spacing: .2px; }
p { color: #3F4A54; line-height: 1.55; }

/* ---------- Header (Start) ---------- */
.app-header {
  background: linear-gradient(165deg, #0F3D5E 0%, #1B4965 78%);
  border-radius: 22px;
  padding: 26px 22px 18px 22px;
  color: #fff;
  box-shadow: 0 10px 26px rgba(15,61,94,.28);
  overflow: hidden;
}
.app-header .brand { font-size: 34px; font-weight: 800; letter-spacing: 6px; margin: 0; color:#fff; }
.app-header .brand-sub { color: #E9C46A; font-weight: 600; letter-spacing: 2px;
  text-transform: uppercase; font-size: 12px; margin: 4px 0 0 0; }
.app-header .skyline { width: 82%; display:block; margin: 12px auto 0 auto; }
.gold-line { height: 3px; width: 64px; background: #E9C46A; border-radius: 2px; margin: 14px 0 4px 0; }

/* ---------- Kopfzeilen anderer Ansichten ---------- */
.page-head { background: #1B4965; border-radius: 18px; padding: 12px 14px;
  display: flex; align-items: center; gap: 10px; margin-bottom: 14px;
  box-shadow: 0 6px 16px rgba(15,61,94,.22); }
.page-head h2 { color: #fff; font-size: 19px; font-weight: 700; margin: 0; }
.page-head .ph-sub { color: #BCD2E8; font-size: 12px; margin: 2px 0 0 0; }

/* ---------- Menü-Karten (Start) ---------- */
.menu-card {
  height: 92px; box-sizing: border-box; border-radius: 20px; padding: 16px;
  display: flex; align-items: center; gap: 15px; margin: 14px 0 6px 0;
  box-shadow: 0 8px 20px rgba(15,61,94,.10); position: relative; overflow: hidden;
}
.menu-card.sand  { background: linear-gradient(135deg, #F4E3C1, #EFE6D5); border: 1px solid #E7D5AE; }
.menu-card.light { background: #FFFFFF; border: 1px solid #E7EBEF; }
.mc-icon {
  width: 54px; height: 54px; min-width: 54px; border-radius: 16px;
  display: flex; align-items: center; justify-content: center; color: #fff;
  box-shadow: 0 6px 14px rgba(15,61,94,.18);
}
.mc-icon.rot  { background: linear-gradient(140deg, #B83B3B, #A62639); }
.mc-icon.blau { background: linear-gradient(140deg, #1B4965, #0F3D5E); }
.mc-title { font-size: 17px; font-weight: 800; color: #0F3D5E; }
.mc-sub   { font-size: 12.5px; color: #6B7682; margin-top: 2px; }
.mc-arrow { margin-left: auto; color: #1B4965; font-size: 20px; font-weight: 700; }

/* Unsichtbarer Streamlit-Button entfällt – Karten sind echte <a>-Links */
a.menu-card { text-decoration: none; display: flex; }

/* ---------- Badges ---------- */
.badge {
  display: inline-flex; align-items: center; gap: 8px; padding: 7px 16px;
  border-radius: 999px; font-size: 13.5px; font-weight: 700;
}
.badge.gruen { background: #E4F5EA; color: #217A43; border: 1px solid #BFE6CC; }
.badge .dot { width: 10px; height: 10px; border-radius: 50%; background: #2E9E5B;
  box-shadow: 0 0 0 4px rgba(46,158,91,.18); }
.badge.demo { background: #FDF3E0; color: #A8700F; border: 1px solid #F0DDB4; }

/* ---------- Ergebnis-Foto ---------- */
.result-photo {
  width: 100%; border-radius: 22px; box-shadow: 0 10px 24px rgba(15,61,94,.18);
  display: block;
}
.conf-wrap { display: flex; justify-content: center; margin: -16px 0 6px 0; position: relative; z-index: 3; }
.badge.conf { background: #2E9E5B; color: #fff; box-shadow: 0 6px 16px rgba(46,158,91,.4);
  font-size: 14px; padding: 8px 18px; }

/* ---------- Inhalt Karten ---------- */
.info-card {
  background: #FFFFFF; border-radius: 18px; padding: 16px 18px;
  box-shadow: 0 6px 16px rgba(15,61,94,.08); border: 1px solid #EDF0F3;
  margin: 12px 0;
}
.info-card.sand { background: linear-gradient(150deg,#F4E3C1,#EFE6D5); border:1px solid #E7D5AE; }
.info-card h3 { margin: 0 0 2px 0; font-size: 21px; }
.info-card .sub { color: #A62639; font-weight: 700; font-size: 13px; letter-spacing: .4px; }
.info-card p.desc { font-size: 13.5px; margin: 10px 0 0 0; }

/* ---------- "In der Nähe" ---------- */
.near-title { font-size: 13px; font-weight: 800; color: #1B4965; text-transform: uppercase;
  letter-spacing: 1px; margin: 18px 0 8px 2px; }
.near-item {
  display: flex; align-items: center; gap: 12px; background: #fff;
  border-radius: 14px; padding: 10px 14px; margin-bottom: 8px;
  border: 1px solid #EDF0F3; box-shadow: 0 3px 8px rgba(15,61,94,.05);
}
.near-emoji { width: 38px; height: 38px; min-width: 38px; border-radius: 11px;
  background: #EFE6D5; display: flex; align-items: center; justify-content: center;
  font-size: 19px; }
.near-name { font-weight: 700; color: #0F3D5E; font-size: 14px; }
.near-dist { margin-left: auto; color: #A62639; font-weight: 800; font-size: 12.5px;
  background: #F8E9EA; padding: 4px 10px; border-radius: 999px; white-space: nowrap; }

/* ---------- Buttons global ---------- */
.stButton > button {
  border-radius: 14px !important; font-weight: 700 !important;
  transition: all .15s ease;
}
div[data-testid="stVerticalBlock"]:has(.anchor-submit) button[kind="primary"],
div[data-testid="stVerticalBlock"]:has(.anchor-submit) button[data-testid="stBaseButton-primary"] {
  background: linear-gradient(140deg, #1B4965, #0F3D5E); color: #fff;
  width: 100%; height: 50px; font-size: 15.5px; border: none;
  box-shadow: 0 8px 18px rgba(15,61,94,.30); border-radius: 16px !important;
}
div[data-testid="stVerticalBlock"]:has(.anchor-blue) button[kind="primary"],
div[data-testid="stVerticalBlock"]:has(.anchor-blue) button[data-testid="stBaseButton-primary"] {
  background: linear-gradient(140deg, #1B4965, #0F3D5E); color: #fff; width: 100%;
  height: 48px; font-size: 15px; border: none; border-radius: 16px !important;
  box-shadow: 0 8px 18px rgba(15,61,94,.28);
}

/* ---------- Interessen-Pills ---------- */
div[data-testid="stVerticalBlock"]:has(.anchor-pill) { margin-bottom: -4px; }
div[data-testid="stVerticalBlock"]:has(.anchor-pill) button {
  border-radius: 999px !important; font-size: 12.5px !important; font-weight: 700 !important;
  padding: 4px 10px !important; width: 100%; height: 36px;
}
div[data-testid="stVerticalBlock"]:has(.anchor-pill) button[kind="secondary"],
div[data-testid="stVerticalBlock"]:has(.anchor-pill) button[data-testid="stBaseButton-secondary"] {
  background: #fff; color: #3F4A54; border: 1.5px solid #D8DEE4;
}
div[data-testid="stVerticalBlock"]:has(.anchor-pill) button[kind="primary"],
div[data-testid="stVerticalBlock"]:has(.anchor-pill) button[data-testid="stBaseButton-primary"] {
  background: linear-gradient(140deg, #B83B3B, #A62639); color: #fff;
  border: 1.5px solid #A62639; box-shadow: 0 5px 12px rgba(166,38,57,.30);
}

/* ---------- Kennzahlen ---------- */
.kpi-row { display: flex; gap: 10px; margin: 12px 0 4px 0; }
.kpi {
  flex: 1; background: #fff; border-radius: 16px; padding: 12px 6px; text-align: center;
  border: 1px solid #EDF0F3; box-shadow: 0 5px 12px rgba(15,61,94,.06);
}
.kpi .val { font-size: 18px; font-weight: 800; color: #1B4965; }
.kpi .lab { font-size: 10.5px; color: #8792A0; text-transform: uppercase; letter-spacing: .6px;
  margin-top: 3px; font-weight: 700; }

/* ---------- Stopp-Liste / Zeitplan ---------- */
.stop-row {
  display: flex; align-items: center; gap: 12px; background: #fff;
  border-radius: 15px; padding: 11px 14px; margin-bottom: 8px;
  border: 1px solid #EDF0F3; box-shadow: 0 3px 8px rgba(15,61,94,.05);
}
.stop-num {
  width: 30px; height: 30px; min-width: 30px; border-radius: 50%;
  background: linear-gradient(140deg, #1B4965, #0F3D5E); color: #fff;
  font-weight: 800; font-size: 14px; display: flex; align-items: center;
  justify-content: center; box-shadow: 0 4px 10px rgba(15,61,94,.25);
}
.stop-name { font-weight: 700; color: #0F3D5E; font-size: 14px; }
.stop-dur  { font-size: 11.5px; color: #8792A0; margin-top: 1px; }
.stop-time { margin-left: auto; color: #A62639; font-weight: 800; font-size: 14px;
  background: #F8E9EA; padding: 5px 11px; border-radius: 999px; white-space: nowrap; }

/* ---------- Merkzettel ---------- */
.merk-row {
  display: flex; align-items: center; gap: 12px; background: #fff;
  border-radius: 15px; padding: 12px 14px; margin-bottom: 9px;
  border: 1px solid #EDF0F3; box-shadow: 0 4px 10px rgba(15,61,94,.06);
}
.merk-empty {
  text-align: center; padding: 34px 20px; background: #fff; border-radius: 18px;
  border: 1.5px dashed #D8DEE4; color: #8792A0;
}

/* ---------- Slider / Inputs ---------- */
[data-testid="stSlider"] { padding-top: 2px; }
label[data-testid="stWidgetLabel"] p { font-size: 13px; font-weight: 700; color: #0F3D5E !important; }

/* ---------- Untere Navigationsleiste (st.bottom) ---------- */
div[data-testid="stBottomBlockContainer"] {
  background: #FFFFFF; border-top: 1px solid #E4E9EE;
  box-shadow: 0 -6px 20px rgba(15,61,94,.08);
  padding: 8px 14px calc(8px + env(safe-area-inset-bottom));
}
div[data-testid="stBottomBlockContainer"] > div > div { max-width: 402px; margin: 0 auto; }
div[data-testid="stBottomBlockContainer"] .stButton > button {
  border-radius: 999px !important; height: 44px; font-size: 13px !important;
  font-weight: 700 !important; width: 100%;
}
div[data-testid="stBottomBlockContainer"] button[kind="secondary"],
div[data-testid="stBottomBlockContainer"] button[data-testid="stBaseButton-secondary"] {
  background: #F1F4F7; color: #5B6673; border: none;
}
div[data-testid="stBottomBlockContainer"] button[kind="primary"],
div[data-testid="stBottomBlockContainer"] button[data-testid="stBaseButton-primary"] {
  background: linear-gradient(140deg, #1B4965, #0F3D5E); color: #fff;
  box-shadow: 0 6px 14px rgba(15,61,94,.30);
}

/* ---------- L-beckLens Feinschliff ---------- */
.app-header {
  background:
    radial-gradient(circle at 88% 12%, rgba(233,196,106,.22), transparent 30%),
    linear-gradient(155deg, #0B344F 0%, #1B4965 72%, #285C72 100%);
  border: 1px solid rgba(233,196,106,.28);
}
.app-header .brand {
  letter-spacing: 1px;
  font-size: clamp(29px, 8vw, 36px);
}
.menu-card {
  min-height: 104px;
  transition: transform .18s ease, box-shadow .18s ease;
}
.menu-card:active { transform: scale(.985); }
.info-card { line-height: 1.55; }
.stButton > button { min-height: 44px; }
@media (min-width: 700px) {
  section.main > div.block-container {
    max-width: 760px !important;
    padding-top: 1.5rem !important;
  }
}
@media (max-width: 420px) {
  section.main > div.block-container {
    padding-left: .65rem !important;
    padding-right: .65rem !important;
  }
  .app-header { padding: 22px 18px 16px; }
}

/* ---------- Sonstiges ---------- */
.hint { font-size: 12px; color: #8792A0; }
.section-label { font-size: 12px; font-weight: 800; color: #1B4965;
  text-transform: uppercase; letter-spacing: 1.2px; margin: 16px 0 8px 2px; }
hr.sep { border: none; border-top: 1px solid #E7EBEF; margin: 16px 0; }
</style>
""",
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------
# Sehenswürdigkeiten-Datenbank (Positionen, Kategorien, Beschreibungen)
# --------------------------------------------------------------------------
SIGHTS = {
    "Holstentor": {
        "emoji": "🏰", "lat": 53.8660, "lon": 10.6825, "dauer": 35,
        "kategorien": ["Backsteingotik", "Aussichtspunkte"],
        "untertitel": "Tor zur Hansestadt · 15. Jh.",
        "beschreibung": (
            "Das Holstentor, 1464 bis 1478 errichtet, ist das berühmteste "
            "Wahrzeichen Lübecks und zählt zum UNESCO-Welterbe der Altstadt. "
            "Die mächtigen Doppeltürme aus Backstein, deren Südseite heute "
            "sichtbar schief steht, bildeten zusammen mit dem Burgtor den "
            "westlichen Teil der mittelalterlichen Stadtbefestigung. "
            "Im Inneren beherbergt es das Museum für Stadtgeschichte mit "
            "der berühmten Kanone und einem detailgetreuen Modell der "
            "Hansestadt aus der Zeit um 1600."
        ),
        "nah": [("Museum Behnhaus", "🖼️", 120), ("St. Petri Kirche", "⛪", 280),
                 ("Salzspeicher", "🧂", 350)],
    },
    "St. Marien": {
        "emoji": "⛪", "lat": 53.8667, "lon": 10.6872, "dauer": 30,
        "kategorien": ["Backsteingotik"],
        "untertitel": "Hauptkirche der Hansestadt · 13. Jh.",
        "beschreibung": (
            "Die Marienkirche (1251–1310) gilt als Mutterkirche der "
            "Backsteingotik und Vorbild für über 70 Kirchen der Ostseeregion. "
            "Ihre Türme sind 124,95 Meter hoch und prägen die berühmte "
            "fünftürmige Silhouette der Stadt. In der Totentanzkapelle "
            "erinnert die 1463 gemalte Tafel an die Vergänglichkeit; die bei "
            "dem Bombenangriff 1942 zerstörten Glocken liegen bis heute am "
            "Boden des Südturms – als Mahnmal gegen den Krieg."
        ),
        "nah": [("Rathaus", "🏛️", 150), ("Buddenbrookhaus", "📚", 240),
                 ("Marktplatz", "🛍️", 160)],
    },
    "Buddenbrookhaus": {
        "emoji": "📚", "lat": 53.8655, "lon": 10.6878, "dauer": 40,
        "kategorien": ["Museen"],
        "untertitel": "Literaturmuseum der Buddenbrooks · 1758",
        "beschreibung": (
            "In dem Haus Mengstraße 4 spielte Thomas Manns Roman "
            "„Buddenbrooks“, für den er 1929 den Nobelpreis erhielt. Die "
            "Familie Mann lebte hier von 1841 an mehrere Generationen lang; "
            "die heutige Dauerausstellung verbindet die fiktive "
            "Kaufmannsfamilie mit dem realen Leben der Lübecker "
            "Großbürgertums. Ein Stockwerk höher widmet sich das Heinrich- "
            "und Thomas-Mann-Zentrum dem Werk beider Brüder."
        ),
        "nah": [("St. Marien", "⛪", 240), ("Buchhandlung Weiland", "📖", 90),
                 ("Marktplatz", "🛍️", 200)],
    },
    "Salzspeicher": {
        "emoji": "🧂", "lat": 53.8658, "lon": 10.6838, "dauer": 15,
        "kategorien": ["Backsteingotik", "Gassen & Höfe"],
        "untertitel": "Historische Speicherzeile · 16.–18. Jh.",
        "beschreibung": (
            "Die sechs Salzspeicher am oberen Traveufer entstanden zwischen "
            "1579 und 1745 und waren das Herzstück des Lübecker Salzhandels. "
            "Salz aus Lüneburg – der „weiße Gold“ der Hanse – wurde hier "
            "gelagert und zum Fischkonservieren in ganz Nordeuropa "
            "verkauft: ein Grundstein des hanseatischen Reichtums. Heute "
            "beherbergen die Backsteinbauten Läden und ein Media-Dome-"
            "Kino, die Fassade blieb unverändert."
        ),
        "nah": [("Holstentor", "🏰", 350), ("Obertrave / Anleger", "⚓", 100),
                 ("St. Petri Kirche", "⛪", 300)],
    },
    "Rathaus": {
        "emoji": "🏛️", "lat": 53.8659, "lon": 10.6870, "dauer": 20,
        "kategorien": ["Backsteingotik", "Gassen & Höfe"],
        "untertitel": "Eines der ältesten Rathäuser Deutschlands · 1230",
        "untertitel_lang": "Eines der ältesten Rathäuser Deutschlands",
        "beschreibung": (
            "Das Lübecker Rathaus entstand ab 1230 und zählt zu den "
            "bedeutendsten weltlichen Backsteinbauten der Backsteingotik. "
            "Die prächtige, mit Terrakotta-Reliefs geschmückte Renaissance-"
            "front von 1594 zeigt niederländischen Einfluss; im Inneren "
            "tagt die Lübecker Bürgerschaft noch heute. Der „Audienzsaal“ "
            "mit seinem berühmten Chorgestühl diente einst dem "
            "Niedergericht – hier wurde auch die Büchse des "
            "Schöffenvogtes aufbewahrt."
        ),
        "nah": [("Marktplatz", "🛍️", 40), ("St. Marien", "⛪", 150),
                 ("Buddenbrookhaus", "📚", 210)],
    },
    "Marktplatz": {
        "emoji": "🛍️", "lat": 53.8656, "lon": 10.6873, "dauer": 25,
        "kategorien": ["Marzipan & Kulinarik", "Gassen & Höfe"],
        "untertitel": "Historischer Marktplatz & Marienkirchhof",
        "beschreibung": (
            "Zwischen Rathaus und Marienkirche gelegen, ist der Markt das "
            "lebendige Herz der Altstadt. Hier reihen sich das "
            "Niederegger-Marzipan-Café (seit 1806), die Marktanlage mit "
            "ihren Eisenstangen von 1824 und historische Fassaden an. "
            "Kram- und Fleischhalle zeugen vom Alltag der Hansekaufleute; "
            "heute gibt es hier Marzipanproben, Blumen und den "
            "berühmten Lübecker Marktverkehr am Donnerstagabend."
        ),
        "nah": [("Rathaus", "🏛️", 40), ("Niederegger Café", "🍬", 60),
                 ("St. Marien", "⛪", 160)],
    },
    "St. Petri": {
        "emoji": "⛪", "lat": 53.8646, "lon": 10.6848, "dauer": 20,
        "kategorien": ["Backsteingotik", "Aussichtspunkte"],
        "untertitel": "Kirche mit der besten Aussicht · 12. Jh.",
        "beschreibung": (
            "Die Petrikirche wurde erstmals 1170 urkundlich erwähnt und im "
            "Zweiten Weltkrieg fast vollständig zerstört; 1987 wurde sie "
            "als „Kirche der Generationen“ wieder aufgebaut. Der Aufzug "
            "führt auf die 50 Meter hohe Aussichtsplattform unter dem "
            "Turmhelm – das schönste Panorama über Dächer, Türme und die "
            "Trave, das Lübeck zu bieten hat."
        ),
        "nah": [("Salzspeicher", "🧂", 300), ("Museum Behnhaus", "🖼️", 350),
                 ("Marktplatz", "🛍️", 250)],
    },
    "Museum Behnhaus": {
        "emoji": "🖼️", "lat": 53.8675, "lon": 10.6809, "dauer": 45,
        "kategorien": ["Museen"],
        "untertitel": "Museum für Kunst & Kulturgeschichte · 1821",
        "beschreibung": (
            "Das Behnhaus am Klingenberg ist eines der schönsten "
            "klassizistischen Wohnhäuser der Stadt und zeigt Malerei vom "
            "18. bis 20. Jahrhundert – darunter Gemälde der "
            "Lübecker „Familie“ Caspar David Friedrichs und des "
            "expressionisten Gotthardt Kuehl, dessen Interieurs das "
            "bürgerliche Leben um 1900 lebendig werden lassen. Der "
            "Garten mit seinem historischen Pavillon lädt zum Verweilen ein."
        ),
        "nah": [("Holstentor", "🏰", 120), ("St. Petri Kirche", "⛪", 350),
                 ("Garten des Behnhauses", "🌳", 20)],
    },
    "Traveufer & Anleger": {
        "emoji": "⚓", "lat": 53.8680, "lon": 10.6860, "dauer": 25,
        "kategorien": ["Aussichtspunkte", "Gassen & Höfe"],
        "untertitel": "Uferpromenade mit Blick auf die Altstadt",
        "beschreibung": (
            "Entlang der Ober- und Untertrave reihen sich historische "
            "Kaufmannshöfe, Gänge und die Anleger der Ausflugsschiffe. "
            "Vom Kai aus hat man den klassischen Postkartenblick auf "
            "Holstentor, Salzspeicher und die Skyline der Altstadtinsel – "
            "besonders im Abendlicht, wenn die Backsteinfassaden glühen."
        ),
        "nah": [("Salzspeicher", "🧂", 100), ("Holstentor", "🏰", 380),
                 ("St. Marien", "⛪", 300)],
    },
    "Niederegger Café": {
        "emoji": "🍬", "lat": 53.8661, "lon": 10.6867, "dauer": 30,
        "kategorien": ["Marzipan & Kulinarik"],
        "untertitel": "Das Marzipan-Institut · seit 1806",
        "beschreibung": (
            "J. G. Niederegger ist die berühmteste Marzipanmanufaktur der "
            "Welt. Im Café am Marktplatz gibt es die klassische "
            "Marzipan-Torte und heiße Marzipan-Schokolade; im ersten "
            "Obergeschoss zeigt das kleine Marzipanmuseum, wie aus "
            "Mandeln, Zucker und Rosenwasser die „Königin der Süßwaren“ "
            "wird – inklusive lebensgroßer Marzipan-Figuren von "
            "Hansegründern."
        ),
        "nah": [("Marktplatz", "🛍️", 60), ("Rathaus", "🏛️", 80),
                 ("St. Marien", "⛪", 140)],
    },
    "Gänge & Höfe (Fuchtingshof)": {
        "emoji": "🏘️", "lat": 53.8641, "lon": 10.6852, "dauer": 20,
        "kategorien": ["Gassen & Höfe"],
        "untertitel": "Sozialstiftungen der Hansezeit · 17. Jh.",
        "beschreibung": (
            "Lübeck hatte einst über 180 Gänge, in denen die ärmeren "
            "Bewohner in winzigen Wohnungen lebten – finanziert durch "
            "fromme Stiftungen reicher Kaufleute. Der Fuchtingshof "
            "(1631) ist einer der schönsten: eine Oase mit Fachwerk, "
            "Rosenbäumen und Brunnen, mitten in der Altstadt. Wer die "
            "Gänge durchstreift, findet das verborgene, stille Lübeck "
            "abseits der touristischen Pfade."
        ),
        "nah": [("St. Petri Kirche", "⛪", 220), ("Marktplatz", "🛍️", 230),
                 ("Rathaus", "🏛️", 260)],
    },
}

INTERESSEN = ["Backsteingotik", "Museen", "Marzipan & Kulinarik",
              "Gassen & Höfe", "Aussichtspunkte"]

# Standardwerte für Interessen, falls nichts gewählt ist
INTERESSEN_DEFAULT = ["Backsteingotik", "Marzipan & Kulinarik"]


# --------------------------------------------------------------------------
# Hilfsfunktionen
# --------------------------------------------------------------------------
def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Luftlinie in km zwischen zwei Koordinaten (Haversine-Formel)."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def geocode_start(name: str) -> tuple[float, float] | None:
    """Startpunkt-Text → Koordinaten (kleiner lokaler Atlas, kein Web-Dienst)."""
    atlas = {
        "marktplatz": (53.8656, 10.6873),
        "markt": (53.8656, 10.6873),
        "holstentor": (53.8660, 10.6825),
        "bahnhof": (53.8670, 10.6815),
        "hauptbahnhof": (53.8670, 10.6815),
        "trave": (53.8680, 10.6860),
        "rathaus": (53.8659, 10.6870),
        "st. marien": (53.8667, 10.6872),
        "marienkirche": (53.8667, 10.6872),
        "buddenbrookhaus": (53.8655, 10.6878),
        "salzspeicher": (53.8658, 10.6838),
    }
    key = name.strip().lower().replace(",", " ").replace("l übeck", "")
    key = " ".join(key.split())
    for k, v in atlas.items():
        if k in key or key in k:
            return v
    return None


def fmt_min(minutes: float) -> str:
    """Minuten → '2 Std 15 Min'."""
    m = int(round(minutes))
    if m < 60:
        return f"{m} Min"
    h, rest = divmod(m, 60)
    return f"{h} Std {rest:02d} Min" if rest else f"{h} Std"


# --------------------------------------------------------------------------
# Echte Fußwege (OpenStreetMap/OSRM) – mit sauberem Offline-Fallback
# --------------------------------------------------------------------------
FOOT_ROUTING_URL = os.getenv(
    "FOOT_ROUTING_URL",
    "https://routing.openstreetmap.de/routed-foot/route/v1/driving"
)

@st.cache_data(ttl=900, show_spinner=False)
def get_foot_route(points_key: tuple) -> dict | None:
    """Liefert Fußweg-Geometrie, Meter und Sekunden für eine Punktfolge."""
    if len(points_key) < 2:
        return {"distance_m": 0.0, "duration_s": 0.0, "geometry": []}
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points_key)
    url = f"{FOOT_ROUTING_URL}/{coords}"
    try:
        response = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson", "steps": "false"},
            timeout=12,
            headers={"User-Agent": "LuebeckLens/1.0"}
        )
        response.raise_for_status()
        payload = response.json()
        route = payload["routes"][0]
        geometry = route["geometry"]["coordinates"]
        return {
            "distance_m": float(route["distance"]),
            "duration_s": float(route["duration"]),
            "geometry": [(lat, lon) for lon, lat in geometry],
        }
    except (requests.RequestException, KeyError, IndexError, TypeError, ValueError):
        return None


def route_metrics(points: list[tuple[float, float]]) -> dict:
    """Routing über echte Fußwege; bei Nichterreichbarkeit konservative Schätzung."""
    result = get_foot_route(tuple((float(a), float(b)) for a, b in points))
    if result:
        return {
            "km": result["distance_m"] / 1000,
            "walk_min": result["duration_s"] / 60,
            "geometry": result["geometry"],
            "is_routed": True,
        }
    straight_km = sum(
        haversine_km(a[0], a[1], b[0], b[1])
        for a, b in zip(points, points[1:])
    )
    estimated_km = straight_km * 1.35
    return {
        "km": estimated_km,
        "walk_min": estimated_km / 4.2 * 60,
        "geometry": points,
        "is_routed": False,
    }


# --------------------------------------------------------------------------
# KI-Stadtführer – OpenAI API (API-Key bleibt serverseitig)
# --------------------------------------------------------------------------
def ask_city_guide(question: str) -> str:
    api_key = st.secrets.get("OPENAI_API_KEY", os.getenv("OPENAI_API_KEY", ""))
    if not api_key:
        return (
            "Der KI-Stadtführer ist noch nicht verbunden. Hinterlege "
            "OPENAI_API_KEY in Streamlit Secrets oder als Umgebungsvariable. "
            "Danach kann ich Fragen zu Lübeck beantworten."
        )
    try:
        model = st.secrets.get("OPENAI_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
        context = "\\n".join(
            f"- {name}: {item['untertitel']} {item['beschreibung']}"
            for name, item in SIGHTS.items()
        )
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}",
                     "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content":
                     "Du bist Lübeck Lens, ein freundlicher, sachlicher deutschsprachiger "
                     "Stadtführer für Lübeck. Antworte kompakt, kennzeichne Unsicherheiten "
                     "und erfinde keine Öffnungszeiten oder aktuellen Angaben. "
                     "Nutze diese Sehenswürdigkeiten-Daten als Kontext:\\n" + context},
                    {"role": "user", "content": question}
                ],
                "temperature": 0.4
            },
            timeout=35
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"].strip()
    except requests.RequestException as exc:
        return f"Die Verbindung zur KI ist fehlgeschlagen: {exc}"
    except (KeyError, IndexError, TypeError):
        return "Die KI hat eine unerwartete Antwort geliefert. Bitte versuche es erneut."


def view_ai_guide() -> None:
    st.markdown("""
<div class="page-head">
  <div style="font-size:22px;">✨</div>
  <div><h2>KI-Stadtführer</h2><p class="ph-sub">Frag Lübeck Lens alles über Lübeck</p></div>
</div>""", unsafe_allow_html=True)
    st.caption("Beispielsweise: Welche Sehenswürdigkeiten liegen nahe dem Holstentor?")
    if "ai_messages" not in st.session_state:
        st.session_state.ai_messages = []
    for msg in st.session_state.ai_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    prompt = st.chat_input("Stelle eine Frage über Lübeck …")
    if prompt:
        st.session_state.ai_messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Lübeck Lens denkt nach …"):
                answer = ask_city_guide(prompt)
            st.markdown(answer)
        st.session_state.ai_messages.append({"role": "assistant", "content": answer})


# --------------------------------------------------------------------------
# KI-Modell (Teachable Machine) – echte Erkennung, kein Fake-Demo-Fallback
# --------------------------------------------------------------------------

@st.cache_resource(show_spinner="KI-Modell wird geladen …")
def load_teachable_model():
    model_path = MODEL_DIR / "keras_model.h5"
    labels_path = MODEL_DIR / "labels.txt"

    if not model_path.is_file() or not labels_path.is_file():
        return None, None

    try:
        import tensorflow as tf

        # Teachable-Machine-H5-Dateien enthalten teils den älteren
        # DepthwiseConv2D-Parameter "groups". Keras 3 kennt ihn nicht mehr.
        # Diese kompatible Klasse liest ihn ein und verwirft groups=1.
        class CompatibleDepthwiseConv2D(tf.keras.layers.DepthwiseConv2D):
            def __init__(self, *args, groups=1, **kwargs):
                if groups != 1:
                    raise ValueError(
                        f"Nicht unterstützter groups-Wert in DepthwiseConv2D: {groups}"
                    )
                super().__init__(*args, **kwargs)

        model = tf.keras.models.load_model(
            str(model_path),
            compile=False,
            custom_objects={
                "DepthwiseConv2D": CompatibleDepthwiseConv2D,
                "keras.layers.DepthwiseConv2D": CompatibleDepthwiseConv2D,
                "tf.keras.layers.DepthwiseConv2D": CompatibleDepthwiseConv2D,
            },
        )

        labels = [
            line.strip()
            for line in labels_path.read_text(
                encoding="utf-8-sig"
            ).splitlines()
            if line.strip()
        ]

        if int(model.output_shape[-1]) != len(labels):
            raise ValueError("Die Anzahl der Labels stimmt nicht mit dem Modell überein.")

        return model, labels

    except Exception as exc:
        st.error(f"Modell-Ladefehler: {type(exc).__name__}: {exc}")
        return None, None

def model_status() -> tuple[bool, str]:
    """Prüft Modell-Dateien und gibt eine für Nutzer verständliche Meldung zurück."""
    model_path = MODEL_DIR / "keras_model.h5"
    labels_path = MODEL_DIR / "labels.txt"

    if not model_path.is_file() and not labels_path.is_file():
        return False, (
            "KI-Modell fehlt: Lege **keras_model.h5** und **labels.txt** "
            "in den Ordner **model** neben app.py."
        )
    if not model_path.is_file():
        return False, "Die Datei **model/keras_model.h5** fehlt."
    if not labels_path.is_file():
        return False, "Die Datei **model/labels.txt** fehlt."

    model, labels = load_teachable_model()
    if model is None:
        return False, (
            "Das KI-Modell konnte nicht geladen werden. Prüfe, ob es ein "
            "Teachable-Machine-Keras-Export ist und ob Modell und labels.txt zusammengehören. "
            "Falls der Fehler bleibt, sende mir bitte die beiden Dateien und die Fehlermeldung "
            "aus dem Terminal."
        )
    if len(labels) < 2:
        return False, "In labels.txt müssen mindestens zwei Klassen stehen."

    return True, f"KI geladen · {len(labels)} Klassen"


def _clean_model_label(raw_label: str) -> str:
    """Entfernt das optionale Klassenpräfix von Teachable Machine."""
    name = re.sub(r"^\\s*\\d+\\s+", "", raw_label).strip()
    aliases = {
        "holstentor lübeck": "Holstentor",
        "salzspeicher lübeck": "Salzspeicher",
        "marienkirche": "St. Marien",
        "st marien": "St. Marien",
        "st. marienkirche": "St. Marien",
        "st. marien": "St. Marien",
    }
    return aliases.get(name.casefold(), name)


def predict_image(pil_img):
    """Klassifiziert ein Foto mit dem tatsächlich trainierten Modell.

    Rückgabe: (Klassenname, Konfidenz in Prozent, Demo-Flag).
    Die Funktion täuscht keine Erkennung vor, wenn kein Modell vorhanden ist.
    """
    model, labels = load_teachable_model()
    if model is None:
        ok, message = model_status()
        raise RuntimeError(message)

    import numpy as np

    # Eingabegröße aus dem Modell lesen statt blind 224x224 anzunehmen.
    input_shape = model.input_shape
    if isinstance(input_shape, list):
        raise RuntimeError("Das Modell erwartet mehrere Eingaben; unterstützt wird ein einzelnes Bild.")

    height = int(input_shape[1] or 224)
    width = int(input_shape[2] or 224)
    channels = int(input_shape[3] or 3)

    if channels == 1:
        img = ImageOps.fit(
            pil_img.convert("L"),
            (width, height),
            method=Image.Resampling.LANCZOS,
        )
        arr = np.asarray(img, dtype=np.float32)[..., np.newaxis]
    elif channels == 3:
        # Gleiche Verarbeitung wie im Teachable-Machine-Beispiel:
        # RGB, auf Modellgröße skalieren und mittig zuschneiden.
        img = ImageOps.fit(
            pil_img.convert("RGB"),
            (width, height),
            method=Image.Resampling.LANCZOS,
        )
        arr = np.asarray(img, dtype=np.float32)
    else:
        raise RuntimeError(f"Nicht unterstützte Kanalzahl im Modell: {channels}")

    # Teachable Machine normalisiert Pixelwerte auf [-1, 1].
    arr = (arr / 127.5) - 1.0
    predictions = np.asarray(model.predict(arr[np.newaxis, ...], verbose=0))
    predictions = np.squeeze(predictions)

    if predictions.ndim != 1 or len(predictions) != len(labels):
        raise RuntimeError(
            "Die Ausgabe des Modells passt nicht zu labels.txt. "
            "Bitte beide Dateien aus demselben Modell-Export verwenden."
        )

    # Bei Softmax sind Werte Wahrscheinlichkeiten. Bei Logits werden sie
    # stabil in eine Wahrscheinlichkeitsverteilung umgerechnet.
    if (
        np.any(predictions < 0)
        or np.any(predictions > 1)
        or not np.isclose(float(np.sum(predictions)), 1.0, atol=0.03)
    ):
        shifted = predictions - np.max(predictions)
        exp_values = np.exp(shifted)
        predictions = exp_values / np.sum(exp_values)

    index = int(np.argmax(predictions))
    confidence = float(predictions[index]) * 100.0
    label = _clean_model_label(labels[index])

    # Keine scheinbar sichere Antwort bei schwacher Vorhersage.
    if confidence < 55.0:
        return "Unbekanntes Objekt", confidence, False

    return label, confidence, False

def img_to_data_url(pil_img) -> str:
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


# --------------------------------------------------------------------------
# Session-State initialisieren
# --------------------------------------------------------------------------
def init_state() -> None:
    st.session_state.setdefault("view", "start")       # start|camera|result|planer|tour
    st.session_state.setdefault("merkliste", [])        # Liste von Sight-Namen
    st.session_state.setdefault("photo", None)          # Bytes des Fotos
    st.session_state.setdefault("prediction", None)     # (name, konfidenz, demo)
    st.session_state.setdefault("tour", None)           # dict der berechneten Tour

    # Navigation per Link-Parameter (?nav=…), z. B. über die Menü-Karten
    nav = st.query_params.get("nav")
    if nav:
        gueltig = {"kamera": "camera", "planer": "planer"}
        st.session_state.view = gueltig.get(nav, "start")
        st.query_params.clear()


def goto(view: str) -> None:
    st.session_state.view = view
    st.rerun()


# --------------------------------------------------------------------------
# Ansicht 1: Start (Hauptmenü)
# --------------------------------------------------------------------------
def view_start() -> None:
    st.markdown(
        f"""
<div class="app-header">
  <p class="brand">L-beckLens</p>
  <p class="brand-sub">Dein smarter Guide durch Lübeck</p>
  <div class="gold-line"></div>
  {SVG_HOLSTENTOR}
</div>
""",
        unsafe_allow_html=True,
    )
    st.markdown("<p style='text-align:center;color:#8792A0;font-size:12.5px;margin:12px 0 2px 0;'>"
                "Entdecke die Hansestadt · Foto-Erkennung & Touren</p>",
                unsafe_allow_html=True)

    # Karte 1: Foto-Erkennung (Klick → Ansicht 2)
    st.markdown(f"""
<a class="menu-card sand" href="?nav=kamera">
  <div class="mc-icon rot">{SVG_CAMERA}</div>
  <div><div class="mc-title">Foto-Erkennung</div>
       <div class="mc-sub">Objekte live erkennen</div></div>
  <div class="mc-arrow">›</div>
</a>""", unsafe_allow_html=True)

    # Karte 2: Routenplaner (Klick → Ansicht 4)
    st.markdown(f"""
<a class="menu-card light" href="?nav=planer">
  <div class="mc-icon blau">{SVG_PIN}</div>
  <div><div class="mc-title">Routenplaner</div>
       <div class="mc-sub">Individuelle Tour erstellen</div></div>
  <div class="mc-arrow">›</div>
</a>""", unsafe_allow_html=True)

    if st.button("✨ KI-Stadtführer fragen", key="btn_ai_home", type="primary", use_container_width=True):
        goto("ai")

    # Merkzettel-Vorschau
    n = len(st.session_state.merkliste)
    st.markdown(f"""
<div class="info-card sand" style="margin-top:16px;">
  <div style="display:flex;align-items:center;gap:10px;">
    <span style="font-size:20px;">⭐</span>
    <div>
      <div class="mc-title" style="font-size:15px;">Merkzettel</div>
      <div class="mc-sub">{n} Ort{"e" if n != 1 else ""} gespeichert</div>
    </div>
    <span style="margin-left:auto;color:#A62639;font-weight:800;font-size:13px;">Tab „Merkzettel“ unten ↴</span>
  </div>
</div>""", unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Ansicht 2: KI-Erkennung (Foto-Erkennung)
# --------------------------------------------------------------------------
def view_camera() -> None:
    model_ready, status_message = model_status()

    if model_ready:
        st.success(f"✓ {status_message}")
    else:
        st.error("⚠️ KI noch nicht einsatzbereit")
        st.markdown(status_message)
        st.markdown(
            """
**Benötigte Ordnerstruktur**
```text
L-beckLens/
├── app.py
└── model/
    ├── keras_model.h5
    └── labels.txt
```
Die beiden Modelldateien müssen aus demselben Teachable-Machine-Training stammen.
Ohne sie kann die App keine echten Sehenswürdigkeiten erkennen.
            """
        )

    st.markdown("""
<div class="info-card">
  <h3 style="font-size:18px;">Foto-Erkennung</h3>
  <p class="sub" style="color:#1B4965;">Holstentor · Salzspeicher · St. Marien</p>
  <p class="desc" style="font-size:13px;">
  Fotografiere ein Objekt oder lade ein vorhandenes Bild hoch.
  Die KI ordnet das Bild einer der trainierten Klassen zu.
  </p>
</div>""", unsafe_allow_html=True)

    # Upload zuerst ist am PC zuverlässiger; Kamera bleibt für Mobilgeräte verfügbar.
    uploaded = st.file_uploader(
        "Foto hochladen",
        type=["jpg", "jpeg", "png"],
        key="recognition_upload",
    )
    camera_photo = st.camera_input("Oder direkt fotografieren", key="recognition_camera")
    photo_file = camera_photo if camera_photo is not None else uploaded

    if photo_file is not None:
        if not model_ready:
            st.warning(
                "Das Foto ist angekommen, aber ohne trainiertes Modell kann ich "
                "das Gebäude nicht bestimmen. Bitte zuerst die Modelldateien hinzufügen."
            )
            st.image(photo_file, caption="Dein Foto", use_container_width=True)
            return

        try:
            img = Image.open(photo_file).convert("RGB")
            with st.spinner("Foto wird mit deinem trainierten Modell analysiert …"):
                name, conf, is_demo = predict_image(img)

            st.session_state.photo = photo_file.getvalue()
            st.session_state.prediction = (name, conf, is_demo)
            goto("result")
        except Exception as exc:
            st.error(f"Die Bilderkennung ist fehlgeschlagen: {exc}")
            st.info(
                "Prüfe, ob keras_model.h5 und labels.txt zusammengehören und "
                "ob das Modell ein Bild-Klassifikationsmodell ist."
            )


# --------------------------------------------------------------------------
# Ansicht 3: Ergebnis der KI-Erkennung (Detailansicht)
# --------------------------------------------------------------------------
def view_result() -> None:
    if st.session_state.prediction is None:
        goto("camera")
        return

    name, conf, is_demo = st.session_state.prediction
    conf_int = int(round(conf))

    # Foto + Konfidenz-Badge
    if st.session_state.photo:
        foto = Image.open(io.BytesIO(st.session_state.photo))
        st.markdown(f'<img class="result-photo" src="{img_to_data_url(foto)}" alt="Aufgenommenes Foto">',
                    unsafe_allow_html=True)
        st.markdown(f'<div class="conf-wrap"><span class="badge conf">✔ {conf_int} % Konfidenz</span></div>',
                    unsafe_allow_html=True)
    else:
        st.markdown('<div class="conf-wrap" style="margin-top:0;">'
                    f'<span class="badge conf">✔ {conf_int} % Konfidenz</span></div>',
                    unsafe_allow_html=True)

    if not is_demo and conf < 55:
        st.warning("Die KI ist sich nicht sicher. Bitte fotografiere das Objekt erneut aus größerer Nähe und bei gutem Licht.")

    # Objekt-Infos (Fallback-Text, falls Klasse nicht in DB)
    from html import escape
    sight = SIGHTS.get(name)
    if sight:
        title, sub, desc = escape(name), escape(sight["untertitel"]), escape(sight["beschreibung"])
    else:
        title = escape(name)
        sub = "Erkanntes Objekt"
        desc = ("Zu diesem Objekt liegen noch keine Detailinformationen vor. "
                "Füge es trotzdem zur Tour hinzu oder probiere ein weiteres "
                "Motiv aus der Lübecker Altstadt.")

    st.markdown(f"""
<div class="info-card sand">
  <div style="font-size:34px;line-height:1;">{sight["emoji"] if sight else "📷"}</div>
  <h3>{title}</h3>
  <p class="sub">{sub}</p>
  <p class="desc">{desc}</p>
</div>""", unsafe_allow_html=True)

    if is_demo:
        st.markdown('<p class="hint" style="text-align:center;margin:2px 0 6px 0;">'
                    '🧪 Demo-Vorhersage – lege <code>model/keras_model.h5</code> + '
                    '<code>model/labels.txt</code> ab für echte KI-Erkennung.</p>',
                    unsafe_allow_html=True)

    # „In der Nähe“
    nah = sight["nah"] if sight else [("Marktplatz", "🛍️", 350),
                                      ("Rathaus", "🏛️", 420),
                                      ("St. Marien", "⛪", 480)]
    st.markdown('<div class="near-title">In der Nähe</div>', unsafe_allow_html=True)
    rows = "".join(
        f'<div class="near-item"><div class="near-emoji">{e}</div>'
        f'<div class="near-name">{n}</div>'
        f'<div class="near-dist">{d} m</div></div>'
        for n, e, d in nah
    )
    st.markdown(rows, unsafe_allow_html=True)

    # Action-Button: Zur Tour hinzufügen
    st.markdown("<div class='anchor-blue'></div>", unsafe_allow_html=True)
    if sight and name not in st.session_state.merkliste:
        if st.button("Zur Tour hinzufügen +", key="btn_add_tour", type="primary"):
            st.session_state.merkliste.append(name)
            st.toast(f"✓ {name} wurde zum Merkzettel hinzugefügt", icon="🏰")
    elif sight:
        if st.button("✓ Bereits auf dem Merkzettel – Tour ansehen", key="btn_view_tour", type="primary"):
            goto("planer")
    else:
        st.markdown('<p class="hint" style="text-align:center;">'
                    'Objekt unbekannt – kein Merkzettel-Eintrag möglich.</p>',
                    unsafe_allow_html=True)

    # Neues Foto
    if st.button("📷 Neues Foto aufnehmen", key="btn_new_photo"):
        goto("camera")


# --------------------------------------------------------------------------
# Ansicht 4: Routenplaner
# --------------------------------------------------------------------------
def view_planer() -> None:
    st.markdown("""
<div class="page-head">
  <div style="font-size:20px;color:#E9C46A;font-weight:800;">‹</div>
  <div><h2>Routenplaner</h2><p class="ph-sub">Individuelle Tour durch Lübeck</p></div>
</div>""", unsafe_allow_html=True)
    if st.button("‹ Zurück", key="btn_back_planer"):
        goto("start")

    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

    start = st.text_input("Startpunkt", value="Marktplatz, Lübeck")
    zeit = st.slider("Verfügbare Zeit", 30, 300, 150, 15, format="%d Min")
    dist = st.slider("Streckenlänge (km)", 1.0, 10.0, 4.5, 0.1, format="%.1f km")

    # Interessen-Tags als Pills (Mehrfachauswahl)
    st.markdown("<div class='section-label' style='margin-top:10px;'>Interessen</div>", unsafe_allow_html=True)
    if "interessen" not in st.session_state:
        st.session_state.interessen = list(INTERESSEN_DEFAULT)
    cols = st.columns(2)
    for i, kat in enumerate(INTERESSEN):
        with cols[i % 2]:
            st.markdown("<div class='anchor-pill'></div>", unsafe_allow_html=True)
            aktiv = kat in st.session_state.interessen
            if st.button(("● " if aktiv else "") + kat, key=f"pill_{i}",
                         type="primary" if aktiv else "secondary"):
                if aktiv:
                    st.session_state.interessen.remove(kat)
                else:
                    st.session_state.interessen.append(kat)
                st.rerun()

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    rundweg = st.toggle("Rundweg", value=True,
                        help="Start und Ziel der Tour sind identisch")

    st.markdown("<div class='anchor-submit'></div>", unsafe_allow_html=True)
    if st.button("Route berechnen", key="btn_calc_route", type="primary"):
        st.session_state.tour = build_tour(start, zeit, dist,
                                           list(st.session_state.interessen), rundweg)
        goto("tour")


def build_tour(start_text: str, zeit_min: float, dist_km: float,
                interessen: list[str], rundweg: bool) -> dict:
    """Plant eine Tour mit Fußweg-Routing; Schätzung wird transparent markiert."""
    start_pos = geocode_start(start_text)
    start_was_resolved = start_pos is not None
    if start_pos is None:
        start_pos = (53.8656, 10.6873)

    kandidaten = []
    for name in st.session_state.merkliste:
        if name in SIGHTS and name not in kandidaten:
            kandidaten.append(name)
    for name, sight in SIGHTS.items():
        if name not in kandidaten and any(
            category in sight["kategorien"] for category in interessen
        ):
            kandidaten.append(name)

    weg = []
    rest = list(kandidaten)
    current = start_pos
    route_points = [start_pos]
    total_km = 0.0
    walking_min = 0.0

    while rest and len(weg) < 8:
        nxt = min(
            rest,
            key=lambda name: haversine_km(
                current[0], current[1],
                SIGHTS[name]["lat"], SIGHTS[name]["lon"]
            )
        )
        rest.remove(nxt)
        candidate_point = (SIGHTS[nxt]["lat"], SIGHTS[nxt]["lon"])
        leg = route_metrics([current, candidate_point])
        return_leg = route_metrics([candidate_point, start_pos]) if rundweg else None
        proposed_km = total_km + leg["km"] + (return_leg["km"] if return_leg else 0)
        proposed_walk = walking_min + leg["walk_min"] + (
            return_leg["walk_min"] if return_leg else 0
        )
        proposed_visit = sum(SIGHTS[n]["dauer"] for n in weg + [nxt])
        if proposed_km <= dist_km and proposed_walk + proposed_visit <= zeit_min:
            weg.append(nxt)
            route_points.append(candidate_point)
            total_km += leg["km"]
            walking_min += leg["walk_min"]
            current = candidate_point

    if not weg:
        return {
            "weg": [], "km": 0.0, "dauer": 0.0, "plan": [],
            "start": start_text, "start_pos": start_pos,
            "start_was_resolved": start_was_resolved,
            "rundweg": rundweg, "is_routed": False, "geometry": []
        }

    if rundweg:
        route_points.append(start_pos)
    full_route = route_metrics(route_points)
    total_km = full_route["km"]
    walking_min = full_route["walk_min"]
    dauer = walking_min + sum(SIGHTS[name]["dauer"] for name in weg)

    now = datetime.now().replace(second=0, microsecond=0)
    previous = start_pos
    plan = []
    for name in weg:
        point = (SIGHTS[name]["lat"], SIGHTS[name]["lon"])
        leg = route_metrics([previous, point])
        now += timedelta(minutes=leg["walk_min"])
        plan.append((
            name, now.strftime("%H:%M"),
            int(round(leg["walk_min"])), SIGHTS[name]["dauer"]
        ))
        now += timedelta(minutes=SIGHTS[name]["dauer"])
        previous = point

    return {
        "weg": weg, "km": total_km, "dauer": dauer, "plan": plan,
        "start": start_text, "start_pos": start_pos,
        "start_was_resolved": start_was_resolved,
        "rundweg": rundweg, "is_routed": full_route["is_routed"],
        "geometry": full_route["geometry"]
    }


# --------------------------------------------------------------------------
# Ansicht 5: Deine Tour (Routen-Ergebnis)
# --------------------------------------------------------------------------
def view_tour() -> None:
    if st.session_state.tour is None:
        goto("planer")
        return

    tour = st.session_state.tour
    st.markdown("""
<div class="page-head">
  <div style="font-size:20px;color:#E9C46A;font-weight:800;">‹</div>
  <div><h2>Deine Tour</h2><p class="ph-sub">Dein Rundgang durch Lübeck</p></div>
</div>""", unsafe_allow_html=True)

    if st.button("‹ Zurück zum Routenplaner", key="btn_back_tour"):
        goto("planer")

    if not tour["weg"]:
        st.info(
            "Mit diesen Einstellungen passt aktuell keine Sehenswürdigkeit "
            "in deine Zeit- und Distanzvorgaben. Erhöhe die verfügbare Zeit "
            "oder Streckenlänge oder wähle weitere Interessen."
        )
        if st.button("Einstellungen anpassen", type="primary"):
            goto("planer")
        return

    if not tour.get("start_was_resolved", True):
        st.warning(
            "Der eingegebene Startpunkt wurde nicht erkannt. Für die "
            "Berechnung wurde der Lübecker Marktplatz verwendet."
        )

    # Karte mit Startpunkt, nummerierten Stopps und vollständiger Weglinie.
    import folium
    from streamlit_folium import st_folium
    from html import escape

    start_pos = tour.get("start_pos", (53.8656, 10.6873))
    coords = [(SIGHTS[name]["lat"], SIGHTS[name]["lon"]) for name in tour["weg"]]
    route_coords = tour.get("geometry") or ([start_pos] + coords)
    if tour["rundweg"] and route_coords[-1] != start_pos:
        route_coords = list(route_coords) + [start_pos]

    all_points = [start_pos] + coords
    mittel = (
        sum(p[0] for p in all_points) / len(all_points),
        sum(p[1] for p in all_points) / len(all_points),
    )
    m = folium.Map(
        location=mittel, zoom_start=15, tiles="OpenStreetMap",
        control_scale=True, width="100%", height="380px"
    )
    folium.PolyLine(
        route_coords, color="#A62639", weight=5, opacity=0.9,
        tooltip="Geplante Fußwegroute"
    ).add_to(m)
    m.fit_bounds(all_points, padding=(24, 24))

    folium.Marker(
        start_pos,
        tooltip="Start: " + escape(tour["start"]),
        popup="Startpunkt",
        icon=folium.Icon(color="green", icon="play"),
    ).add_to(m)

    for i, (name, point) in enumerate(zip(tour["weg"], coords), start=1):
        folium.Marker(
            point,
            popup=f"<b>{i}. {escape(name)}</b><br>{escape(SIGHTS[name]['untertitel'])}",
            tooltip=f"{i}. {name}",
            icon=folium.DivIcon(
                html=(
                    f'<div style="background:#1B4965;color:#fff;width:30px;height:30px;'
                    f'border-radius:50%;display:flex;align-items:center;justify-content:center;'
                    f'font-weight:800;font-size:14px;border:2.5px solid #E9C46A;'
                    f'box-shadow:0 3px 8px rgba(0,0,0,.35);">{i}</div>'
                ),
                icon_size=(30, 30), icon_anchor=(15, 15),
            ),
        ).add_to(m)

    st_folium(m, height=380, use_container_width=True, returned_objects=[])

    if tour.get("is_routed"):
        st.success("Fußwegstrecke über OpenStreetMap-Routing berechnet.")
    else:
        st.warning("Routingdienst nicht erreichbar: Entfernungen sind Schätzwerte (keine echte Navigation).")
    destination = coords[-1]
    maps_url = (
        "https://www.google.com/maps/dir/?api=1"
        f"&origin={start_pos[0]},{start_pos[1]}"
        f"&destination={destination[0]},{destination[1]}"
        "&travelmode=walking"
    )
    st.link_button("Letzten Abschnitt in Google Maps öffnen", maps_url)

    km_str = f"{tour['km']:.1f}".replace(".", ",")
    st.markdown(f"""
<div class="kpi-row">
  <div class="kpi"><div class="val">{len(tour['weg'])}</div><div class="lab">Stopps</div></div>
  <div class="kpi"><div class="val">{km_str} km</div><div class="lab">Distanz · ca.</div></div>
  <div class="kpi"><div class="val">{fmt_min(tour['dauer'])}</div><div class="lab">Gesamtzeit · ca.</div></div>
</div>""", unsafe_allow_html=True)

    st.markdown(
        f"<div class='section-label'>Zeitplan · ab {escape(tour['start'])} · "
        f"{'Rundweg' if tour['rundweg'] else 'Einweg'}</div>",
        unsafe_allow_html=True,
    )

    for i, item in enumerate(tour["plan"], start=1):
        name, arrival, walk_min, stay_min = item
        sight = SIGHTS[name]
        st.markdown(f"""
<div class="stop-row">
  <div class="stop-num">{i}</div>
  <div>
    <div class="stop-name">{sight['emoji']} {escape(name)}</div>
    <div class="stop-dur">Ankunft · {walk_min} Min Gehzeit · {stay_min} Min Aufenthalt</div>
  </div>
  <div class="stop-time">{arrival}</div>
</div>""", unsafe_allow_html=True)

    st.caption(
        "Hinweis: Strecke, Gehzeiten und Dauer sind Näherungswerte. "
        "Die Karte zeigt keine turn-by-turn Navigation und berücksichtigt "
        "keine aktuellen Baustellen oder Öffnungszeiten."
    )

    if st.button("Route neu berechnen", key="btn_recalc"):
        goto("planer")

# --------------------------------------------------------------------------
# Ansicht Merkzettel (Tab der unteren Navigation)
# --------------------------------------------------------------------------
def view_merkliste() -> None:
    st.markdown("""
<div class="page-head">
  <div style="font-size:22px;">⭐</div>
  <div><h2>Merkzettel</h2><p class="ph-sub">Deine gespeicherten Orte</p></div>
</div>""", unsafe_allow_html=True)

    ml = st.session_state.merkliste
    if not ml:
        st.markdown("""
<div class="merk-empty">
  <div style="font-size:36px;">🗺️</div>
  <p style="margin:8px 0 0 0;font-weight:700;color:#5B6673;">Noch keine Orte gespeichert</p>
  <p style="font-size:12.5px;margin:4px 0 0 0;">Erkenne ein Wahrzeichen per Foto oder
  füge Orte aus einer Tour hinzu.</p>
</div>""", unsafe_allow_html=True)
    else:
        for name in list(ml):
            s = SIGHTS[name]
            col1, col2 = st.columns([4, 1])
            with col1:
                st.markdown(f"""
<div class="merk-row">
  <div class="near-emoji">{s['emoji']}</div>
  <div><div class="near-name">{name}</div>
       <div class="stop-dur">{s['untertitel']}</div></div>
</div>""", unsafe_allow_html=True)
            with col2:
                if st.button("✕", key=f"del_{name}", help=f"{name} entfernen"):
                    st.session_state.merkliste.remove(name)
                    st.rerun()
        st.markdown("<div class='anchor-submit'></div>", unsafe_allow_html=True)
        if st.button("Tour aus Merkzettel berechnen", key="btn_merk_tour", type="primary"):
            st.session_state.tour = build_tour("Marktplatz, Lübeck", 150, 4.5,
                                               list(INTERESSEN), True)
            goto("tour")


# --------------------------------------------------------------------------
# Untere Navigationsleiste
# --------------------------------------------------------------------------
def render_nav() -> None:
    with st.bottom:  # dauerhafte Leiste am unteren Bildschirmrand
        c1, c2, c3, c4 = st.columns(4)
        view = st.session_state.view
        merk_view = view == "merkliste"
        with c1:
            if st.button("🏠 Start", key="nav_start",
                         type="primary" if view == "start" else "secondary"):
                goto("start")
        with c2:
            if st.button("🥾 Tour", key="nav_tour",
                         type="primary" if view in ("planer", "tour") else "secondary"):
                goto("planer")
        with c3:
            if st.button(f"⭐ Merkzettel{' · ' + str(len(st.session_state.merkliste)) if st.session_state.merkliste else ''}",
                         key="nav_merk",
                         type="primary" if merk_view else "secondary"):
                goto("merkliste")
        with c4:
            if st.button("✨ KI", key="nav_ai",
                         type="primary" if view == "ai" else "secondary"):
                goto("ai")


# --------------------------------------------------------------------------
# Hauptprogramm
# --------------------------------------------------------------------------
def main() -> None:
    inject_css()
    init_state()

    view = st.session_state.view
    if view == "start":
        view_start()
    elif view == "camera":
        view_camera()
    elif view == "result":
        view_result()
    elif view == "planer":
        view_planer()
    elif view == "tour":
        view_tour()
    elif view == "merkliste":
        view_merkliste()
    elif view == "ai":
        view_ai_guide()
    else:
        view_start()

    render_nav()


if __name__ == "__main__":
    main() 
