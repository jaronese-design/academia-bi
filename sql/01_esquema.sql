-- =====================================================================
-- academia-bi · Esquema de la base de datos en Supabase (PostgreSQL)
-- Ejecutar una sola vez en: Supabase > SQL Editor > New query > Run
-- =====================================================================

-- Extensión para guardar y comparar las huellas de los rostros
create extension if not exists vector;

-- ---------------------------------------------------------------------
-- 1. Modelo en estrella (lo llena main.py en cada carga mensual)
-- ---------------------------------------------------------------------
create table if not exists dim_periodo (
    periodo_id   text primary key,          -- 2026-10
    periodo      text not null,             -- 2026-Octubre
    anio         int,
    mes          int,
    mes_nombre   text,
    fecha_mes    date,
    orden        int
);

create table if not exists dim_docente (
    docente_id   text primary key,          -- giuliana-ganggini
    docente      text not null
);

create table if not exists dim_nivel (
    nivel_corto      text primary key,      -- B09, PI01, BST
    nivel            text,
    programa_codigo  text,
    programa         text,
    orden_programa   int,
    numero           int,
    orden            int
);

create table if not exists dim_aula (
    aula   text primary key,                -- 201
    piso   int,
    orden  int
);

create table if not exists dim_publico (
    publico         text primary key,       -- AD, MX, CH, ?
    publico_nombre  text
);

create table if not exists dim_horario (
    horario_id         text primary key,    -- M-W-F 17:00-18:30
    frecuencia         text,
    frecuencia_nombre  text,
    orden_frecuencia   int,
    horario            text,
    hora_inicio        text,
    hora_fin           text,
    duracion_min       int,
    franja             text,
    turno_agrupado     text,
    orden              int
);

create table if not exists fact_cursos (
    curso_periodo_id  text primary key,     -- 3030|2026-10
    id_curso          text not null,
    periodo_id        text not null references dim_periodo (periodo_id),
    codigo_curso      text,
    nivel_corto       text references dim_nivel (nivel_corto),
    docente_id        text references dim_docente (docente_id),
    aula              text references dim_aula (aula),
    publico           text references dim_publico (publico),
    horario_id        text references dim_horario (horario_id),
    alumnos           int not null default 0,
    valor_parentesis  int,                  -- cupo del grupo (vacío en meses de papelitos)
    fecha_desde       date,
    fecha_hasta       date,
    sin_docente       boolean,
    aviso             text,
    fecha_extraccion  timestamp,
    fuente            text
);

create index if not exists ix_fact_periodo on fact_cursos (periodo_id);

-- Vista plana para Streamlit (y para consultas rápidas)
create or replace view vw_cursos as
select f.*,
       p.periodo, p.anio, p.mes, p.mes_nombre, p.fecha_mes, p.orden as orden_periodo,
       d.docente,
       n.programa, n.orden_programa, n.orden as orden_nivel,
       a.piso,
       pu.publico_nombre,
       h.frecuencia, h.frecuencia_nombre, h.orden_frecuencia, h.hora_inicio, h.hora_fin,
       h.duracion_min, h.franja, h.turno_agrupado
from fact_cursos f
left join dim_periodo p  on p.periodo_id  = f.periodo_id
left join dim_docente d  on d.docente_id  = f.docente_id
left join dim_nivel   n  on n.nivel_corto = f.nivel_corto
left join dim_aula    a  on a.aula        = f.aula
left join dim_publico pu on pu.publico    = f.publico
left join dim_horario h  on h.horario_id  = f.horario_id;

-- ---------------------------------------------------------------------
-- 2. Seguridad de la app (usuarios, rostros y registro de accesos)
-- ---------------------------------------------------------------------
create table if not exists usuarios (
    usuario      text primary key,          -- en minúsculas, sin espacios
    nombre       text not null,
    rol          text not null,             -- Administrador, Dirección, Coordinación
    contrasena   text not null,             -- hash PBKDF2-SHA256 con sal; nunca texto plano
    activo       boolean not null default true,
    creado       timestamptz not null default now()
);

create table if not exists rostros (
    id       bigint generated always as identity primary key,
    usuario  text not null references usuarios (usuario) on delete cascade,
    huella   vector(128) not null,          -- vector de 128 números (OpenCV SFace); no es la foto
    creado   timestamptz not null default now()
);

create table if not exists accesos (
    id       bigint generated always as identity primary key,
    usuario  text,
    metodo   text not null,                 -- contrasena | rostro
    exito    boolean not null,
    fecha    timestamptz not null default now()
);

create index if not exists ix_rostros_usuario on rostros (usuario);

-- ---------------------------------------------------------------------
-- 3. Seguridad de Supabase
-- La app, main.py y Power BI se conectan directo a PostgreSQL.
-- Activar RLS sin políticas cierra la API pública de Supabase:
-- nadie puede leer estas tablas con la clave "anon" desde internet.
-- ---------------------------------------------------------------------
alter table dim_periodo enable row level security;
alter table dim_docente enable row level security;
alter table dim_nivel   enable row level security;
alter table dim_aula    enable row level security;
alter table dim_publico enable row level security;
alter table dim_horario enable row level security;
alter table fact_cursos enable row level security;
alter table usuarios    enable row level security;
alter table rostros     enable row level security;
alter table accesos     enable row level security;

-- La vista respeta los permisos de quien consulta (no se expone por la API)
alter view vw_cursos set (security_invoker = on);
