using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using EduData360.Cargador.Servicios;

namespace EduData360.Cargador.Vistas;

public partial class MesesVista : UserControl, IVistaRefrescable
{
    /// <summary>"Volver a cargar": la ventana principal abre Cargar mes con ese periodo.</summary>
    public event EventHandler<string>? RecargaSolicitada;

    public event EventHandler? DatosCambiaron;

    private List<Mes> _meses = new();
    private bool _ocupado;

    public MesesVista()
    {
        InitializeComponent();
    }

    public async Task RefrescarAsync()
    {
        if (_ocupado) return;
        try
        {
            _meses = (await App.Etl.MesesAsync()).Meses;
            TablaMeses.ItemsSource = _meses;
            TablaMeses.Visibility = _meses.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
            TextoSinMeses.Visibility = _meses.Count > 0 ? Visibility.Collapsed : Visibility.Visible;

            var papelera = (await App.Etl.PapeleraAsync()).Papelera;
            ListaPapelera.ItemsSource = papelera;
            TextoPapeleraVacia.Visibility = papelera.Count > 0 ? Visibility.Collapsed : Visibility.Visible;
        }
        catch (EtlException ex)
        {
            App.Aviso(ex.Message, MessageBoxImage.Warning);
        }
    }

    private void Recargar_Click(object sender, RoutedEventArgs e)
    {
        if (_ocupado || (sender as FrameworkElement)?.DataContext is not Mes mes) return;
        RecargaSolicitada?.Invoke(this, mes.PeriodoId);
    }

    private async void Borrar_Click(object sender, RoutedEventArgs e)
    {
        if (_ocupado || (sender as FrameworkElement)?.DataContext is not Mes mes) return;
        var confirmar = new ConfirmarBorradoVentana(mes) { Owner = Window.GetWindow(this) };
        if (confirmar.ShowDialog() != true) return;

        await OperarAsync($"Borrando {mes.Nombre}…",
            () => App.Etl.BorrarAsync(mes.PeriodoId, App.Ajustes.ModoSinInternet),
            r => $"{r.Nombre} se movió a la papelera ({Formato.Entero(r.Cursos)} cursos).");
    }

    private async void Restaurar_Click(object sender, RoutedEventArgs e)
    {
        if (_ocupado || (sender as FrameworkElement)?.DataContext is not ElementoPapelera el) return;
        bool hayActual = _meses.Any(m => m.PeriodoId == el.PeriodoId);
        string pregunta = hayActual
            ? $"Ya hay una versión de {el.Nombre} cargada. Si restauras esta, la actual pasará a la papelera.\n\n¿Continuar?"
            : $"¿Restaurar {el.Nombre} ({Formato.Entero(el.Cursos)} cursos)?";
        if (!App.Confirmar(pregunta)) return;

        await OperarAsync($"Restaurando {el.Nombre}…",
            () => App.Etl.RestaurarAsync(el.Id, App.Ajustes.ModoSinInternet),
            r => $"{r.Nombre} volvió al historial ({Formato.Entero(r.Cursos)} cursos).");
    }

    private async void Reconstruir_Click(object sender, RoutedEventArgs e)
    {
        if (_ocupado) return;
        if (!App.Confirmar("Se volverá a subir todo el historial de esta computadora a Supabase, " +
                           "reemplazando lo que haya en la nube.\n\n¿Continuar?"))
            return;
        await OperarAsync("Subiendo todo el historial a Supabase…", App.Etl.ReconstruirAsync,
            r => $"Supabase reconstruido con {Formato.Entero(r.Nube.Cursos)} cursos " +
                 $"({string.Join(", ", r.Nube.Periodos)}).");
    }

    /// <summary>Ejecuta una operación que cambia datos, muestra el resultado y refresca las listas.</summary>
    private async Task OperarAsync(string estado, Func<Task<ResultadoBorrado>> operacion,
                                   Func<ResultadoBorrado, string> textoExito)
    {
        Ocupado(true, estado);
        try
        {
            var r = await operacion();
            if (r.Nube.Actualizado)
                App.Aviso(textoExito(r) + "\n\nSupabase quedó actualizado.");
            else
                App.Aviso(textoExito(r) + "\n\n" + r.Nube.Mensaje, MessageBoxImage.Warning);
            DatosCambiaron?.Invoke(this, EventArgs.Empty);
        }
        catch (EtlException ex)
        {
            App.Aviso(ex.Message, MessageBoxImage.Warning);
        }
        finally
        {
            Ocupado(false, null);
        }
        await RefrescarAsync();
    }

    private void Ocupado(bool ocupado, string? estado)
    {
        _ocupado = ocupado;
        BotonReconstruir.IsEnabled = !ocupado;
        TablaMeses.IsEnabled = !ocupado;
        ListaPapelera.IsEnabled = !ocupado;
        TextoEstado.Text = estado ?? "";
        TextoEstado.Visibility = ocupado ? Visibility.Visible : Visibility.Collapsed;
        Cursor = ocupado ? Cursors.Wait : null;
    }

    private void Tabla_PreviewMouseWheel(object sender, MouseWheelEventArgs e) => App.ReenviarRueda(sender, e);
}
