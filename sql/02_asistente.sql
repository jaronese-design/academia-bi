-- =====================================================================
-- academia-bi · Asistente IA (consultas en lenguaje natural con Claude)
-- Ejecutar una sola vez en: Supabase > SQL Editor > New query > Run
--
-- ANTES de ejecutar: cambia CAMBIA_ESTA_CONTRASENA (abajo, en el paso 3)
-- por una contraseña larga solo para el asistente, y ponla también en el
-- archivo .env como ASISTENTE_DB_PASSWORD. No la compartas en el chat.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Esquema aparte con una sola vista: lo único que el asistente puede ver.
--    No contiene usuarios, contraseñas, rostros ni accesos.
-- ---------------------------------------------------------------------
create schema if not exists asistente;

create or replace view asistente.cursos as
select
    f.periodo_id,                                   -- 2026-10
    p.periodo,                                      -- 2026-Octubre
    p.anio,
    p.mes,
    p.mes_nombre,
    p.orden                                   as orden_periodo,
    f.id_curso,
    f.codigo_curso,
    f.nivel_corto,                                  -- B09, PI01, BST
    n.nivel,
    n.programa,                                     -- Basic, Pre Intermediate...
    n.orden_programa,
    n.orden                                   as orden_nivel,
    coalesce(d.docente, 'Por asignar')        as docente,
    coalesce(f.docente_id, 'por-asignar') = 'por-asignar' as sin_docente,
    f.aula,
    a.piso,
    f.publico,                                      -- AD, MX, CH
    pu.publico_nombre,                              -- Adultos, Mixto, Niños
    h.frecuencia,                                   -- M-W-F, TUE-THU, SATURDAY, SUNDAY
    h.frecuencia_nombre,                            -- Lun-Mié-Vie, Mar-Jue, Sábado, Domingo
    h.orden_frecuencia,
    h.horario,
    h.hora_inicio,
    h.hora_fin,
    h.duracion_min,
    h.franja,                                       -- Mañana, Tarde, Noche
    h.turno_agrupado,
    case h.frecuencia when 'M-W-F' then 3 when 'TUE-THU' then 2 else 1 end as sesiones_semana,
    round(coalesce(h.duracion_min, 0)
          * (case h.frecuencia when 'M-W-F' then 3 when 'TUE-THU' then 2 else 1 end) / 60.0, 2)
                                              as horas_semanales,
    f.alumnos,
    f.valor_parentesis                        as cupo,  -- vacío en los meses cargados desde papelitos
    case when f.valor_parentesis > 0
         then round(f.alumnos::numeric / f.valor_parentesis, 4) end as ocupacion,
    nullif(f.aviso, '')                       as observacion,
    f.fecha_desde,
    f.fecha_hasta,
    f.fuente
from public.fact_cursos f
left join public.dim_periodo p  on p.periodo_id  = f.periodo_id
left join public.dim_docente d  on d.docente_id  = f.docente_id
left join public.dim_nivel   n  on n.nivel_corto = f.nivel_corto
left join public.dim_aula    a  on a.aula        = f.aula
left join public.dim_publico pu on pu.publico    = f.publico
left join public.dim_horario h  on h.horario_id  = f.horario_id;

-- ---------------------------------------------------------------------
-- 2. Registro de las preguntas hechas al asistente (auditoría)
-- ---------------------------------------------------------------------
create table if not exists public.consultas_ia (
    id            bigint generated always as identity primary key,
    usuario       text,
    pregunta      text not null,
    consulta_sql  text,
    filas         int,
    exito         boolean not null,
    error         text,
    fecha         timestamptz not null default now()
);
alter table public.consultas_ia enable row level security;

-- ---------------------------------------------------------------------
-- 3. Usuario de base de datos SOLO LECTURA para el asistente
-- ---------------------------------------------------------------------
do $$
begin
    if not exists (select from pg_roles where rolname = 'asistente_lector') then
        create role asistente_lector login;
    end if;
end $$;

alter role asistente_lector password 'CAMBIA_ESTA_CONTRASENA';
alter role asistente_lector connection limit 5;
alter role asistente_lector set default_transaction_read_only = on;   -- no puede escribir nada
alter role asistente_lector set statement_timeout = '8s';             -- corta consultas pesadas
alter role asistente_lector set search_path = asistente;

grant usage  on schema asistente        to asistente_lector;
grant select on asistente.cursos        to asistente_lector;

-- ---------------------------------------------------------------------
-- 4. Verificación: debe mostrar true, false, false, false
-- ---------------------------------------------------------------------
select has_table_privilege('asistente_lector', 'asistente.cursos', 'select')  as puede_ver_cursos,
       has_table_privilege('asistente_lector', 'public.usuarios', 'select')   as puede_ver_usuarios,
       has_table_privilege('asistente_lector', 'public.rostros', 'select')    as puede_ver_rostros,
       has_table_privilege('asistente_lector', 'public.fact_cursos', 'insert') as puede_escribir;
