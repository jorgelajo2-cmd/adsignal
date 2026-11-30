# Lección 4: el informe en menos de 5 minutos

**Objetivo:** que el informe se empiece a generar en cuanto alguien lo pide.

Generar, publicar y enviar tarda unos 2 minutos (medido el 30/11/2026 con dos informes en la misma ejecución). Lo lento era la espera: el flujo solo arrancaba con el programador de GitHub, que pone «cada 15 minutos» pero en la práctica lo lanza cada hora o más.

La solución es que **Make avise a GitHub** nada más guardar la solicitud:

```
Landing ─► Make: webhook ─► Sheets "Solicitudes" ─► HTTP: "GitHub, arranca"
                                                          │ segundos
                                                          ▼
                                    GitHub Actions: generar ─► publicar ─► email
```

El programador se queda como respaldo: si el aviso falla, la solicitud se atiende igualmente, más tarde.

---

## Paso 1: una clave de GitHub que solo sirva para esto (5 min)

1. Entra en https://github.com/settings/personal-access-tokens/new
2. **Token name:** `adsignal-make`.
3. **Expiration:** la más larga que te deje. Apunta la fecha en el calendario: cuando caduque, los informes volverán a tardar una hora.
4. **Repository access:** *Only select repositories* → `adsignal`.
5. **Permissions** → *Repository permissions* → **Actions: Read and write**. Nada más (*Metadata* se marca solo).
6. **Generate token** y cópialo. Solo se muestra una vez.

> La clave se pega únicamente en Make. Nunca en el chat, en el código ni en la web.

## Paso 2: el módulo en Make (10 min)

1. Abre el escenario del formulario y añade, **después** de *Google Sheets → Add a Row*, el módulo **HTTP → Make a request**.
2. En **Authentication type** elige **API key** y pulsa **Create a connection**. Así la clave se guarda cifrada y no se ve en el módulo:

| Campo de la conexión | Valor |
|---|---|
| Connection name | `GitHub adsignal` |
| API Key | `Bearer`, un espacio y tu clave |
| API key placement | *In the header* |
| API key parameter name | `Authorization` |
| Allowed service origins | `https://api.github.com` |

3. Rellena el resto del módulo:

| Campo | Valor |
|---|---|
| URL | `https://api.github.com/repos/jorgelajo2-cmd/adsignal/actions/workflows/adsignal.yml/dispatches` |
| Method | `POST` |
| Header `Accept` | `application/vnd.github+json` |
| Header `X-GitHub-Api-Version` | `2022-11-28` |
| Body content type | `application/json` |
| Body input method | *JSON string* |
| Body content | `{"ref":"main"}` |

4. Clic derecho en el módulo → **Add error handler** → **Skip**. Así, si GitHub falla, Make no desactiva el escenario y la fila queda guardada. Ese fallo no avisa: si los informes se retrasan, mira el historial de Make.
5. Comprueba que el escenario se ejecuta **Immediately** (al llegar los datos) y guarda.

Cada solicitud gasta un crédito más de Make.

## Paso 3: la prueba

1. Pide un informe en la web.
2. En la pestaña **Actions** del repositorio debe aparecer en segundos una ejecución de `adsignal` lanzada a mano (*workflow_dispatch*).
3. El email debe llegar en 2 o 3 minutos.

Si no aparece la ejecución, mira en el historial de Make la respuesta del módulo HTTP:

| Respuesta | Qué pasa |
|---|---|
| 200 o 204 | Correcto |
| 401 | La clave está mal copiada o ha caducado |
| 403 o 404 | A la clave le falta el permiso *Actions* o el repositorio |

Probado el 30/11/2026 desde el formulario: el flujo generó, publicó y envió el informe en poco más de un minuto.

## Qué puede hacer que tarde más

- **Meta limita las peticiones:** el motor espera y reintenta.
- **Meta bloquea el acceso** (token caducado o app restringida): la solicitud queda `pendiente` y se entrega cuando vuelva. GitHub te avisa por email la primera vez y, si sigue, una vez al día como máximo por la misma solicitud.
- **Muchas solicitudes a la vez:** se atienden en tandas de 10.
