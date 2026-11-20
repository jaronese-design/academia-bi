using System;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using EduData360.Cargador.Servicios;
using Microsoft.Win32;

namespace EduData360.Cargador.Vistas;

public partial class CargarVista : UserControl, IVistaRefrescable
{
    /// <summary>Se dispara cuando el historial o Supabase cambiaron.</summary>
    public event EventHandler? DatosCambiaron;

    private readonly Border[] _circulos;
    private readonly TextBlock[] _iconos;
    private Deteccion? _deteccion;
    private ResultadoCarga? _resultado;
    private string? _periodoEsperado;
    private bool _ocupado;

    public CargarVista()
    {
        InitializeComponent();
        _circulos = new[] { Circulo1, Circulo2, Circulo3, Circulo4 };
        _iconos = new[] { Icono1, Icono2, Icono3, Icono4 };
        PintarPasos(-1);
    }

    public Task RefrescarAsync()
    {
        TextoModo.Visibility = App.Ajustes.ModoSinInternet ? Visibility.Visible : Visibility.Collapsed;
        return Task.CompletedTask;
    }

    /// <summary>"Volver a cargar" desde Gestionar meses: pide la carpeta corregida de ese mes.</summary>
    public void IniciarRecarga(string periodo)
    {
        _periodoEsperado = periodo;
        Examinar();
    }

    private void Examinar_Click(object sender, RoutedEventArgs e)
    {
        _periodoEsperado = null;
        Examinar();
    }

    private async void Examinar()
    {
        if (_ocupado) return;
        var dialogo = new OpenFolderDialog
        {
            Title = _periodoEsperado == null
                ? "Elige la carpeta del mes con los reportes de Q10"
                : $"Elige la carpeta corregida de {_periodoEsperado}",
        };
        string entrada = Path.Combine(App.Etl.Raiz, "entrada");
        if (Directory.Exists(entrada)) dialogo.InitialDirectory = entrada;
        if (dialogo.ShowDialog(Window.GetWindow(this)) != true) return;

        CampoCarpeta.Text = dialogo.FolderName;
        PanelPeriodo.Visibility = Visibility.Collapsed;
        CampoPeriodo.Text = "";
        await DetectarAsync();
    }

    private async void DetectarPeriodo_Click(object sender, RoutedEventArgs e) => await DetectarAsync();

    private string? PeriodoManual() =>
        PanelPeriodo.Visibility == Visibility.Visible && !string.IsNullOrWhiteSpace(CampoPeriodo.Text)
            ? CampoPeriodo.Text.Trim()
            : null;

    private async Task DetectarAsync()
    {
        _deteccion = null;
        BotonCargar.IsEnabled = false;
        TextoError.Visibility = Visibility.Collapsed;
        TextoReemplazo.Visibility = Visibility.Collapsed;
        TextoDeteccion.Text = "Revisando la carpeta…";
        Ocupado(true);
        try
        {
            var d = await App.Etl.DetectarAsync(CampoCarpeta.Text, PeriodoManual());
            _deteccion = d;
            TextoDeteccion.Text = $"Periodo detectado: {d.Nombre} ({d.PeriodoId})   ·   " +
                                  $"{d.Archivos} {(d.Archivos == 1 ? "archivo" : "archivos")}   ·   {d.Cursos} cursos encontrados";
            if (d.YaExiste) TextoReemplazo.Visibility = Visibility.Visible;
            if (_periodoEsperado != null && _periodoEsperado != d.PeriodoId)
                MostrarError($"Ojo: querías volver a cargar {_periodoEsperado}, pero esta carpeta es de {d.PeriodoId}.");
        }
        catch (EtlException ex)
        {
            TextoDeteccion.Text = "";
            MostrarError(ex.Message);
            if (ex.Codigo is "falta_periodo" or "periodo_invalido")
            {
                PanelPeriodo.Visibility = Visibility.Visible;
                CampoPeriodo.Focus();
            }
        }
        finally
        {
            Ocupado(false);
        }
    }

    private async void Cargar_Click(object sender, RoutedEventArgs e)
    {
        if (_deteccion == null || _ocupado) return;
        if (_deteccion.YaExiste && !App.Confirmar(
                $"{_deteccion.Nombre} ya está cargado.\n\n¿Reemplazarlo con estos reportes? " +
                "La versión anterior quedará en la papelera."))
            return;

        TextoError.Visibility = Visibility.Collapsed;
        TarjetaResultado.Visibility = Visibility.Collapsed;
        TarjetaProgreso.Visibility = Visibility.Visible;
        Barra.Value = 0;
        TextoPaso.Text = "";
        PintarPasos(0);
        PintarEstado("En proceso", "Fondo", "Primario");
        Ocupado(true);

        var progreso = new Progress<Progreso>(MostrarProgreso);
        try
        {
            _resultado = await App.Etl.CargarAsync(CampoCarpeta.Text, PeriodoManual(),
                                                    App.Ajustes.ModoSinInternet, progreso);
            Barra.Value = 100;
            PintarPasos(4);
            TextoPaso.Text = "";
            MostrarResultado(_resultado);
            _deteccion.YaExiste = true;  // si se vuelve a cargar, ahora sería un reemplazo
            DatosCambiaron?.Invoke(this, EventArgs.Empty);
        }
        catch (EtlException ex)
        {
            PintarEstado("Error", "PeligroFondo", "Peligro");
            TextoPaso.Text = "";
            MostrarError(ex.Message);
        }
        finally
        {
            Ocupado(false);
        }
    }

    private void MostrarProgreso(Progreso p)
    {
        if (!_ocupado) return;  // avisos que llegan tarde, cuando ya terminó
        Barra.Value = p.Pct;
        TextoPaso.Text = p.Mensaje + "…";
        PintarPasos(p.Paso switch
        {
            "extraer" => 0,
            "limpiar" => 1,
            "validar" or "guardar" => 2,
            "subir" => 3,
            "fin" => 4,
            _ => 0,
        });
    }

    private void MostrarResultado(ResultadoCarga r)
    {
        bool nubeOk = r.Nube.Actualizado;
        PintarEstado(nubeOk ? "Completado" : "Guardado solo en local", nubeOk ? "ExitoFondo" : "AlertaFondo",
                     nubeOk ? "Exito" : "Alerta");

        TituloResultado.Text = "3. Resultado de " + r.Nombre;
        ValorCursos.Text = Formato.Entero(r.Cursos);
        ValorAlumnos.Text = Formato.Entero(r.Alumnos);
        ValorCalidad.Text = Formato.Porcentaje(r.Calidad);
        if (r.TieneCupo)
        {
            ValorBajo.Text = Formato.Entero(r.GruposBajo50);
            EtiquetaBajo.Text = "grupos bajo el 50 % del cupo";
        }
        else
        {
            ValorBajo.Text = "—";
            EtiquetaBajo.Text = "este mes no trae cupo (papelitos)";
        }

        CajaNube.Background = (Brush)FindResource(nubeOk ? "ExitoFondo" : "AlertaFondo");
        TextoNube.Foreground = (Brush)FindResource(nubeOk ? "Exito" : "Alerta");
        TextoNube.Text = nubeOk
            ? "Supabase actualizado: la página web y Power BI ya pueden mostrar estos datos (recarga la página)."
            : r.Nube.Mensaje + (string.IsNullOrEmpty(r.Nube.Detalle) ? "" : "\nDetalle: " + r.Nube.Detalle);

        BotonObservaciones.IsEnabled = r.Avisos.Count > 0;
        BotonObservaciones.Content = r.Avisos.Count > 0
            ? $"Ver registros con observaciones ({r.Avisos.Count})"
            : "Sin registros con observaciones";

        string nota = r.Reemplazo ? "Este mes ya existía: se reemplazó y la versión anterior quedó en la papelera. " : "";
        if (r.CursosOtroMes > 0)
            nota += $"Se ignoraron {r.CursosOtroMes} cursos que pertenecen a otro mes.";
        TextoNotaResultado.Text = nota;
        TextoNotaResultado.Visibility = nota.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        TarjetaResultado.Visibility = Visibility.Visible;
    }

    private void VerObservaciones_Click(object sender, RoutedEventArgs e)
    {
        if (_resultado == null || _resultado.Avisos.Count == 0) return;
        var lineas = _resultado.Avisos.Take(40).Select(a => $"• {a.Codigo}: {a.Texto}");
        string texto = string.Join("\n", lineas);
        if (_resultado.Avisos.Count > 40) texto += $"\n… y {_resultado.Avisos.Count - 40} más.";
        App.Aviso("Registros con observaciones:\n\n" + texto);
    }

    private void AbrirAulas_Click(object sender, RoutedEventArgs e)
    {
        if (_resultado == null || string.IsNullOrEmpty(_resultado.Papelitos)) return;
        App.Abrir(Path.GetFullPath(Path.Combine(App.Etl.Raiz, _resultado.Papelitos)));
    }

    // --- Apariencia ----------------------------------------------------------
    private void PintarPasos(int actual)
    {
        for (int i = 0; i < _circulos.Length; i++)
        {
            if (i < actual)
            {
                _circulos[i].Background = (Brush)FindResource("Exito");
                _iconos[i].FontFamily = (FontFamily)FindResource("Iconos");
                _iconos[i].Text = "";  // visto
                _iconos[i].Foreground = Brushes.White;
            }
            else
            {
                _circulos[i].Background = (Brush)FindResource(i == actual ? "Primario" : "Borde");
                _iconos[i].FontFamily = new FontFamily("Segoe UI");
                _iconos[i].Text = (i + 1).ToString();
                _iconos[i].Foreground = i == actual ? Brushes.White : (Brush)FindResource("Tenue");
            }
        }
    }

    private void PintarEstado(string texto, string fondo, string color)
    {
        TextoEstado.Text = texto;
        PastillaEstado.Background = (Brush)FindResource(fondo);
        TextoEstado.Foreground = (Brush)FindResource(color);
    }

    private void MostrarError(string mensaje)
    {
        TextoError.Text = mensaje;
        TextoError.Visibility = Visibility.Visible;
    }

    private void Ocupado(bool ocupado)
    {
        _ocupado = ocupado;
        BotonExaminar.IsEnabled = !ocupado;
        BotonDetectar.IsEnabled = !ocupado;
        BotonCargar.IsEnabled = !ocupado && _deteccion != null;
        Cursor = ocupado ? System.Windows.Input.Cursors.Wait : null;
    }
}
