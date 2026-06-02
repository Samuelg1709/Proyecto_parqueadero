# Backend API - Parqueadero Institucional
# Flask + MySQL

from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
import mysql.connector
import json
import os
from datetime import datetime, date
from decimal import Decimal

# ─── CONFIG ──────────────────────────────────────────
app = Flask(__name__)
CORS(app)   # Permite peticiones desde el HTML (mismo equipo)

# Archivo JSON generado por el OCR (main.py)
JSON_PLACAS = os.path.join(os.path.dirname(__file__), "..", "placas_detectadas.json")

# ─── CONEXIÓN MySQL ───────────────────────────────────
DB_CONFIG = {
    "host":     "localhost",
    "port":     3306,
    "user":     "root",          # ← cambia si usas otro usuario
    "password": "",              # ← cambia por tu contraseña
    "database": "parqueadero_institucional",
    "charset":  "utf8mb4",
    "autocommit": False,
}

def get_db():
    """Devuelve una conexión nueva a MySQL."""
    return mysql.connector.connect(**DB_CONFIG)

def serial(obj):
    """Convierte tipos no serializables de MySQL a JSON."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Tipo no serializable: {type(obj)}")

def jsonify_rows(rows, cursor):
    """Convierte rows + description del cursor a lista de dicts."""
    cols = [d[0] for d in cursor.description]
    return [dict(zip(cols, row)) for row in rows]

# ─── HELPERS ─────────────────────────────────────────

TOTAL_ESPACIOS = 20   # ajusta según la capacidad real

# ─── ENDPOINTS ───────────────────────────────────────

@app.route("/api/status")
def status():
    """Información general: vehículos adentro, espacios libres, ingresos del día."""
    db = get_db(); cur = db.cursor()
    try:
        # Vehículos activos
        cur.execute("SELECT COUNT(*) FROM RegistroEntradaSalida WHERE estado='ACTIVO'")
        adentro = cur.fetchone()[0]

        # Ingresos del día (pagos registrados hoy)
        cur.execute("""
            SELECT COALESCE(SUM(monto),0)
            FROM Pagos
            WHERE DATE(fecha_pago) = CURDATE()
              AND tipo_pago IN ('COBRO_SALDO','COBRO_EFECTIVO')
        """)
        ingresos = float(cur.fetchone()[0])

        # Movimientos del día (entradas + salidas)
        cur.execute("""
            SELECT COUNT(*) FROM RegistroEntradaSalida
            WHERE DATE(fecha_entrada) = CURDATE()
        """)
        movimientos = cur.fetchone()[0]

        return jsonify({
            "adentro":     adentro,
            "libres":      TOTAL_ESPACIOS - adentro,
            "total":       TOTAL_ESPACIOS,
            "ingresos":    ingresos,
            "movimientos": movimientos,
        })
    finally:
        cur.close(); db.close()


@app.route("/api/vehiculos")
def vehiculos_activos():
    """Lista de vehículos actualmente dentro del parqueadero."""
    db = get_db(); cur = db.cursor()
    try:
        cur.execute("""
            SELECT
                r.id_registro,
                r.placa_detectada           AS placa,
                r.fecha_entrada,
                r.tiene_mensualidad,
                TIMESTAMPDIFF(MINUTE, r.fecha_entrada, NOW()) AS minutos,
                COALESCE(u.nombre,'—')      AS nombre,
                COALESCE(u.tipo_usuario,'INVITADO') AS tipo,
                COALESCE(v.tipo_vehiculo,'CARRO')   AS tipo_vehiculo,
                COALESCE(u.saldo, 0)        AS saldo
            FROM RegistroEntradaSalida r
            LEFT JOIN Vehiculos v  ON r.id_vehiculo = v.id_vehiculo
            LEFT JOIN Usuarios  u  ON v.id_usuario  = u.id_usuario
            WHERE r.estado = 'ACTIVO'
            ORDER BY r.fecha_entrada DESC
        """)
        rows = jsonify_rows(cur.fetchall(), cur)
        # Calcular cobro dinámico según tarifa
        for row in rows:
            row["cobro"] = 0 if row["tiene_mensualidad"] else _calcular_cobro(
                cur, row["tipo"], row["tipo_vehiculo"], row["minutos"]
            )
        return app.response_class(
            json.dumps(rows, default=serial),
            mimetype="application/json"
        )
    finally:
        cur.close(); db.close()


def _calcular_cobro(cur, tipo_usuario, tipo_vehiculo, minutos):
    """Consulta la tarifa y calcula el cobro sin cerrar el cursor."""
    tipo_usuario = (tipo_usuario or "INVITADO").upper()
    tipo_vehiculo = (tipo_vehiculo or "CARRO").upper()
    cur.execute("""
        SELECT valor_minuto FROM Tarifas
        WHERE tipo_usuario = %s AND tipo_vehiculo = %s AND activo = 1
        LIMIT 1
    """, (tipo_usuario, tipo_vehiculo))
    row = cur.fetchone()
    tarifa = float(row[0]) if row else 0
    return round(tarifa * minutos)


@app.route("/api/entrada", methods=["POST"])
def registrar_entrada():
    """
    Registra la entrada de un vehículo.
    Body JSON: { placa, tipo_vehiculo?, nombre?, documento?, tipo_usuario? }
    """
    data = request.get_json(force=True)
    placa = (data.get("placa") or "").strip().upper()
    if not placa:
        return jsonify({"error": "Placa requerida"}), 400

    tipo_vehiculo = (data.get("tipo_vehiculo") or "CARRO").upper()
    db = get_db(); cur = db.cursor()
    try:
        # ¿Ya está adentro?
        cur.execute("""
            SELECT COUNT(*) FROM RegistroEntradaSalida
            WHERE placa_detectada=%s AND estado='ACTIVO'
        """, (placa,))
        if cur.fetchone()[0] > 0:
            return jsonify({"error": "El vehículo ya está en el parqueadero"}), 409

        # ¿Existe el vehículo en la BD?
        cur.execute("""
            SELECT v.id_vehiculo, u.id_usuario, u.tipo_usuario
            FROM Vehiculos v
            JOIN Usuarios u ON v.id_usuario = u.id_usuario
            WHERE v.placa = %s AND v.activo = 1
            LIMIT 1
        """, (placa,))
        vehiculo = cur.fetchone()

        id_vehiculo = None
        id_invitado = None
        tiene_mens  = 0

        if vehiculo:
            id_vehiculo, id_usuario, tipo_usuario = vehiculo
            # ¿Mensualidad activa?
            cur.execute("""
                SELECT COUNT(*) FROM Mensualidades
                WHERE id_usuario=%s AND estado='ACTIVA'
                  AND CURDATE() BETWEEN fecha_inicio AND fecha_fin
            """, (id_usuario,))
            tiene_mens = 1 if cur.fetchone()[0] > 0 else 0
        else:
            # Invitado — registrar temporalmente
            nombre    = data.get("nombre", "Invitado").strip()
            documento = data.get("documento", "0").strip()
            import uuid
            token = uuid.uuid4().hex
            cur.execute("""
                INSERT INTO Invitados
                    (nombre, documento, placa, tipo_vehiculo, codigo_qr, fecha_expiracion)
                VALUES (%s, %s, %s, %s, %s, DATE_ADD(NOW(), INTERVAL 24 HOUR))
            """, (nombre, documento, placa, tipo_vehiculo, token))
            id_invitado = cur.lastrowid

        # Insertar registro
        cur.execute("""
            INSERT INTO RegistroEntradaSalida
                (id_vehiculo, id_invitado, placa_detectada, tiene_mensualidad, estado)
            VALUES (%s, %s, %s, %s, 'ACTIVO')
        """, (id_vehiculo, id_invitado, placa, tiene_mens))
        db.commit()

        return jsonify({
            "ok": True,
            "placa":            placa,
            "tiene_mensualidad": bool(tiene_mens),
            "registrado":       bool(vehiculo),
        })
    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); db.close()


@app.route("/api/salida", methods=["POST"])
def registrar_salida():
    """
    Registra la salida y calcula el cobro.
    Body JSON: { placa, metodo? }
    """
    data   = request.get_json(force=True)
    placa  = (data.get("placa") or "").strip().upper()
    metodo = (data.get("metodo") or "EFECTIVO").upper()

    # FIX: tarjeta no existe en BD
    if metodo == "TARJETA":
        metodo = "EFECTIVO"
    
    if not placa:
        return jsonify({"error": "Placa requerida"}), 400

    db = get_db(); cur = db.cursor()
    try:
        # Obtener registro activo
        cur.execute("""
            SELECT id_registro, id_vehiculo, id_invitado,
                   fecha_entrada, tiene_mensualidad
            FROM RegistroEntradaSalida
            WHERE placa_detectada=%s AND estado='ACTIVO'
            LIMIT 1
        """, (placa,))
        reg = cur.fetchone()
        if not reg:
            return jsonify({"error": "No hay registro de entrada activo"}), 404

        id_registro, id_vehiculo, id_invitado, fecha_entrada, tiene_mens = reg
        minutos = int((datetime.now() - fecha_entrada).total_seconds() // 60)
        cobro   = Decimal("0")
        metodo_cobro = "MENSUALIDAD"

        if not tiene_mens:
            # Obtener tipo de usuario y vehículo
            tipo_usuario  = "INVITADO"
            tipo_vehiculo = "CARRO"
            id_usuario    = None
            saldo_actual  = Decimal("0")

            if id_vehiculo:
                cur.execute("""
                    SELECT v.tipo_vehiculo, u.id_usuario, u.tipo_usuario, u.saldo
                    FROM Vehiculos v JOIN Usuarios u ON v.id_usuario=u.id_usuario
                    WHERE v.id_vehiculo=%s
                """, (id_vehiculo,))
                vrow = cur.fetchone()
                if vrow:
                    tipo_vehiculo, id_usuario, tipo_usuario, saldo_actual = vrow
            elif id_invitado:
                cur.execute("SELECT tipo_vehiculo FROM Invitados WHERE id_invitado=%s", (id_invitado,))
                irow = cur.fetchone()
                if irow:
                    tipo_vehiculo = irow[0]

            # Tarifa por minuto
            cur.execute("""
                SELECT valor_minuto FROM Tarifas
                WHERE tipo_usuario=%s AND tipo_vehiculo=%s AND activo=1
                LIMIT 1
            """, (tipo_usuario.upper(), tipo_vehiculo.upper()))
            trow = cur.fetchone()
            tarifa = Decimal(str(trow[0])) if trow else Decimal("0")
            cobro  = tarifa * minutos

            # ¿Cobrar desde saldo o efectivo?
            if metodo == "SALDO" and id_usuario and saldo_actual >= cobro:
                saldo_nuevo = saldo_actual - cobro
                cur.execute("UPDATE Usuarios SET saldo=%s WHERE id_usuario=%s",
                            (saldo_nuevo, id_usuario))
                cur.execute("""
                    INSERT INTO Pagos
                        (id_usuario, id_registro, tipo_pago, monto,
                         saldo_anterior, saldo_posterior, descripcion)
                    VALUES (%s,%s,'COBRO_SALDO',%s,%s,%s,%s)
                """, (id_usuario, id_registro, cobro, saldo_actual, saldo_nuevo,
                      f"Cobro {minutos} min — {placa}"))
                metodo_cobro = "SALDO"
            else:
                cur.execute("""
                    INSERT INTO Pagos
                        (id_usuario, id_invitado, id_registro,
                         tipo_pago, monto, descripcion)
                    VALUES (%s,%s,%s,'COBRO_EFECTIVO',%s,%s)
                """, (id_usuario, id_invitado, id_registro, cobro,
                      f"Cobro efectivo {minutos} min — {placa}"))
                metodo_cobro = "EFECTIVO"

        # Cerrar registro
        cur.execute("""
            UPDATE RegistroEntradaSalida
            SET fecha_salida=%s, minutos_totales=%s,
                valor_cobrado=%s, metodo_cobro=%s, estado='COMPLETADO'
            WHERE id_registro=%s
        """, (datetime.now(), minutos, cobro, metodo_cobro, id_registro))
        db.commit()

        return jsonify({
            "ok":      True,
            "placa":   placa,
            "minutos": minutos,
            "cobro":   float(cobro),
            "metodo":  metodo_cobro,
        })
    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); db.close()


@app.route("/api/historial")
def historial():
    """Historial de sesiones completadas (últimas 100)."""
    db = get_db(); cur = db.cursor()
    try:
        cur.execute("""
            SELECT
                r.id_registro,
                r.placa_detectada  AS placa,
                r.fecha_entrada,
                r.fecha_salida,
                r.minutos_totales,
                r.valor_cobrado,
                r.metodo_cobro,
                r.tiene_mensualidad,
                COALESCE(u.nombre,'Invitado')        AS nombre,
                COALESCE(u.tipo_usuario,'INVITADO')  AS tipo
            FROM RegistroEntradaSalida r
            LEFT JOIN Vehiculos v ON r.id_vehiculo = v.id_vehiculo
            LEFT JOIN Usuarios  u ON v.id_usuario  = u.id_usuario
            WHERE r.estado = 'COMPLETADO'
            ORDER BY r.fecha_salida DESC
            LIMIT 100
        """)
        rows = jsonify_rows(cur.fetchall(), cur)
        return app.response_class(
            json.dumps(rows, default=serial),
            mimetype="application/json"
        )
    finally:
        cur.close(); db.close()


@app.route("/api/pagos")
def pagos():
    """Pagos registrados hoy."""
    db = get_db(); cur = db.cursor()
    try:
        cur.execute("""
            SELECT
                p.id_pago,
                p.fecha_pago,
                p.tipo_pago,
                p.monto,
                r.placa_detectada AS placa,
                COALESCE(u.nombre,'Invitado') AS nombre
            FROM Pagos p
            LEFT JOIN RegistroEntradaSalida r ON p.id_registro = r.id_registro
            LEFT JOIN Usuarios u ON p.id_usuario = u.id_usuario
            WHERE DATE(p.fecha_pago) = CURDATE()
            ORDER BY p.fecha_pago DESC
        """)
        rows = jsonify_rows(cur.fetchall(), cur)
        return app.response_class(
            json.dumps(rows, default=serial),
            mimetype="application/json"
        )
    finally:
        cur.close(); db.close()


@app.route("/api/pago", methods=["POST"])
def registrar_pago():
    """
    Registra un pago manual (mensualidad, recarga o cobro).
    Body JSON: { placa, monto, tipo_pago, metodo }
    """
    data      = request.get_json(force=True)
    placa     = (data.get("placa") or "").strip().upper()
    monto     = Decimal(str(data.get("monto") or 0))
    tipo_pago = data.get("tipo_pago", "RECARGA").upper()

    if not placa or monto <= 0:
        return jsonify({"error": "Placa y monto requeridos"}), 400

    db = get_db(); cur = db.cursor()
    try:
        # Buscar usuario por placa
        cur.execute("""
            SELECT u.id_usuario, u.saldo
            FROM Vehiculos v JOIN Usuarios u ON v.id_usuario=u.id_usuario
            WHERE v.placa=%s AND v.activo=1 LIMIT 1
        """, (placa,))
        urow = cur.fetchone()

        if not urow:
            return jsonify({
                "error": "Placa no registrada en el sistema"
                }), 404

        if tipo_pago == "RECARGA" and urow:
            id_usuario, saldo_ant = urow
            saldo_nuevo = saldo_ant + monto
            cur.execute("UPDATE Usuarios SET saldo=%s WHERE id_usuario=%s",
                        (saldo_nuevo, id_usuario))
            cur.execute("""
                INSERT INTO Pagos (id_usuario, tipo_pago, monto,
                    saldo_anterior, saldo_posterior, descripcion)
                VALUES (%s,'RECARGA',%s,%s,%s,%s)
            """, (id_usuario, monto, saldo_ant, saldo_nuevo,
                  f"Recarga manual — {placa}"))
        elif tipo_pago == "MENSUALIDAD" and urow:
            id_usuario, _ = urow
            cur.execute("""
                INSERT INTO Mensualidades
                    (id_usuario, fecha_inicio, fecha_fin, valor_pagado)
                VALUES (%s, CURDATE(), DATE_ADD(CURDATE(), INTERVAL 30 DAY), %s)
            """, (id_usuario, monto))
            cur.execute("""
                INSERT INTO Pagos (id_usuario, tipo_pago, monto, descripcion)
                VALUES (%s,'MENSUALIDAD',%s,%s)
            """, (id_usuario, monto, f"Mensualidad — {placa}"))
        else:
            # Cobro en efectivo genérico
            id_usuario = urow[0] if urow else None
            cur.execute("""
                INSERT INTO Pagos (id_usuario, tipo_pago, monto, descripcion)
                VALUES (%s,'COBRO_EFECTIVO',%s,%s)
            """, (id_usuario, monto, f"Cobro manual — {placa}"))

        db.commit()
        return jsonify({"ok": True})
    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); db.close()

@app.route("/api/placa-ocr")
def placa_ocr():
    """
    Lee el archivo JSON generado por main.py y devuelve
    la última placa detectada para autocompletar el formulario.
    """
    try:
        with open(JSON_PLACAS, "r") as f:
            datos = json.load(f)
        if datos:
            ultima = datos[-1]
            return jsonify({
                "placa": ultima.get("placa"),
                "fecha": ultima.get("fecha"),
                "hora":  ultima.get("hora"),
            })
        return jsonify({"placa": None})
    except FileNotFoundError:
        return jsonify({"placa": None})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/espacios")
def espacios():
    """
    Devuelve la ocupación espacio por espacio.
    Como la BD no asigna espacios numerados, devuelve los primeros
    N slots con la placa si están ocupados.
    """
    db = get_db(); cur = db.cursor()
    try:
        cur.execute("""
            SELECT placa_detectada
            FROM RegistroEntradaSalida
            WHERE estado='ACTIVO'
            ORDER BY fecha_entrada
        """)
        ocupados = [r[0] for r in cur.fetchall()]
        espacios = []
        for i in range(1, TOTAL_ESPACIOS + 1):
            if i <= len(ocupados):
                espacios.append({
                    "numero": i,
                    "libre":  False,
                    "placa":  ocupados[i - 1],
                })
            else:
                espacios.append({"numero": i, "libre": True, "placa": None})
        return jsonify(espacios)
    finally:
        cur.close(); db.close()

@app.route("/api/usuario", methods=["POST"])
def crear_usuario():
    data = request.get_json(force=True)

    tipo = data.get("tipo", "ESTUDIANTE").upper()

    if tipo not in ["ESTUDIANTE", "DOCENTE", "FUNCIONARIO", "ADMIN"]:
        tipo = "ESTUDIANTE"

    nombre = data.get("nombre", "")
    apellido = data.get("apellido", "")
    documento = data.get("documento", "")
    correo = data.get("correo", "")
    telefono = data.get("telefono", "") or None
    placa = data.get("placa", "").upper()
    mensualidad = data.get("mensualidad", 0)

    if not correo:
        return jsonify({"error": "El correo es obligatorio"}), 400

    if not placa:
        return jsonify({"error": "La placa es obligatoria"}), 400

    conn = get_db()
    cursor = conn.cursor()

    try:
        # 1. Insertar usuario
        cursor.execute("""
            INSERT INTO Usuarios (nombre, apellido, documento, tipo_usuario, correo, telefono, saldo)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (nombre, apellido, documento, tipo, correo, telefono, 0))
        id_usuario = cursor.lastrowid

        # 2. Registrar el vehículo vinculado al usuario
        tipo_vehiculo = data.get("tipo_vehiculo", "CARRO").upper()
        cursor.execute("""
            INSERT INTO Vehiculos (id_usuario, placa, tipo_vehiculo, activo)
            VALUES (%s, %s, %s, 1)
        """, (id_usuario, placa, tipo_vehiculo))

        # 3. Si viene valor de mensualidad, crearla
        if mensualidad and float(mensualidad) > 0:
            cursor.execute("""
                INSERT INTO Mensualidades (id_usuario, fecha_inicio, fecha_fin, valor_pagado)
                VALUES (%s, CURDATE(), DATE_ADD(CURDATE(), INTERVAL 30 DAY), %s)
            """, (id_usuario, mensualidad))
            cursor.execute("""
                INSERT INTO Pagos (id_usuario, tipo_pago, monto, descripcion)
                VALUES (%s, 'MENSUALIDAD', %s, %s)
            """, (id_usuario, mensualidad, f"Mensualidad inicial — {placa}"))

        conn.commit()
    except Exception as e:
        conn.rollback()
        cursor.close()
        conn.close()
        return jsonify({"error": str(e)}), 500

    cursor.close()
    conn.close()

    return jsonify({"ok": True, "id_usuario": id_usuario, "placa": placa})

# ─── MAIN ────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
