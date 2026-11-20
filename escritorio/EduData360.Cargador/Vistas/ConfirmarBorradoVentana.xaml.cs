using System.Windows;
using System.Windows.Controls;
using EduData360.Cargador.Servicios;

namespace EduData360.Cargador.Vistas;

/// <summary>Pide escribir el periodo (por ejemplo 2026-10) para evitar borrados por un clic accidental.</summary>
public partial class ConfirmarBorradoVentana : Window
{
    private readonly string _periodo;

    public ConfirmarBorradoVentana(Mes mes)
    {
        InitializeComponent();
        _periodo = mes.PeriodoId;
        Titulo.Text = $"¿Borrar {mes.Nombre}?";
        Explicacion.Text = $"Se quitarán {Formato.Entero(mes.Cursos)} cursos de Supabase y la página web dejará de mostrarlos. " +
                           "El archivo pasa a la papelera y puedes restaurarlo después.";
        EtiquetaConfirmar.Text = $"Escribe {_periodo} para confirmar";
        Loaded += (_, _) => CampoConfirmar.Focus();
    }

    private void CampoConfirmar_TextChanged(object sender, TextChangedEventArgs e) =>
        BotonBorrar.IsEnabled = CampoConfirmar.Text.Trim() == _periodo;

    private void Borrar_Click(object sender, RoutedEventArgs e) => DialogResult = true;
}
