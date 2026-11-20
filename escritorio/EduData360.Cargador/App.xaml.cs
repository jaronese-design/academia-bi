using System.Diagnostics;
using System.IO;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using EduData360.Cargador.Servicios;

namespace EduData360.Cargador;

public partial class App : Application
{
    /// <summary>Motor de datos (ETL en Python) compartido por todas las pantallas.</summary>
    public static EtlService Etl { get; private set; } = null!;

    public static Ajustes Ajustes { get; private set; } = null!;

    protected override void OnStartup(StartupEventArgs e)
    {
        Etl = new EtlService();
        Ajustes = Ajustes.Cargar(Etl.Raiz);

        DispatcherUnhandledException += (_, ev) =>
        {
            MessageBox.Show("Ocurrió un error inesperado:\n\n" + ev.Exception.Message,
                "EduData 360", MessageBoxButton.OK, MessageBoxImage.Error);
            ev.Handled = true;
        };
        base.OnStartup(e);
    }

    /// <summary>Abre una carpeta en el Explorador o un archivo con su programa (Bloc de notas, Excel…).</summary>
    public static void Abrir(string ruta)
    {
        if (!File.Exists(ruta) && !Directory.Exists(ruta))
        {
            MessageBox.Show("Todavía no existe:\n" + ruta, "EduData 360", MessageBoxButton.OK, MessageBoxImage.Information);
            return;
        }
        Process.Start(new ProcessStartInfo(ruta) { UseShellExecute = true });
    }

    public static void Aviso(string texto, MessageBoxImage icono = MessageBoxImage.Information) =>
        MessageBox.Show(texto, "EduData 360", MessageBoxButton.OK, icono);

    public static bool Confirmar(string texto) =>
        MessageBox.Show(texto, "EduData 360", MessageBoxButton.YesNo, MessageBoxImage.Question) == MessageBoxResult.Yes;

    /// <summary>
    /// Las tablas se tragan la rueda del mouse aunque no tengan nada que desplazar;
    /// esto la pasa a la página para que siga bajando.
    /// </summary>
    public static void ReenviarRueda(object sender, MouseWheelEventArgs e)
    {
        if (e.Handled || sender is not UIElement elemento) return;
        e.Handled = true;
        var reenvio = new MouseWheelEventArgs(e.MouseDevice, e.Timestamp, e.Delta)
        {
            RoutedEvent = UIElement.MouseWheelEvent,
            Source = sender,
        };
        (VisualTreeHelper.GetParent(elemento) as UIElement)?.RaiseEvent(reenvio);
    }
}
