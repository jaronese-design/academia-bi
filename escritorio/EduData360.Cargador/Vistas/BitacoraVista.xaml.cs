using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using EduData360.Cargador.Servicios;
using Microsoft.Win32;

namespace EduData360.Cargador.Vistas;

public partial class BitacoraVista : UserControl, IVistaRefrescable
{
    private List<RegistroBitacora> _registros = new();
    private string _filtro = "todas";

    public BitacoraVista()
    {
        InitializeComponent();
    }

    public async Task RefrescarAsync()
    {
        try
        {
            _registros = (await App.Etl.BitacoraAsync()).Registros;
        }
        catch (EtlException ex)
        {
            _registros = new();
            App.Aviso(ex.Message, MessageBoxImage.Warning);
        }
        Filtrar();
    }

    private void Filtro_Checked(object sender, RoutedEventArgs e)
    {
        if (sender is RadioButton r && r.Tag is string filtro)
        {
            _filtro = filtro;
            if (IsLoaded) Filtrar();
        }
    }

    private void Filtrar()
    {
        IEnumerable<RegistroBitacora> lista = _filtro switch
        {
            "cargas" => _registros.Where(r => r.Accion is "Carga" or "Recarga"),
            "borrados" => _registros.Where(r => r.Accion is "Borrado" or "Restauración"),
            "errores" => _registros.Where(r => r.Resultado == "error"),
            _ => _registros,
        };
        var filas = lista.ToList();
        TablaBitacora.ItemsSource = filas;
        TablaBitacora.Visibility = filas.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
        TextoVacio.Visibility = filas.Count > 0 ? Visibility.Collapsed : Visibility.Visible;
    }

    private void Exportar_Click(object sender, RoutedEventArgs e)
    {
        string origen = Path.Combine(App.Etl.Raiz, "datos", "bitacora.csv");
        if (!File.Exists(origen))
        {
            App.Aviso("Todavía no hay nada en la bitácora.");
            return;
        }
        var dialogo = new SaveFileDialog
        {
            Title = "Guardar la bitácora",
            FileName = $"bitacora_edudata360_{DateTime.Now:yyyy-MM-dd}.csv",
            Filter = "Archivo CSV (*.csv)|*.csv",
        };
        if (dialogo.ShowDialog(Window.GetWindow(this)) != true) return;
        try
        {
            File.Copy(origen, dialogo.FileName, overwrite: true);
            App.Aviso("Bitácora guardada en:\n" + dialogo.FileName);
        }
        catch (Exception ex)
        {
            App.Aviso("No se pudo guardar: " + ex.Message, MessageBoxImage.Warning);
        }
    }

    private void Tabla_PreviewMouseWheel(object sender, MouseWheelEventArgs e) => App.ReenviarRueda(sender, e);
}
