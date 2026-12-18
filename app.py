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
from PIL import Image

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
