using System.Collections.Generic;
using System.Globalization;
using System.Text.Json.Serialization;

namespace EduData360.Cargador.Servicios;

// Clases que reciben el JSON que devuelve etl.py. Los nombres en [JsonPropertyName]
// son exactamente las claves que escribe el ETL.

public static class Formato
{
    public static readonly CultureInfo Peru = CultureInfo.GetCultureInfo("es-PE");

    public static string Entero(int? n) => n.HasValue ? n.Value.ToString("N0", CultureInfo.InvariantCulture) : "—";

    public static string Porcentaje(double? p) =>
        p.HasValue ? (p.Value * 100).ToString("0.0", CultureInfo.InvariantCulture) + " %" : "—";

    /// <summary>"2026-10-13 14:33" → "13/10/2026 14:33".</summary>
    public static string Fecha(string? iso)
    {
        if (string.IsNullOrWhiteSpace(iso)) return "—";
        string[] formatos = { "yyyy-MM-dd HH:mm:ss", "yyyy-MM-dd HH:mm", "yyyy-MM-dd" };
        return System.DateTime.TryParseExact(iso, formatos, CultureInfo.InvariantCulture,
                   DateTimeStyles.None, out var d)
            ? d.ToString(iso.Length > 10 ? "dd/MM/yyyy HH:mm" : "dd/MM/yyyy", CultureInfo.InvariantCulture)
            : iso;
    }
}

public class InfoNube
{
    [JsonPropertyName("estado")] public string Estado { get; set; } = "";
    [JsonPropertyName("mensaje")] public string Mensaje { get; set; } = "";
    [JsonPropertyName("detalle")] public string? Detalle { get; set; }
    [JsonPropertyName("cursos")] public int Cursos { get; set; }
    [JsonPropertyName("periodos")] public List<string> Periodos { get; set; } = new();

    public bool Actualizado => Estado == "actualizado";
}

public class Deteccion
{
    [JsonPropertyName("periodo_id")] public string PeriodoId { get; set; } = "";
    [JsonPropertyName("nombre")] public string Nombre { get; set; } = "";
    [JsonPropertyName("archivos")] public int Archivos { get; set; }
    [JsonPropertyName("cursos")] public int Cursos { get; set; }
    [JsonPropertyName("cursos_otro_mes")] public int CursosOtroMes { get; set; }
    [JsonPropertyName("ya_existe")] public bool YaExiste { get; set; }
}

public class Aviso
{
    [JsonPropertyName("codigo")] public string Codigo { get; set; } = "";
    [JsonPropertyName("aviso")] public string Texto { get; set; } = "";
}

public class ResultadoCarga
{
    [JsonPropertyName("periodo_id")] public string PeriodoId { get; set; } = "";
    [JsonPropertyName("nombre")] public string Nombre { get; set; } = "";
    [JsonPropertyName("archivos")] public int Archivos { get; set; }
    [JsonPropertyName("cursos_otro_mes")] public int CursosOtroMes { get; set; }
    [JsonPropertyName("cursos")] public int Cursos { get; set; }
    [JsonPropertyName("alumnos")] public int Alumnos { get; set; }
    [JsonPropertyName("sin_docente")] public int SinDocente { get; set; }
    [JsonPropertyName("observaciones")] public int Observaciones { get; set; }
    [JsonPropertyName("calidad")] public double? Calidad { get; set; }
    [JsonPropertyName("tiene_cupo")] public bool TieneCupo { get; set; }
    [JsonPropertyName("ocupacion")] public double? Ocupacion { get; set; }
    [JsonPropertyName("grupos_bajo_50")] public int GruposBajo50 { get; set; }
    [JsonPropertyName("fuente")] public string Fuente { get; set; } = "";
    [JsonPropertyName("avisos")] public List<Aviso> Avisos { get; set; } = new();
    [JsonPropertyName("reemplazo")] public bool Reemplazo { get; set; }
    [JsonPropertyName("respaldo_anterior")] public string? RespaldoAnterior { get; set; }
    [JsonPropertyName("historial")] public string Historial { get; set; } = "";
    [JsonPropertyName("papelitos")] public string Papelitos { get; set; } = "";
    [JsonPropertyName("nube")] public InfoNube Nube { get; set; } = new();
}

public class Mes
{
    [JsonPropertyName("periodo_id")] public string PeriodoId { get; set; } = "";
    [JsonPropertyName("nombre")] public string Nombre { get; set; } = "";
    [JsonPropertyName("cargado")] public string? Cargado { get; set; }
    [JsonPropertyName("archivo")] public string Archivo { get; set; } = "";
    [JsonPropertyName("cursos")] public int Cursos { get; set; }
    [JsonPropertyName("alumnos")] public int Alumnos { get; set; }
    [JsonPropertyName("calidad")] public double? Calidad { get; set; }
    [JsonPropertyName("ocupacion")] public double? Ocupacion { get; set; }
    [JsonPropertyName("grupos_bajo_50")] public int GruposBajo50 { get; set; }
    [JsonPropertyName("fuente")] public string Fuente { get; set; } = "";

    // Textos listos para la tabla
    public string CursosTexto => Formato.Entero(Cursos);
    public string AlumnosTexto => Formato.Entero(Alumnos);
    public string CalidadTexto => Formato.Porcentaje(Calidad);
    public string CargadoTexto => Formato.Fecha(Cargado);
}

public class ListaMeses
{
    [JsonPropertyName("meses")] public List<Mes> Meses { get; set; } = new();
    [JsonPropertyName("total_cursos")] public int TotalCursos { get; set; }
}

public class ResultadoBorrado
{
    [JsonPropertyName("periodo_id")] public string PeriodoId { get; set; } = "";
    [JsonPropertyName("nombre")] public string Nombre { get; set; } = "";
    [JsonPropertyName("cursos")] public int Cursos { get; set; }
    [JsonPropertyName("papelera_id")] public string? PapeleraId { get; set; }
    [JsonPropertyName("respaldo_anterior")] public string? RespaldoAnterior { get; set; }
    [JsonPropertyName("nube")] public InfoNube Nube { get; set; } = new();
}

public class ElementoPapelera
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("periodo_id")] public string PeriodoId { get; set; } = "";
    [JsonPropertyName("nombre")] public string Nombre { get; set; } = "";
    [JsonPropertyName("motivo")] public string Motivo { get; set; } = "";
    [JsonPropertyName("fecha")] public string Fecha { get; set; } = "";
    [JsonPropertyName("cursos")] public int? Cursos { get; set; }
    [JsonPropertyName("alumnos")] public int? Alumnos { get; set; }

    public string Descripcion =>
        (Motivo == "borrado" ? "Borrado" : "Versión reemplazada") + " el " + Formato.Fecha(Fecha)
        + " · " + Formato.Entero(Cursos) + " cursos";
}

public class ListaPapelera
{
    [JsonPropertyName("papelera")] public List<ElementoPapelera> Papelera { get; set; } = new();
}

public class RegistroBitacora
{
    [JsonPropertyName("fecha")] public string Fecha { get; set; } = "";
    [JsonPropertyName("usuario")] public string Usuario { get; set; } = "";
    [JsonPropertyName("equipo")] public string Equipo { get; set; } = "";
    [JsonPropertyName("accion")] public string Accion { get; set; } = "";
    [JsonPropertyName("periodo_id")] public string PeriodoId { get; set; } = "";
    [JsonPropertyName("detalle")] public string Detalle { get; set; } = "";
    [JsonPropertyName("resultado")] public string Resultado { get; set; } = "";

    public string FechaTexto => Formato.Fecha(Fecha);
    public string MesTexto => string.IsNullOrEmpty(PeriodoId) ? "Todos" : PeriodoId;
    public string ResultadoTexto => Resultado switch
    {
        "correcto" => "Correcto",
        "pendiente" => "Pendiente de subir",
        "error" => "Error",
        _ => Resultado,
    };
}

public class ListaBitacora
{
    [JsonPropertyName("registros")] public List<RegistroBitacora> Registros { get; set; } = new();
    [JsonPropertyName("total")] public int Total { get; set; }
}

public class Conexion
{
    [JsonPropertyName("servidor")] public string Servidor { get; set; } = "";
    [JsonPropertyName("puerto")] public int Puerto { get; set; }
    [JsonPropertyName("usuario")] public string Usuario { get; set; } = "";
    [JsonPropertyName("conectado")] public bool Conectado { get; set; }
    [JsonPropertyName("cursos_en_nube")] public int CursosEnNube { get; set; }
    [JsonPropertyName("periodos_en_nube")] public int PeriodosEnNube { get; set; }
}

public class InfoEtl
{
    [JsonPropertyName("version")] public string Version { get; set; } = "";
    [JsonPropertyName("raiz")] public string Raiz { get; set; } = "";
    [JsonPropertyName("env")] public string Env { get; set; } = "";
    [JsonPropertyName("env_existe")] public bool EnvExiste { get; set; }
    [JsonPropertyName("historico")] public string Historico { get; set; } = "";
    [JsonPropertyName("papelera")] public string Papelera { get; set; } = "";
    [JsonPropertyName("papelitos")] public string Papelitos { get; set; } = "";
    [JsonPropertyName("bitacora")] public string Bitacora { get; set; } = "";
    [JsonPropertyName("usuario")] public string Usuario { get; set; } = "";
}

/// <summary>Avance que el ETL informa por stderr: {"paso": "limpiar", "pct": 35, "mensaje": "..."}.</summary>
public class Progreso
{
    [JsonPropertyName("paso")] public string Paso { get; set; } = "";
    [JsonPropertyName("pct")] public int Pct { get; set; }
    [JsonPropertyName("mensaje")] public string Mensaje { get; set; } = "";
}
