using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using EduData360.Cargador.Servicios;
using EduData360.Cargador.Vistas;

namespace EduData360.Cargador;

public partial class MainWindow : Window
{
    private readonly CargarVista _cargar = new();
    private readonly MesesVista _meses = new();
    private readonly BitacoraVista _bitacora = new();
    private readonly ConfiguracionVista _configuracion = new();

    public MainWindow()
    {
        InitializeComponent();
        TextoUsuario.Text = "Usuario de Windows: " + Environment.UserName;

        _meses.RecargaSolicitada += (_, periodo) =>
        {
            Mostrar("cargar");
            _cargar.IniciarRecarga(periodo);
        };
        _cargar.DatosCambiaron += (_, _) => _ = ActualizarConexionAsync();
        _meses.DatosCambiaron += (_, _) => _ = ActualizarConexionAsync();
        _configuracion.ConexionProbada += (_, conexion) => PintarConexion(conexion, null);

        Mostrar("cargar");
    }

    private async void Ventana_Loaded(object sender, RoutedEventArgs e)
    {
        if (!App.Etl.Encontrado)
        {
            App.Aviso("No se encontró el motor de datos (etl\\etl.exe o etl.py).\n\n" +
                      "Si es la versión para entregar, revisa que la carpeta etl\\ esté junto al programa.",
                      MessageBoxImage.Warning);
        }
        await ActualizarConexionAsync();
    }

    private void Menu_Click(object sender, RoutedEventArgs e)
    {
        if (sender is Button b && b.Tag is string destino) Mostrar(destino);
    }

    private void Mostrar(string destino)
    {
        UserControl vista = destino switch
        {
            "meses" => _meses,
            "bitacora" => _bitacora,
            "configuracion" => _configuracion,
            _ => _cargar,
        };
        Contenido.Content = vista;

        foreach (var (boton, nombre) in new[] { (MenuCargar, "cargar"), (MenuMeses, "meses"),
                                                (MenuBitacora, "bitacora"), (MenuConfiguracion, "configuracion") })
        {
            bool activo = nombre == destino || (destino != "meses" && destino != "bitacora"
                                                && destino != "configuracion" && nombre == "cargar");
            boton.Background = activo ? (Brush)FindResource("MarinoActivo") : Brushes.Transparent;
            boton.Foreground = activo ? Brushes.White : (Brush)FindResource("TextoMenu");
            boton.FontWeight = activo ? FontWeights.SemiBold : FontWeights.Normal;
        }

        if (vista is IVistaRefrescable r) _ = r.RefrescarAsync();
    }

    private async System.Threading.Tasks.Task ActualizarConexionAsync()
    {
        if (App.Ajustes.ModoSinInternet)
        {
            PuntoConexion.Fill = (Brush)FindResource("Acento");
            TextoConexion.Text = "Modo sin internet";
            return;
        }
        try
        {
            PintarConexion(await App.Etl.ProbarConexionAsync(), null);
        }
        catch (EtlException ex)
        {
            PintarConexion(null, ex);
        }
    }

    private void PintarConexion(Conexion? conexion, EtlException? error)
    {
        if (conexion != null && conexion.Conectado)
        {
            PuntoConexion.Fill = new SolidColorBrush(Color.FromRgb(0x4A, 0xDE, 0x80));
            TextoConexion.Text = "Supabase conectado";
        }
        else
        {
            PuntoConexion.Fill = new SolidColorBrush(Color.FromRgb(0xF8, 0x71, 0x71));
            TextoConexion.Text = error?.Codigo == "no_configurado" ? "Falta el archivo .env" : "Sin conexión a Supabase";
        }
    }
}

/// <summary>Pantallas que vuelven a leer sus datos cada vez que se abren.</summary>
public interface IVistaRefrescable
{
    System.Threading.Tasks.Task RefrescarAsync();
}
