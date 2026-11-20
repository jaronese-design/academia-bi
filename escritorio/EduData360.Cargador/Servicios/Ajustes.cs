using System;
using System.IO;
using System.Text.Json;

namespace EduData360.Cargador.Servicios;

/// <summary>Preferencias del Cargador, guardadas en datos\cargador_ajustes.json.</summary>
public class Ajustes
{
    public bool ModoSinInternet { get; set; }

    private static string Ruta(string raiz) => Path.Combine(raiz, "datos", "cargador_ajustes.json");

    public static Ajustes Cargar(string raiz)
    {
        try
        {
            string ruta = Ruta(raiz);
            if (File.Exists(ruta))
                return JsonSerializer.Deserialize<Ajustes>(File.ReadAllText(ruta)) ?? new Ajustes();
        }
        catch (Exception)
        {
            // Archivo dañado o sin permisos: se usan los valores por defecto.
        }
        return new Ajustes();
    }

    public void Guardar(string raiz)
    {
        try
        {
            string ruta = Ruta(raiz);
            Directory.CreateDirectory(Path.GetDirectoryName(ruta)!);
            File.WriteAllText(ruta, JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true }));
        }
        catch (Exception)
        {
            // No es grave: solo se pierde la preferencia al cerrar.
        }
    }
}
