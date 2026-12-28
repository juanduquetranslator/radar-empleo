# Publicar tu Radar de empleo (gratis)

## 1. Supabase (tus datos privados)
1. Crea una cuenta en https://supabase.com y un proyecto nuevo (plan Free).
2. Abre **SQL Editor**, pega todo `supabase.sql` y pulsa **Run**.
3. En **Authentication > Users > Add user**, crea tu usuario con correo y contraseña (marca la confirmación automática).
4. En la configuración de **Authentication**, desactiva **Allow new users to sign up**. No omitas este paso: así nadie más puede registrarse.
5. Copia la **Project URL** y, en **Settings > API Keys**, la clave **publishable**. Nunca la *secret*.
6. Pega ambas entre las comillas de `config.js`.

## 2. GitHub (búsqueda automática y página)
1. En https://github.com pulsa **+ > New repository**. Nombre: `radar-empleo`. Visibilidad: **Public**. Crea.
2. Pulsa **uploading an existing file** y arrastra: `index.html`, `config.js`, `rastrear.py`, `empresas.json`. Pulsa **Commit changes**.
3. **Settings > Pages > Source:** elige **GitHub Actions**.
4. **Add file > Create new file**. Como nombre escribe `.github/workflows/radar.yml`, pega el contenido de ese archivo (está en la carpeta oculta `.github`; también va aparte como `radar.yml`) y haz **Commit changes**.
5. Abre la pestaña **Actions** y espera la marca verde. Si sale una X roja, copia el error y pégamelo.
6. Tu app queda en `https://TU-USUARIO.github.io/radar-empleo/`. Ábrela en el celular y agrégala a la pantalla de inicio.

## Qué es público y qué no
- **Público:** el código, la lista de empresas y las ofertas filtradas (incluidos tus cargos y salarios mínimos).
- **Privado:** tu CV, seguimiento y notas, guardados en Supabase.
- **Nunca subas tu CV a GitHub.**

## Ten en cuenta
- Busca aproximadamente cada 3 horas; GitHub puede retrasarse.
- GitHub pausa las tareas programadas de repositorios sin actividad (unos 60 días). Se reactivan en la pestaña Actions.
- Supabase puede pausar proyectos gratuitos sin uso; se reactivan desde su panel.
- El porcentaje ATS es una estimación por palabras clave, no el puntaje real de ninguna empresa.
