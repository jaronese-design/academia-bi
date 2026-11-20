# EduData 360 · Publicar la app web (siempre en línea, con link propio)

La app de Streamlit (`app.py`) se publica gratis en **Streamlit Community Cloud** a partir de un
repositorio de GitHub. Lee los datos de Supabase, igual que el Cargador escribe en Supabase:

```
Cargador (.exe)  →  Supabase  ←  app web  https://edudata360.streamlit.app
```

**Se actualiza sola:** la app pregunta a Supabase cada 30 segundos si hubo cambios (una consulta muy liviana).
Si el Cargador sube, borra o restaura un mes, el tablero se vuelve a leer y aparece el aviso
«Llegaron datos nuevos desde el Cargador», sin recargar el navegador.

---

## 1. Subir el código a GitHub (repositorio privado)

Lo más fácil es **GitHub Desktop** (desktop.github.com):

1. *File → Add local repository* → elige la carpeta `academia-bi` → *create a repository* si lo pide.
2. Antes del primer commit, revisa la lista de archivos de la izquierda. **No deben aparecer**:
   `.env`, `datos/`, `entrada/`, `salidas/`, `dist/`. El `.gitignore` ya los excluye; si alguno aparece, avísame.
3. Escribe un mensaje (por ejemplo «Versión inicial») → *Commit to main*.
4. *Publish repository* → deja marcado **Keep this code private** → *Publish*.

El repositorio es privado: el código no queda a la vista. La app sí será pública, porque ya tiene su propio
inicio de sesión (usuario y contraseña o rostro).

## 2. Crear la app en Streamlit Community Cloud

1. Entra a **share.streamlit.io** con tu cuenta de GitHub y autoriza el acceso a repositorios privados
   (*Settings → Linked accounts → GitHub*).
2. *Create app → Deploy a public app from GitHub* y completa:
   - **Repository:** tu_usuario/academia-bi · **Branch:** main · **Main file path:** `app.py`
   - **App URL:** por ejemplo `edudata360` → quedará `https://edudata360.streamlit.app`
3. *Advanced settings*:
   - **Python version:** 3.12
   - **Secrets:** abre `.streamlit/secrets.toml.ejemplo`, cópialo, complétalo con tus datos reales (los mismos
     del `.env`) y pégalo aquí.
4. *Deploy*. La primera vez tarda varios minutos (instala Streamlit, OpenCV, Whisper…).

## 3. Hacer pública la app

Como el repositorio es privado, la app nace privada. Cámbiala en
**tu app → Settings → Sharing → «This app is public and searchable»**.
(Community Cloud permite una sola app privada; las públicas son ilimitadas).

## 4. Que nunca se duerma

La versión gratuita duerme la app tras unas 12 horas sin visitas. El repositorio ya trae un flujo de
GitHub Actions (`.github/workflows/mantener_app_despierta.yml`) que la abre cada 6 horas con un navegador real.

1. GitHub → tu repositorio → **Settings → Secrets and variables → Actions → pestaña Variables**
   → *New repository variable*: nombre `APP_URL`, valor `https://edudata360.streamlit.app`.
2. Pestaña **Actions** → «Mantener la app despierta» → **Run workflow** para probarlo.
   Debe terminar en verde y decir «Visitada: …».

Notas:
- GitHub pausa los flujos programados si el repositorio pasa 60 días sin cambios: con un commit vuelve a activarse.
- Si quieren cero esperas garantizadas (por ejemplo para uso diario en la academia), la alternativa es un
  servidor de pago como Render (unos 7 dólares al mes), que no duerme.

## 5. Probar que se actualiza sola

1. Abre la app publicada e inicia sesión.
2. Con el Cargador, carga (o borra y restaura) un mes.
3. En unos 30 segundos el tablero muestra el aviso y los números nuevos.

## Cambios en el código

Cada vez que hagas *Commit* y *Push* en GitHub Desktop, Streamlit vuelve a publicar la app sola en uno o dos minutos.

## Si algo falla

- **«No se pudieron leer los datos de Supabase»:** revisa los Secrets (que estén entre comillas) y que el
  proyecto de Supabase no esté pausado. Supabase pausa los proyectos gratuitos tras una semana sin actividad;
  se reactiva desde su panel.
- **La app se reinicia o se queda sin memoria al usar el micrófono:** el modelo de voz es lo más pesado.
  En `src/config.py` cambia `VOZ_MODELO = "base"` por `"tiny"`.
- **Ver errores:** en la app publicada, menú inferior derecho *Manage app* → registros (logs).
