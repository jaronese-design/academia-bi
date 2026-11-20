using System;
using System.IO;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using EduData360.Cargador.Servicios;

namespace EduData360.Cargador.Vistas;

public partial class ConfiguracionVista : UserControl, IVistaRefrescable
{
    public event EventHandler<Conexion>? ConexionProbada;

    private InfoEtl? _info;
    private bool _cargando;

    public ConfiguracionVista()
    {
        InitializeComponent();
    }

    public async Task RefrescarAsync()
    {
        _cargando = true;
        CasillaSinInternet.IsChecked = App.Ajustes.ModoSinInternet;
        _cargando = false;

        string raiz = App.Etl.Raiz;
        CampoHistorial.Text = Path.Combine(raiz, "datos", "historico");
        CampoPapelera.Text = Path.Combine(raiz, "datos", "papelera");
        CampoPapelitos.Text = Path.Combine(raiz, "salidas", "papelitos");
        TextoVersion.Text = $"EduData 360 · Cargador v1.0 · motor: {App.Etl.Descripcion} · ExpoTec UA 2026-2";

        try
        {
            _info = await App.Etl.InfoAsync();
            CampoHistorial.Text = _info.Historico;
            CampoPapelera.Text = _info.Papelera;
            CampoPapelitos.Text = _info.Papelitos;
            if (!_info.EnvExiste)
                PintarEstado("Falta el .env", "PeligroFondo", "Peligro",
                             "No existe el archivo .env en " + _info.Raiz + ". Pulsa «Abrir archivo .env» para crearlo.");
        }
        catch (EtlException ex)
        {
            TextoDetalleConexion.Text = ex.Message;
        }
    }

    private async void Probar_Click(object sender, RoutedEventArgs e)
    {
        BotonProbar.IsEnabled = false;
        PintarEstado("Probando…", "Fondo", "Primario", "");
        try
        {
            var c = await App.Etl.ProbarConexionAsync();
            TextoServidor.Text = $"{c.Servidor}:{c.Puerto}";
            TextoUsuarioBd.Text = c.Usuario;
            PintarEstado("Conectado", "ExitoFondo", "Exito",
                         $"En la nube hay {Formato.Entero(c.CursosEnNube)} cursos de {c.PeriodosEnNube} meses.");
            ConexionProbada?.Invoke(this, c);
        }
        catch (EtlException ex)
        {
            PintarEstado("Sin conexión", "PeligroFondo", "Peligro", ex.Message);
            ConexionProbada?.Invoke(this, new Conexion { Conectado = false });
        }
        finally
        {
            BotonProbar.IsEnabled = true;
        }
    }

    private void AbrirEnv_Click(object sender, RoutedEventArgs e)
    {
        string env = _info?.Env ?? Path.Combine(App.Etl.Raiz, ".env");
        if (!File.Exists(env))
        {
            if (!App.Confirmar("No existe el archivo .env. ¿Crearlo con la plantilla para que completes tus datos de Supabase?"))
                return;
            File.WriteAllText(env,
                "# Datos de conexión a Supabase: tu proyecto > botón Connect > pestaña \"Session pooler\".\n" +
                "# Este archivo NO se comparte ni se sube a GitHub.\n" +
                "SUPABASE_HOST=aws-0-us-east-1.pooler.supabase.com\n" +
                "SUPABASE_PORT=5432\n" +
                "SUPABASE_DB=postgres\n" +
                "SUPABASE_USER=postgres.tu_referencia_de_proyecto\n" +
                "SUPABASE_PASSWORD=tu_contraseña_de_la_base\n");
        }
        // Se abre con el Bloc de notas: los archivos sin extensión no tienen programa asociado.
        System.Diagnostics.Process.Start("notepad.exe", $"\"{env}\"");
    }

    private void AbrirCarpeta_Click(object sender, RoutedEventArgs e)
    {
        if (sender is not Button b) return;
        string ruta = b.Tag switch
        {
            "historial" => CampoHistorial.Text,
            "papelera" => CampoPapelera.Text,
            _ => CampoPapelitos.Text,
        };
        App.Abrir(ruta);
    }

    private void SinInternet_Cambio(object sender, RoutedEventArgs e)
    {
        if (_cargando) return;
        App.Ajustes.ModoSinInternet = CasillaSinInternet.IsChecked == true;
        App.Ajustes.Guardar(App.Etl.Raiz);
    }

    private void PintarEstado(string texto, string fondo, string color, string detalle)
    {
        TextoConexion.Text = texto;
        PastillaConexion.Background = (Brush)FindResource(fondo);
        TextoConexion.Foreground = (Brush)FindResource(color);
        TextoDetalleConexion.Text = detalle;
    }
}
