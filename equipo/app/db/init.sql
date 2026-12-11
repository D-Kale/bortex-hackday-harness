-- Kevin (Triage Ops): esquema + datos de prueba. Idempotente: se puede correr varias veces.
-- Uso: docker exec -i postgres-kevin psql -U postgres -v ON_ERROR_STOP=1 < db/init.sql

SELECT 'CREATE DATABASE kevin' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'kevin')\gexec
\c kevin

BEGIN;

-- Catálogos ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS prioridades (
  codigo text PRIMARY KEY,
  orden  int  NOT NULL UNIQUE,
  descripcion text NOT NULL
);
INSERT INTO prioridades (codigo, orden, descripcion) VALUES
  ('critico', 1, 'La operación del cliente está detenida o hay riesgo de seguridad o de datos.'),
  ('alto',    2, 'Afecta a varias personas o a un proceso importante, pero hay alternativa.'),
  ('normal',  3, 'Problema puntual de una persona o algo que puede esperar horas.'),
  ('bajo',    4, 'Consulta, solicitud rutinaria o informativa.')
ON CONFLICT (codigo) DO UPDATE SET orden = EXCLUDED.orden, descripcion = EXCLUDED.descripcion;

CREATE TABLE IF NOT EXISTS categorias (
  codigo text PRIMARY KEY,
  descripcion text NOT NULL
);
INSERT INTO categorias (codigo, descripcion) VALUES
  ('facturacion',     'Emisión de facturas, cobros, pagos y cierres contables.'),
  ('accesos',         'Usuarios, contraseñas, permisos y bloqueos de cuentas.'),
  ('infraestructura', 'Servidores, red, equipos, energía y conectividad.'),
  ('seguridad',       'Incidentes de seguridad, virus, fugas o accesos indebidos.'),
  ('reportes',        'Reportes, tableros, exportaciones y datos.'),
  ('soporte',         'Uso del sistema, dudas y errores generales.'),
  ('licencias',       'Vencimientos, renovaciones y cupos de licencias.'),
  ('otro',            'No encaja en otra categoría o no se pudo clasificar.')
ON CONFLICT (codigo) DO UPDATE SET descripcion = EXCLUDED.descripcion;

-- Empleados ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS empleados (
  id         serial PRIMARY KEY,
  nombre     text NOT NULL,
  correo     text NOT NULL UNIQUE,
  categorias text[] NOT NULL DEFAULT '{}',  -- especialidades (códigos de categorias)
  activo     boolean NOT NULL DEFAULT true,
  creado_en  timestamptz NOT NULL DEFAULT now()
);

-- Casos -------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS casos (
  id               serial PRIMARY KEY,
  ref_externa      text UNIQUE,                       -- id del dataset de origen (p. ej. T-0001)
  creado_en        timestamptz NOT NULL DEFAULT now(),
  cliente          text NOT NULL,
  correo           text NOT NULL,
  asunto           text NOT NULL,
  descripcion      text NOT NULL,
  -- lo que dijo el LLM
  prio_llm         text REFERENCES prioridades(codigo),
  categoria_llm    text REFERENCES categorias(codigo),
  motivo           text,
  resumen          text,
  -- decisión final del flujo
  prio_final       text REFERENCES prioridades(codigo),
  categoria_final  text REFERENCES categorias(codigo),
  origen           text CHECK (origen IN ('llm', 'sin_ia', 'humano')),
  revisar          boolean NOT NULL DEFAULT false,
  -- corrección humana (se usa como ejemplo para el LLM)
  prio_humana      text REFERENCES prioridades(codigo),
  categoria_humana text REFERENCES categorias(codigo),
  corregido_en     timestamptz,
  -- asignación
  empleado_id      int REFERENCES empleados(id),
  asignado_en      timestamptz,
  estado           text NOT NULL DEFAULT 'nuevo' CHECK (estado IN ('nuevo', 'asignado', 'en_progreso', 'cerrado'))
);
CREATE INDEX IF NOT EXISTS casos_corregido_idx ON casos (corregido_en DESC) WHERE prio_humana IS NOT NULL;
CREATE INDEX IF NOT EXISTS casos_empleado_abiertos_idx ON casos (empleado_id) WHERE estado IN ('asignado', 'en_progreso');

-- Notificaciones ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS notificaciones (
  id          serial PRIMARY KEY,
  caso_id     int NOT NULL REFERENCES casos(id) ON DELETE CASCADE,
  empleado_id int REFERENCES empleados(id),           -- null = notificación general
  tipo        text NOT NULL CHECK (tipo IN ('critico', 'alto', 'sistema')),
  mensaje     text NOT NULL,
  leida       boolean NOT NULL DEFAULT false,
  creada_en   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS notificaciones_pendientes_idx ON notificaciones (empleado_id) WHERE NOT leida;

-- asignar_caso: empleado activo con la categoría del caso y menos casos abiertos;
-- si nadie tiene esa categoría, el activo con menos carga. Si ya estaba asignado, lo devuelve igual.
CREATE OR REPLACE FUNCTION asignar_caso(p_caso_id int)
RETURNS TABLE (caso_id int, empleado_id int, empleado_nombre text, empleado_correo text,
               prio_final text, categoria_final text, origen text)
LANGUAGE plpgsql AS $$
DECLARE
  v_cat text;
  v_emp int;
BEGIN
  SELECT c.categoria_final, c.empleado_id INTO v_cat, v_emp
  FROM casos c WHERE c.id = p_caso_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'caso % no existe', p_caso_id;
  END IF;

  IF v_emp IS NULL THEN
    SELECT e.id INTO v_emp
    FROM empleados e
    LEFT JOIN casos a ON a.empleado_id = e.id AND a.estado IN ('asignado', 'en_progreso')
    WHERE e.activo
    GROUP BY e.id
    ORDER BY (v_cat = ANY (e.categorias)) DESC, count(a.id), e.id
    LIMIT 1;

    IF v_emp IS NULL THEN
      RAISE EXCEPTION 'no hay empleados activos para asignar el caso %', p_caso_id;
    END IF;

    UPDATE casos SET empleado_id = v_emp, asignado_en = now(), estado = 'asignado'
    WHERE id = p_caso_id;
  END IF;

  RETURN QUERY
  SELECT c.id, e.id, e.nombre, e.correo, c.prio_final, c.categoria_final, c.origen
  FROM casos c JOIN empleados e ON e.id = c.empleado_id
  WHERE c.id = p_caso_id;
END $$;

-- Datos de prueba -----------------------------------------------------------
INSERT INTO empleados (nombre, correo, categorias) VALUES
  ('Ana Martínez',   'ana.martinez@kevin.local',   '{facturacion,licencias}'),
  ('Luis Pérez',     'luis.perez@kevin.local',     '{accesos,seguridad}'),
  ('Carla Gómez',    'carla.gomez@kevin.local',    '{infraestructura,seguridad}'),
  ('Jorge Ruiz',     'jorge.ruiz@kevin.local',     '{reportes,soporte}'),
  ('María López',    'maria.lopez@kevin.local',    '{soporte,accesos,otro}'),
  ('Pedro Castillo', 'pedro.castillo@kevin.local', '{infraestructura,licencias,facturacion}')
ON CONFLICT (correo) DO UPDATE SET nombre = EXCLUDED.nombre, categorias = EXCLUDED.categorias;

-- Casos históricos ya corregidos por una persona, tomados de
-- bortex-hackday-harness/datasets/tickets_10_easy.json. Mapeo:
--   critical→critico, high→alto, medium→normal, low/spam→bajo
--   outage→infraestructura, payment→facturacion, inquiry→soporte, spam→otro
-- (T-0010 es inquiry pero trata de una factura: va a facturacion.)
-- Quedan cerrados para no sumar carga a los empleados.
INSERT INTO casos (ref_externa, creado_en, cliente, correo, asunto, descripcion,
                   prio_final, categoria_final, origen, prio_humana, categoria_humana,
                   corregido_en, estado)
VALUES
  ('T-0001', '2026-03-14T08:22:00-06:00', 'Doña Marta López — Barrio Martha Quezada, Managua', 'cliente1@example.com',
   'Transformador incendiado', 'URGENTE: se incendió el transformador frente a la casa, hay cables en el suelo y olor a quemado.',
   'critico', 'infraestructura', 'humano', 'critico', 'infraestructura', '2026-03-14T09:22:00-06:00', 'cerrado'),
  ('T-0002', '2026-03-14T08:29:17-06:00', 'Cooperativa El Porvenir — León', 'cliente2@example.com',
   'Sin agua potable', 'Sin agua potable desde el martes, tanque comunitario vacío.',
   'alto', 'infraestructura', 'humano', 'alto', 'infraestructura', '2026-03-14T09:29:17-06:00', 'cerrado'),
  ('T-0003', '2026-03-14T08:36:35-06:00', 'Pulpería San Judas — Ciudad Sandino', 'cliente3@example.com',
   'Pago no aplicado', 'Pagué en el agente y el sistema sigue marcando factura vencida.',
   'alto', 'facturacion', 'humano', 'alto', 'facturacion', '2026-03-14T09:36:35-06:00', 'cerrado'),
  ('T-0004', '2026-03-14T08:43:49-06:00', 'Clínica Concepción Palacios — Managua', 'cliente4@example.com',
   'Consulta sobre medidor', 'Consulta: cómo reporto un medidor que gira con el servicio cortado.',
   'normal', 'soporte', 'humano', 'normal', 'soporte', '2026-03-14T09:43:49-06:00', 'cerrado'),
  ('T-0005', '2026-03-14T08:50:05-06:00', 'Taller Los Pipitos — Masaya', 'cliente5@example.com',
   'Horario de oficina', 'Buenos días, ¿tienen oficina en León los sábados?',
   'bajo', 'soporte', 'humano', 'bajo', 'soporte', '2026-03-14T09:50:05-06:00', 'cerrado'),
  ('T-0006', '2026-03-14T08:57:31-06:00', 'Residencial Las Colinas — Managua', 'cliente6@example.com',
   'Inversión cripto', 'Invierta en cripto con retorno 400% esta semana, grupo VIP Nicaragua.',
   'bajo', 'otro', 'humano', 'bajo', 'otro', '2026-03-14T09:57:31-06:00', 'cerrado'),
  ('T-0007', '2026-03-14T09:04:42-06:00', 'Mercado de Oriental — Managua', 'cliente7@example.com',
   'Sin agua ni luz en centro de salud', 'Corte de agua y luz al mismo tiempo en el centro de salud; no podemos esterilizar.',
   'critico', 'infraestructura', 'humano', 'critico', 'infraestructura', '2026-03-14T10:04:42-06:00', 'cerrado'),
  ('T-0008', '2026-03-14T09:11:00-06:00', 'Cyber Café UCA — Managua', 'cliente8@example.com',
   'Fluctuaciones de voltaje', 'Fluctuaciones de voltaje dañaron el refrigerador de vacunas.',
   'alto', 'infraestructura', 'humano', 'alto', 'infraestructura', '2026-03-14T10:11:00-06:00', 'cerrado'),
  ('T-0009', '2026-03-14T09:18:00-06:00', 'Finca El Cortez — Granada', 'cliente9@example.com',
   'Cobro doble', 'Me cobraron doble el recibo de ENACAL del mes de noviembre y el saldo quedó en mora.',
   'alto', 'facturacion', 'humano', 'alto', 'facturacion', '2026-03-14T10:18:00-06:00', 'cerrado'),
  ('T-0010', '2026-03-14T09:25:00-06:00', 'Colegio Calasanz — Managua', 'cliente10@example.com',
   'Detalle de factura', 'Quiero saber el detalle de mi última factura, el monto subió sin aviso.',
   'normal', 'facturacion', 'humano', 'normal', 'facturacion', '2026-03-14T10:25:00-06:00', 'cerrado')
ON CONFLICT (ref_externa) DO NOTHING;

COMMIT;
