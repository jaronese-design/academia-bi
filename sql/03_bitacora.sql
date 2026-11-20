-- =====================================================================
-- EduData 360 · Bitácora de cargas (la llena el Cargador de escritorio)
-- El ETL también la crea solo la primera vez que registra algo;
-- este archivo es para crearla a mano o para revisarla.
-- =====================================================================
create table if not exists bitacora_cargas (
    id          bigint generated always as identity primary key,
    fecha       timestamp not null,       -- hora de la PC donde se hizo la acción
    usuario     text,                     -- usuario de Windows
    equipo      text,                     -- nombre de la PC
    accion      text not null,            -- Carga, Recarga, Borrado, Restauración, Reconstrucción
    periodo_id  text,                     -- 2026-10 (vacío en reconstrucciones)
    detalle     text,
    resultado   text                      -- correcto, pendiente (solo local) o error
);

-- Consultas útiles:
--   select * from bitacora_cargas order by id desc limit 50;
--   select accion, count(*) from bitacora_cargas group by 1;
