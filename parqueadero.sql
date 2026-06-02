-- ============================================================
--  SISTEMA DE CONTROL DE PARQUEADERO INSTITUCIONAL
--  Base de datos: MySQL
-- ============================================================

CREATE DATABASE IF NOT EXISTS parqueadero_institucional
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

USE parqueadero_institucional;

-- ============================================================
-- 1. USUARIOS
-- ============================================================

CREATE TABLE Usuarios (
    id_usuario      INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    nombre          VARCHAR(100) NOT NULL,
    apellido        VARCHAR(100) NOT NULL,
    documento       VARCHAR(20) NOT NULL UNIQUE,
    tipo_usuario    ENUM(
        'ESTUDIANTE',
        'DOCENTE',
        'FUNCIONARIO',
        'ADMIN'
    ) NOT NULL,

    correo          VARCHAR(150) NOT NULL UNIQUE,
    telefono        VARCHAR(20),

    saldo           DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    activo          TINYINT(1) NOT NULL DEFAULT 1,

    fecha_registro  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_saldo CHECK (saldo >= 0)

) ENGINE=InnoDB;

-- ============================================================
-- 2. VEHICULOS
-- ============================================================

CREATE TABLE Vehiculos (
    id_vehiculo     INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    id_usuario      INT UNSIGNED NOT NULL,

    placa           VARCHAR(10) NOT NULL UNIQUE,

    tipo_vehiculo   ENUM(
        'CARRO',
        'MOTO',
        'BICICLETA'
    ) NOT NULL DEFAULT 'CARRO',

    marca           VARCHAR(50),
    modelo          VARCHAR(50),
    color           VARCHAR(30),

    activo          TINYINT(1) NOT NULL DEFAULT 1,

    fecha_registro  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_vehiculo_usuario
        FOREIGN KEY (id_usuario)
        REFERENCES Usuarios(id_usuario)
        ON DELETE CASCADE

) ENGINE=InnoDB;

-- ============================================================
-- 3. MENSUALIDADES
-- ============================================================

CREATE TABLE Mensualidades (
    id_mensualidad  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    id_usuario      INT UNSIGNED NOT NULL,

    fecha_inicio    DATE NOT NULL,
    fecha_fin       DATE NOT NULL,

    valor_pagado    DECIMAL(10,2) NOT NULL,

    estado          ENUM(
        'ACTIVA',
        'VENCIDA',
        'CANCELADA'
    ) NOT NULL DEFAULT 'ACTIVA',

    fecha_pago      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    observacion     VARCHAR(255),

    CONSTRAINT fk_mensualidad_usuario
        FOREIGN KEY (id_usuario)
        REFERENCES Usuarios(id_usuario)
        ON DELETE CASCADE,

    CONSTRAINT chk_fechas_mensualidad
        CHECK (fecha_fin > fecha_inicio)

) ENGINE=InnoDB;

-- ============================================================
-- 4. TARIFAS
-- ============================================================

CREATE TABLE Tarifas (
    id_tarifa       INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    tipo_usuario    ENUM(
        'ESTUDIANTE',
        'DOCENTE',
        'FUNCIONARIO',
        'INVITADO'
    ) NOT NULL,

    tipo_vehiculo   ENUM(
        'CARRO',
        'MOTO',
        'BICICLETA'
    ) NOT NULL,

    valor_minuto    DECIMAL(6,2) NOT NULL,

    activo          TINYINT(1) NOT NULL DEFAULT 1,

    fecha_vigencia  DATE NOT NULL DEFAULT (CURRENT_DATE),

    CONSTRAINT uq_tarifa
        UNIQUE(tipo_usuario, tipo_vehiculo)

) ENGINE=InnoDB;

-- ============================================================
-- DATOS TARIFAS
-- ============================================================

INSERT INTO Tarifas (tipo_usuario, tipo_vehiculo, valor_minuto) VALUES
('ESTUDIANTE',  'CARRO',     50.00),
('ESTUDIANTE',  'MOTO',      30.00),
('ESTUDIANTE',  'BICICLETA',  0.00),

('DOCENTE',     'CARRO',     40.00),
('DOCENTE',     'MOTO',      25.00),
('DOCENTE',     'BICICLETA',  0.00),

('FUNCIONARIO', 'CARRO',     40.00),
('FUNCIONARIO', 'MOTO',      25.00),
('FUNCIONARIO', 'BICICLETA',  0.00),

('INVITADO',    'CARRO',     80.00),
('INVITADO',    'MOTO',      50.00),
('INVITADO',    'BICICLETA', 20.00);

-- ============================================================
-- 5. INVITADOS
-- ============================================================

CREATE TABLE Invitados (
    id_invitado      INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    nombre           VARCHAR(100) NOT NULL,
    documento        VARCHAR(20) NOT NULL,

    placa            VARCHAR(10) NOT NULL,

    tipo_vehiculo    ENUM(
        'CARRO',
        'MOTO',
        'BICICLETA'
    ) NOT NULL DEFAULT 'CARRO',

    telefono         VARCHAR(20),

    codigo_qr        VARCHAR(64) NOT NULL UNIQUE,

    qr_valido        TINYINT(1) NOT NULL DEFAULT 1,

    fecha_creacion   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    fecha_expiracion DATETIME NOT NULL,

    creado_por       INT UNSIGNED,

    CONSTRAINT fk_invitado_admin
        FOREIGN KEY (creado_por)
        REFERENCES Usuarios(id_usuario)
        ON DELETE SET NULL

) ENGINE=InnoDB;

-- ============================================================
-- 6. REGISTRO ENTRADA / SALIDA
-- ============================================================

CREATE TABLE RegistroEntradaSalida (
    id_registro        INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    id_vehiculo        INT UNSIGNED NULL,
    id_invitado        INT UNSIGNED NULL,

    placa_detectada    VARCHAR(10) NOT NULL,

    fecha_entrada      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_salida       DATETIME NULL,

    minutos_totales    INT UNSIGNED NULL,

    valor_cobrado      DECIMAL(10,2) NOT NULL DEFAULT 0.00,

    tiene_mensualidad  TINYINT(1) NOT NULL DEFAULT 0,

    metodo_cobro ENUM(
        'MENSUALIDAD',
        'SALDO',
        'EFECTIVO',
        'SIN_COBRO'
    ) NOT NULL DEFAULT 'SALDO',

    estado ENUM(
        'ACTIVO',
        'COMPLETADO',
        'ANULADO'
    ) NOT NULL DEFAULT 'ACTIVO',

    observacion VARCHAR(255),

    CONSTRAINT fk_registro_vehiculo
        FOREIGN KEY (id_vehiculo)
        REFERENCES Vehiculos(id_vehiculo)
        ON DELETE SET NULL,

    CONSTRAINT fk_registro_invitado
        FOREIGN KEY (id_invitado)
        REFERENCES Invitados(id_invitado)
        ON DELETE SET NULL

) ENGINE=InnoDB;

-- ============================================================
-- 7. PAGOS
-- ============================================================

CREATE TABLE Pagos (
    id_pago         INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    id_usuario      INT UNSIGNED NULL,
    id_invitado     INT UNSIGNED NULL,

    id_registro     INT UNSIGNED NULL,

    tipo_pago ENUM(
        'RECARGA',
        'COBRO_SALDO',
        'COBRO_EFECTIVO',
        'MENSUALIDAD'
    ) NOT NULL,

    monto           DECIMAL(10,2) NOT NULL,

    saldo_anterior  DECIMAL(10,2),
    saldo_posterior DECIMAL(10,2),

    descripcion     VARCHAR(255),

    fecha_pago      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_pago_usuario
        FOREIGN KEY (id_usuario)
        REFERENCES Usuarios(id_usuario)
        ON DELETE SET NULL,

    CONSTRAINT fk_pago_invitado
        FOREIGN KEY (id_invitado)
        REFERENCES Invitados(id_invitado)
        ON DELETE SET NULL,

    CONSTRAINT fk_pago_registro
        FOREIGN KEY (id_registro)
        REFERENCES RegistroEntradaSalida(id_registro)
        ON DELETE SET NULL

) ENGINE=InnoDB;

-- ============================================================
-- TRIGGERS VALIDACION
-- ============================================================

DELIMITER $$

CREATE TRIGGER trg_validar_registro_insert
BEFORE INSERT ON RegistroEntradaSalida
FOR EACH ROW
BEGIN

    IF (
        (NEW.id_vehiculo IS NOT NULL AND NEW.id_invitado IS NOT NULL)
        OR
        (NEW.id_vehiculo IS NULL AND NEW.id_invitado IS NULL)
    )
    THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Debe existir SOLO un propietario';
    END IF;

END$$

CREATE TRIGGER trg_validar_registro_update
BEFORE UPDATE ON RegistroEntradaSalida
FOR EACH ROW
BEGIN

    IF (
        (NEW.id_vehiculo IS NOT NULL AND NEW.id_invitado IS NOT NULL)
        OR
        (NEW.id_vehiculo IS NULL AND NEW.id_invitado IS NULL)
    )
    THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Debe existir SOLO un propietario';
    END IF;

END$$

DELIMITER ;

-- ============================================================
-- VISTAS
-- ============================================================

CREATE OR REPLACE VIEW v_vehiculos_adentro AS
SELECT
    r.id_registro,
    r.placa_detectada,
    r.fecha_entrada,

    TIMESTAMPDIFF(
        MINUTE,
        r.fecha_entrada,
        NOW()
    ) AS minutos_dentro,

    CASE
        WHEN r.id_vehiculo IS NOT NULL
            THEN CONCAT(u.nombre, ' ', u.apellido)
        ELSE i.nombre
    END AS propietario,

    CASE
        WHEN r.id_vehiculo IS NOT NULL
            THEN u.tipo_usuario
        ELSE 'INVITADO'
    END AS tipo_usuario,

    r.tiene_mensualidad

FROM RegistroEntradaSalida r

LEFT JOIN Vehiculos v
    ON r.id_vehiculo = v.id_vehiculo

LEFT JOIN Usuarios u
    ON v.id_usuario = u.id_usuario

LEFT JOIN Invitados i
    ON r.id_invitado = i.id_invitado

WHERE r.estado = 'ACTIVO';

-- ============================================================
-- VISTA INGRESOS
-- ============================================================

CREATE OR REPLACE VIEW v_ingresos_diarios AS
SELECT
    DATE(fecha_pago) AS fecha,

    COUNT(*) AS total_transacciones,

    SUM(monto) AS total_recaudado,

    tipo_pago

FROM Pagos

WHERE tipo_pago IN (
    'COBRO_SALDO',
    'COBRO_EFECTIVO'
)

GROUP BY
    DATE(fecha_pago),
    tipo_pago

ORDER BY fecha DESC;

-- ============================================================
-- STORED PROCEDURES
-- ============================================================

DELIMITER $$

-- ============================================================
-- REGISTRAR ENTRADA
-- ============================================================

CREATE PROCEDURE sp_registrar_entrada(
    IN p_placa VARCHAR(10)
)
BEGIN

    DECLARE v_id_vehiculo INT UNSIGNED DEFAULT NULL;
    DECLARE v_id_usuario  INT UNSIGNED DEFAULT NULL;
    DECLARE v_tiene_mens  TINYINT(1) DEFAULT 0;

    -- Buscar vehiculo
    SELECT
        id_vehiculo,
        id_usuario
    INTO
        v_id_vehiculo,
        v_id_usuario
    FROM Vehiculos
    WHERE placa = UPPER(p_placa)
      AND activo = 1
    LIMIT 1;

    -- Verificar duplicado
    IF EXISTS (
        SELECT 1
        FROM RegistroEntradaSalida
        WHERE placa_detectada = UPPER(p_placa)
          AND estado = 'ACTIVO'
    )
    THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Vehiculo ya dentro del parqueadero';
    END IF;

    -- Verificar mensualidad
    IF v_id_usuario IS NOT NULL THEN

        SELECT COUNT(*) > 0
        INTO v_tiene_mens
        FROM Mensualidades
        WHERE id_usuario = v_id_usuario
          AND estado = 'ACTIVA'
          AND CURDATE()
          BETWEEN fecha_inicio AND fecha_fin;

    END IF;

    -- Registrar entrada
    INSERT INTO RegistroEntradaSalida (
        id_vehiculo,
        placa_detectada,
        fecha_entrada,
        tiene_mensualidad,
        estado
    )
    VALUES (
        v_id_vehiculo,
        UPPER(p_placa),
        NOW(),
        v_tiene_mens,
        'ACTIVO'
    );

    SELECT
        LAST_INSERT_ID() AS id_registro,
        v_tiene_mens AS tiene_mensualidad;

END$$

-- ============================================================
-- REGISTRAR SALIDA
-- ============================================================

CREATE PROCEDURE sp_registrar_salida(
    IN p_placa VARCHAR(10)
)
BEGIN

    DECLARE v_id_registro   INT UNSIGNED;
    DECLARE v_id_vehiculo   INT UNSIGNED;
    DECLARE v_fecha_entrada DATETIME;

    DECLARE v_tiene_mens    TINYINT(1);

    DECLARE v_id_usuario    INT UNSIGNED;

    DECLARE v_minutos       INT UNSIGNED;

    DECLARE v_tarifa        DECIMAL(6,2) DEFAULT 0;
    DECLARE v_cobro         DECIMAL(10,2) DEFAULT 0;

    DECLARE v_saldo_actual  DECIMAL(10,2) DEFAULT 0;

    DECLARE v_tipo_usuario  VARCHAR(20);
    DECLARE v_tipo_vehiculo VARCHAR(20);

    DECLARE v_metodo_cobro VARCHAR(20);

    -- Obtener registro
    SELECT
        id_registro,
        id_vehiculo,
        fecha_entrada,
        tiene_mensualidad
    INTO
        v_id_registro,
        v_id_vehiculo,
        v_fecha_entrada,
        v_tiene_mens
    FROM RegistroEntradaSalida
    WHERE placa_detectada = UPPER(p_placa)
      AND estado = 'ACTIVO'
    LIMIT 1;

    IF v_id_registro IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'No existe entrada activa';
    END IF;

    -- Minutos
    SET v_minutos = TIMESTAMPDIFF(
        MINUTE,
        v_fecha_entrada,
        NOW()
    );

    -- Mensualidad
    IF v_tiene_mens = 1 THEN

        SET v_cobro = 0;
        SET v_metodo_cobro = 'MENSUALIDAD';

    ELSE

        -- Datos vehiculo
        SELECT
            v.tipo_vehiculo,
            u.id_usuario,
            u.tipo_usuario,
            u.saldo
        INTO
            v_tipo_vehiculo,
            v_id_usuario,
            v_tipo_usuario,
            v_saldo_actual
        FROM Vehiculos v
        JOIN Usuarios u
            ON v.id_usuario = u.id_usuario
        WHERE v.id_vehiculo = v_id_vehiculo;

        -- Tarifa
        SELECT valor_minuto
        INTO v_tarifa
        FROM Tarifas
        WHERE tipo_usuario = v_tipo_usuario
          AND tipo_vehiculo = v_tipo_vehiculo
          AND activo = 1
        LIMIT 1;

        -- Cobro
        SET v_cobro = v_tarifa * v_minutos;

        -- Cobro saldo
        IF v_saldo_actual >= v_cobro THEN

            UPDATE Usuarios
            SET saldo = saldo - v_cobro
            WHERE id_usuario = v_id_usuario;

            SET v_metodo_cobro = 'SALDO';

            INSERT INTO Pagos (
                id_usuario,
                id_registro,
                tipo_pago,
                monto,
                saldo_anterior,
                saldo_posterior,
                descripcion
            )
            VALUES (
                v_id_usuario,
                v_id_registro,
                'COBRO_SALDO',
                v_cobro,
                v_saldo_actual,
                v_saldo_actual - v_cobro,
                CONCAT('Cobro parqueadero ', UPPER(p_placa))
            );

        ELSE

            SET v_metodo_cobro = 'EFECTIVO';

            INSERT INTO Pagos (
                id_usuario,
                id_registro,
                tipo_pago,
                monto,
                descripcion
            )
            VALUES (
                v_id_usuario,
                v_id_registro,
                'COBRO_EFECTIVO',
                v_cobro,
                CONCAT('Cobro efectivo ', UPPER(p_placa))
            );

        END IF;

    END IF;

    -- Actualizar salida
    UPDATE RegistroEntradaSalida
    SET
        fecha_salida = NOW(),
        minutos_totales = v_minutos,
        valor_cobrado = v_cobro,
        metodo_cobro = v_metodo_cobro,
        estado = 'COMPLETADO'
    WHERE id_registro = v_id_registro;

    -- Resultado
    SELECT
        v_id_registro AS id_registro,
        v_minutos AS minutos,
        v_cobro AS valor_cobrado,
        v_metodo_cobro AS metodo_cobro;

END$$

DELIMITER ;

-- ============================================================
-- INDICES
-- ============================================================

CREATE INDEX idx_vehiculo_placa
ON Vehiculos(placa);

CREATE INDEX idx_registro_placa
ON RegistroEntradaSalida(placa_detectada);

CREATE INDEX idx_registro_estado
ON RegistroEntradaSalida(estado);

CREATE INDEX idx_mensualidad_usuario
ON Mensualidades(id_usuario, estado, fecha_fin);

CREATE INDEX idx_pagos_usuario
ON Pagos(id_usuario, fecha_pago);

CREATE INDEX idx_invitado_qr
ON Invitados(codigo_qr);

-- ============================================================
-- DATOS DE PRUEBA
-- ============================================================

INSERT INTO Usuarios (
    nombre,
    apellido,
    documento,
    tipo_usuario,
    correo,
    saldo
)
VALUES
(
    'Laura',
    'Gomez',
    '1001234567',
    'ESTUDIANTE',
    'laura@uni.edu.co',
    15000
),
(
    'Carlos',
    'Perez',
    '1009876543',
    'DOCENTE',
    'carlos@uni.edu.co',
    50000
),
(
    'Martha',
    'Ruiz',
    '1005554433',
    'FUNCIONARIO',
    'martha@uni.edu.co',
    30000
);

INSERT INTO Vehiculos (
    id_usuario,
    placa,
    tipo_vehiculo,
    marca,
    color
)
VALUES
(
    1,
    'ABC123',
    'MOTO',
    'Yamaha',
    'Rojo'
),
(
    2,
    'XYZ789',
    'CARRO',
    'Renault',
    'Blanco'
),
(
    3,
    'QWE456',
    'CARRO',
    'Chevrolet',
    'Negro'
);

INSERT INTO Mensualidades (
    id_usuario,
    fecha_inicio,
    fecha_fin,
    valor_pagado
)
VALUES
(
    2,
    CURDATE(),
    DATE_ADD(CURDATE(), INTERVAL 30 DAY),
    80000
);