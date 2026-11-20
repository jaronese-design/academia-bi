using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace EduData360.Cargador.Servicios;

/// <summary>Error que devolvió el ETL ({"ok": false, ...}); el mensaje se puede mostrar tal cual.</summary>
public class EtlException : Exception
{
    public string Codigo { get; }

    public EtlException(string codigo, string mensaje) : base(mensaje)
    {
        Codigo = codigo;
    }
}

/// <summary>
/// Ejecuta el ETL de Python y lee su respuesta JSON.
///
/// Busca el motor en este orden:
///   1. etl\etl.exe junto al programa (versión empaquetada para entregar).
///   2. etl.py en alguna carpeta superior (modo desarrollo, al ejecutar desde Visual Studio):
///      se ejecuta con "python" (o con "py" si "python" no está en el PATH).
/// La contraseña de Supabase nunca pasa por C#: solo el ETL lee el archivo .env.
/// </summary>
public class EtlService
{
    private static readonly JsonSerializerOptions Json = new() { PropertyNameCaseInsensitive = true };

    // Una sola operación a la vez: dos cargas al mismo tiempo podrían pisarse el historial.
    private readonly SemaphoreSlim _turno = new(1, 1);

    private readonly string? _etlExe;
    private readonly string? _etlPy;
    private string _python = "python";

    /// <summary>Carpeta con datos\, salidas\ y el .env.</summary>
    public string Raiz { get; }

    public bool Encontrado => _etlExe != null || _etlPy != null;

    public string Descripcion => _etlExe != null ? "etl.exe (empaquetado)"
                               : _etlPy != null ? $"etl.py con Python ({_etlPy})"
                               : "no encontrado";

    public EtlService()
    {
        string baseDir = AppContext.BaseDirectory;
        string exe = Path.Combine(baseDir, "etl", "etl.exe");
        if (File.Exists(exe))
        {
            _etlExe = exe;
            Raiz = Path.GetFullPath(baseDir);
            return;
        }

        var dir = new DirectoryInfo(baseDir);
        while (dir != null)
        {
            string py = Path.Combine(dir.FullName, "etl.py");
            if (File.Exists(py))
            {
                _etlPy = py;
                Raiz = dir.FullName;
                return;
            }
            dir = dir.Parent;
        }
        Raiz = Path.GetFullPath(baseDir);
    }

    /// <summary>Ejecuta una orden del ETL y convierte su respuesta en T.</summary>
    public async Task<T> EjecutarAsync<T>(IEnumerable<string> argumentos, IProgress<Progreso>? progreso = null)
    {
        if (!Encontrado)
            throw new EtlException("sin_etl",
                "No se encontró el motor de datos. Debe estar en la carpeta etl\\ junto al programa.");

        var args = argumentos.ToList();
        await _turno.WaitAsync();
        try
        {
            string salida;
            try
            {
                salida = await CorrerAsync(args, progreso);
            }
            catch (Win32Exception) when (_etlPy != null && _python == "python")
            {
                _python = "py";  // en algunas PC Python solo está como "py"
                salida = await CorrerAsync(args, progreso);
            }
            return Interpretar<T>(salida);
        }
        catch (Win32Exception)
        {
            throw new EtlException("sin_python",
                "No se pudo ejecutar Python. Instálalo y marca «Add python.exe to PATH», o usa la versión empaquetada.");
        }
        finally
        {
            _turno.Release();
        }
    }

    private async Task<string> CorrerAsync(List<string> args, IProgress<Progreso>? progreso)
    {
        var psi = new ProcessStartInfo
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
            WorkingDirectory = Raiz,
        };
        if (_etlExe != null)
        {
            psi.FileName = _etlExe;
        }
        else
        {
            psi.FileName = _python;
            if (_python == "py") psi.ArgumentList.Add("-3");
            psi.ArgumentList.Add(_etlPy!);
        }
        foreach (string a in args) psi.ArgumentList.Add(a);
        psi.Environment["EDUDATA_RAIZ"] = Raiz;
        psi.Environment["PYTHONIOENCODING"] = "utf-8";
        psi.Environment["PYTHONUTF8"] = "1";

        using var proceso = new Process { StartInfo = psi };
        var errores = new StringBuilder();
        proceso.ErrorDataReceived += (_, e) =>
        {
            if (e.Data == null) return;
            var p = LeerProgreso(e.Data);
            if (p != null) progreso?.Report(p);
            else lock (errores) errores.AppendLine(e.Data);
        };

        proceso.Start();
        proceso.BeginErrorReadLine();
        string salida = await proceso.StandardOutput.ReadToEndAsync();
        await proceso.WaitForExitAsync();

        if (string.IsNullOrWhiteSpace(salida))
        {
            string detalle;
            lock (errores) detalle = errores.ToString().Trim();
            if (detalle.Length > 600) detalle = "…" + detalle[^600..];
            throw new EtlException("sin_respuesta",
                "El motor de datos terminó sin responder." + (detalle.Length > 0 ? "\n\n" + detalle : ""));
        }
        return salida;
    }

    private static Progreso? LeerProgreso(string linea)
    {
        if (!linea.StartsWith("{\"paso\"")) return null;
        try { return JsonSerializer.Deserialize<Progreso>(linea, Json); }
        catch (JsonException) { return null; }
    }

    private static T Interpretar<T>(string salida)
    {
        // La respuesta es la última línea con JSON.
        string? linea = salida.Split('\n').Select(l => l.Trim()).LastOrDefault(l => l.StartsWith("{"));
        if (linea == null)
            throw new EtlException("respuesta_invalida", "Respuesta inesperada del motor de datos:\n" + salida.Trim());

        using var doc = JsonDocument.Parse(linea);
        var raiz = doc.RootElement;
        bool ok = raiz.TryGetProperty("ok", out var okProp) && okProp.ValueKind == JsonValueKind.True;
        if (!ok)
        {
            string codigo = raiz.TryGetProperty("error", out var c) ? c.GetString() ?? "error" : "error";
            string mensaje = raiz.TryGetProperty("mensaje", out var m) ? m.GetString() ?? "Error desconocido." : "Error desconocido.";
            throw new EtlException(codigo, mensaje);
        }
        return raiz.Deserialize<T>(Json)
               ?? throw new EtlException("respuesta_invalida", "El motor de datos devolvió una respuesta vacía.");
    }

    // --- Órdenes -----------------------------------------------------------
    public Task<Deteccion> DetectarAsync(string carpeta, string? periodo) =>
        EjecutarAsync<Deteccion>(ConPeriodo(new() { "detectar", carpeta }, periodo));

    public Task<ResultadoCarga> CargarAsync(string carpeta, string? periodo, bool sinNube, IProgress<Progreso> progreso)
    {
        var args = ConPeriodo(new() { "cargar", carpeta }, periodo);
        if (sinNube) args.Add("--sin-nube");
        return EjecutarAsync<ResultadoCarga>(args, progreso);
    }

    public Task<ListaMeses> MesesAsync() => EjecutarAsync<ListaMeses>(new[] { "meses" });

    public Task<ResultadoBorrado> BorrarAsync(string periodo, bool sinNube) =>
        EjecutarAsync<ResultadoBorrado>(sinNube ? new[] { "borrar", periodo, "--sin-nube" } : new[] { "borrar", periodo });

    public Task<ListaPapelera> PapeleraAsync() => EjecutarAsync<ListaPapelera>(new[] { "papelera" });

    public Task<ResultadoBorrado> RestaurarAsync(string id, bool sinNube) =>
        EjecutarAsync<ResultadoBorrado>(sinNube ? new[] { "restaurar", id, "--sin-nube" } : new[] { "restaurar", id });

    public Task<ResultadoBorrado> ReconstruirAsync() => EjecutarAsync<ResultadoBorrado>(new[] { "reconstruir" });

    public Task<ListaBitacora> BitacoraAsync() => EjecutarAsync<ListaBitacora>(new[] { "bitacora", "--limite", "1000" });

    public Task<Conexion> ProbarConexionAsync() => EjecutarAsync<Conexion>(new[] { "probar-conexion" });

    public Task<InfoEtl> InfoAsync() => EjecutarAsync<InfoEtl>(new[] { "info" });

    private static List<string> ConPeriodo(List<string> args, string? periodo)
    {
        if (!string.IsNullOrWhiteSpace(periodo))
        {
            args.Add("--periodo");
            args.Add(periodo.Trim());
        }
        return args;
    }
}
