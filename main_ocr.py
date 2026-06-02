"""
╔══════════════════════════════════════════════════════════╗
║  SISTEMA OCR — DETECCIÓN DE PLACAS                       ║
║  OpenCV + Tesseract → JSON + API Flask                   ║
║                                                          ║
║  Detecta placas colombianas (AAA000 / AAA00A)            ║
║  y las guarda en placas_detectadas.json.                 ║
║  Notifica automáticamente al backend Flask.              ║
╚══════════════════════════════════════════════════════════╝
"""

import cv2
import pytesseract
import re
import json
import requests
from collections import Counter
from datetime import datetime

# ─── CONFIGURACIÓN ────────────────────────────────────────
IP_CAMARA = "http://192.168.1.2:8080/video"   # IP del teléfono (DroidCam / IP Webcam)

pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)

ARCHIVO_JSON = "placas_detectadas.json"
API_URL      = "http://localhost:5000/api/entrada"  # Backend Flask
NOTIFICAR_API = True   # Cambia a False para solo guardar en JSON

# ─── ESTADO ───────────────────────────────────────────────
historial_ocr      = []
placa_actual       = ""
ultima_guardada    = ""
frames_sin_detectar = 0

# ─── FUNCIONES ────────────────────────────────────────────

def limpiar_texto(texto):
    return re.sub(r'[^A-Z0-9]', '', texto.upper())


def formato_valido(texto):
    """Valida formato de placa colombiana: ABC123 o ABC12D."""
    return (
        re.fullmatch(r'[A-Z]{3}[0-9]{3}', texto) or
        re.fullmatch(r'[A-Z]{3}[0-9]{2}[A-Z]', texto)
    )


def guardar_json(placa):
    """Guarda la placa detectada en el archivo JSON."""
    try:
        with open(ARCHIVO_JSON, "r") as f:
            datos = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        datos = []

    datos.append({
        "placa": placa,
        "fecha": datetime.now().strftime("%Y-%m-%d"),
        "hora":  datetime.now().strftime("%H:%M:%S"),
    })

    with open(ARCHIVO_JSON, "w") as f:
        json.dump(datos, f, indent=4, ensure_ascii=False)

    print(f"[JSON] Placa guardada: {placa}")


def notificar_backend(placa):
    """
    Envía la placa al backend Flask para registrar la entrada.
    Solo notifica si la placa no está ya activa en el parqueadero.
    """
    if not NOTIFICAR_API:
        return

    try:
        res = requests.post(
            API_URL,
            json={
                "placa":        placa,
                "tipo_vehiculo": "CARRO",  # OCR no detecta tipo, usar CARRO por defecto
                "nombre":       "Detectado por cámara",
                "documento":    "0",
            },
            timeout=3,
        )
        if res.status_code == 200:
            data = res.json()
            if data.get("tiene_mensualidad"):
                print(f"[API] ✅ Entrada registrada: {placa} — Mensualidad activa")
            else:
                print(f"[API] ✅ Entrada registrada: {placa}")
        elif res.status_code == 409:
            print(f"[API] ℹ️  {placa} ya está en el parqueadero (ignorado)")
        else:
            print(f"[API] ⚠️  Respuesta inesperada {res.status_code}: {res.text[:80]}")

    except requests.exceptions.ConnectionError:
        print("[API] ❌ No se pudo conectar al backend Flask (¿está corriendo?)")
    except requests.exceptions.Timeout:
        print("[API] ⚠️  Timeout al contactar el backend")
    except Exception as e:
        print(f"[API] Error: {e}")


# ─── CÁMARA ───────────────────────────────────────────────
print("Conectando cámara...")
cap = cv2.VideoCapture(IP_CAMARA)

if not cap.isOpened():
    print("ERROR: No se pudo conectar a la cámara")
    exit(1)

print(f"Cámara conectada: {IP_CAMARA}")
print("Presiona ESC para salir\n")

# ─── LOOP PRINCIPAL ───────────────────────────────────────
while True:
    ret, frame = cap.read()
    if not ret:
        print("Error leyendo frame, reintentando...")
        continue

    frame = cv2.resize(frame, (1280, 720))
    detecto_placa_este_frame = False

    # ── Preprocesado ──────────────────────────────────────
    gris  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blur  = cv2.bilateralFilter(gris, 11, 17, 17)
    bordes = cv2.Canny(blur, 30, 200)

    # ── Contornos ─────────────────────────────────────────
    contornos, _ = cv2.findContours(
        bordes, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE
    )
    contornos = sorted(contornos, key=cv2.contourArea, reverse=True)[:20]

    # ── Buscar placas ─────────────────────────────────────
    for c in contornos:

        if cv2.contourArea(c) < 3000:
            continue

        perimetro = cv2.arcLength(c, True)
        approx    = cv2.approxPolyDP(c, 0.018 * perimetro, True)

        if len(approx) != 4:
            continue

        x, y, w, h = cv2.boundingRect(approx)
        ratio = w / float(h)

        if not (1.5 < ratio < 5):
            continue

        # Rectángulo verde sobre la zona detectada
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 3)

        # ROI con padding
        pad = 15
        x1  = max(x - pad, 0)
        y1  = max(y - pad, 0)
        x2  = min(x + w + pad, frame.shape[1])
        y2  = min(y + h + pad, frame.shape[0])
        roi = frame[y1:y2, x1:x2]

        if roi.size == 0:
            continue

        # ── OCR ───────────────────────────────────────────
        roi_gris = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        roi_gris = cv2.resize(roi_gris, None, fx=2, fy=2,
                              interpolation=cv2.INTER_CUBIC)
        roi_gris = cv2.GaussianBlur(roi_gris, (5, 5), 0)
        _, thresh = cv2.threshold(roi_gris, 120, 255, cv2.THRESH_BINARY)

        cv2.imshow("OCR Procesado", thresh)

        texto = pytesseract.image_to_string(
            thresh,
            config=(
                '--oem 3 --psm 7 '
                '-c tessedit_char_whitelist='
                'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
            )
        )
        texto = limpiar_texto(texto)
        print(f"OCR: {texto}")

        # ── Validar formato ───────────────────────────────
        if not formato_valido(texto):
            continue

        detecto_placa_este_frame = True
        historial_ocr.append(texto)
        if len(historial_ocr) > 20:
            historial_ocr.pop(0)

        contador          = Counter(historial_ocr)
        mas_repetida      = contador.most_common(1)[0][0]
        repeticiones      = contador.most_common(1)[0][1]

        print(f"Más repetida: {mas_repetida} | {repeticiones} veces")

        # Solo confirmar con ≥3 lecturas consecutivas
        if repeticiones >= 3 and placa_actual != mas_repetida:
            placa_actual = mas_repetida
            historial_ocr.clear()
            print(f"\n{'='*30}")
            print(f"PLACA CONFIRMADA: {placa_actual}")
            print(f"{'='*30}\n")

            if placa_actual != ultima_guardada:
                guardar_json(placa_actual)
                notificar_backend(placa_actual)
                ultima_guardada = placa_actual

        break  # Solo procesar el contorno más grande válido

    # ── Limpiar historial si pasa mucho tiempo sin placa ──
    if not detecto_placa_este_frame:
        frames_sin_detectar += 1
    else:
        frames_sin_detectar = 0

    if frames_sin_detectar > 60:
        historial_ocr.clear()

    # ── Texto en pantalla ─────────────────────────────────
    if placa_actual:
        cv2.putText(frame, f"PLACA: {placa_actual}",
                    (40, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 0), 3)
        cv2.putText(frame, "PLACA DETECTADA",
                    (40, 140), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    else:
        cv2.putText(frame, "BUSCANDO PLACA...",
                    (40, 80), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)

    cv2.imshow("Sistema Inteligente de Parqueadero", frame)

    if cv2.waitKey(1) == 27:  # ESC
        break

# ─── CIERRE ───────────────────────────────────────────────
cap.release()
cv2.destroyAllWindows()
print("Sistema detenido.")
