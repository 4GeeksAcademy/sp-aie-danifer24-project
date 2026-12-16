# Auditoría OWASP Top 10:2025 — Nexova

**Estado: borrador, auditoría y correcciones críticas pendientes.** Se usa exclusivamente [OWASP Top 10:2025](https://top10.owasp.org/2025/): A02 es configuración incorrecta, A03 cadena de suministro, A04 criptografía y A05 inyección; la numeración del briefing corresponde a otra edición.

## Alcance y límites

El alcance comprende selección/scoring, RAG de candidatos, soporte, prospección, frontends y MCP/proxies del fork, desde `f1fedeb` y sus cambios locales. Hay agente de soporte, grafo de conocimiento, RFP, API, dashboards y configuración MCP; no se ha demostrado que el RAG use candidatos ni que existan todos los flujos de scoring y prospección. La política de contenidos restringe parte de `data/pipelines` y los archivos de bloqueo; los hallazgos afectados no tienen triaje individual. Se usaron informes existentes, sin repetir escaneos masivos. La evidencia local o histórica no acredita el despliegue actual.

Estados: **Hallazgo** = observación concreta que requiere evaluación o corrección; **Parcial** = hay evidencia, pero no basta para concluir; **Pendiente** = no hay evidencia suficiente; **N/V** = componente o aplicación a ese componente no verificados. Ninguno equivale a «seguro».

## Línea base de servidor y red

La evidencia histórica revisada en esta conversación indicaba que el 2026-12-12 se deshabilitó `PermitRootLogin`, se comprobó una sesión independiente `deploy` con `sudo` y se activó UFW con entrada TCP 22, 80 y 443. Es evidencia histórica, no una nueva comprobación del servidor. Faltaba verificar permisos de archivos, reglas del proveedor, red y exposición efectiva de Docker. La autenticación SSH por contraseña seguía habilitada.

El [Compose versionado](../../docker-compose.yml) publica Qdrant 6333/6334, Redis 6379, Flower 5555, MCP 8010 y puertos de API/UI sin limitar explícitamente la interfaz de host; usa `--reload` en API. Esto **no demuestra** la exposición del despliegue VPS. Deben comprobarse desde el exterior y mantenerse privadas las bases de datos, Redis, Qdrant, MCP y puertos de depuración no necesarios. HTTPS/TLS, filtrado del proveedor, UID efectivo y permisos aún no están verificados.

## Matriz de evaluación por carril

| Categoría 2025 | Backend | Frontend | Agente / MCP |
| --- | --- | --- | --- |
| **A01 Control de acceso** | **Corregido y verificado parcialmente:** el [listado de usuarios](../../services/api/routes/users.py) limita a cada no administrador a su propia cuenta; las lecturas de [productos](../../services/api/routers/inventory.py) requieren sesión. La [consulta de conocimiento](../../services/api/routes/knowledge.py) no declara dependencia de usuario y queda pendiente de evaluar. | **Parcial:** el cliente y el proxy de inventario exigen sesión; el desarrollador confirmó que los productos de prueba cargan. Falta comprobar otros flujos con dos usuarios. | **Parcial:** `/agent` exige usuario y genera scopes de lectura; verificar autorización efectiva de tools, aislamiento de candidatos/clientes y vía WebSocket. |
| **A02 Configuración incorrecta** | **Hallazgo:** Compose publica servicios internos y API usa `--reload`; [Dockerfile de API](../../services/Dockerfile) no declara `USER`. Configuración de producción pendiente. | **Hallazgo:** [Dockerfile de UI](../../uis/Dockerfile) no declara `USER`; comprobar UID efectivo y seguridad del despliegue. | **Pendiente:** publicación y autenticación MCP, scopes reales y acceso a debug; no se infiere la red del VPS desde Compose. |
| **A03 Cadena de suministro** | **Hallazgo de escáner:** queda un registro crítico según Trivy; el desarrollador lo identifica como python-jose. Aplicabilidad y versión instalada pendientes de triaje autorizado. | **Parcial:** los manifiestos declaran Next `^16.4.1`; falta verificar bloqueo, builds e imágenes desplegadas. | **Pendiente:** dependencias, imágenes y procedencia de herramientas/modelos. |
| **A04 Fallas criptográficas** | **Parcial:** [JWT](../../services/api/security.py) requiere clave configurada, firma HS256 y expiración. Falta verificar fortaleza, rotación, almacenamiento y TLS. | **Pendiente:** TLS, cookies/tokens y exposición en navegador. | **Pendiente:** protección de CV, claves LLM/ATS y transporte entre componentes y proveedores. |
| **A05 Inyección** | **Pendiente:** validar entradas, consultas SQL y ejecución sobre datos de prueba. | **Corregido y probado:** el chat muestra la respuesta final sin fragmentos intermedios. | **Parcial:** el filtro previo ahora rechaza la frase sintética probada; no garantiza resistencia a otras variantes. Ver [informe NIST](informe-nist.md). |
| **A06 Diseño inseguro** | **Pendiente:** comprobar autorización por operación y confirmaciones antes de acciones irreversibles. | **Hallazgo:** una aprobación RFP quedó atribuida a una persona distinta de la cuenta que aprobó. | **Parcial:** hay interrupciones de aprobación RFP; el alcance de las confirmaciones y su evidencia figuran en el [informe NIST](informe-nist.md#manage-acciones-que-requieren-confirmación-humana). |
| **A07 Fallas de autenticación** | **Parcial:** login verifica bcrypt; JWT tiene expiración y validación de firma/usuario. Rate limiting y políticas de sesión no se han demostrado. | **Pendiente:** expiración, cierre de sesión y almacenamiento de credenciales. | **Corregido parcialmente:** el cliente ya no coloca el token en la URL WebSocket; lo envía en el primer mensaje. Revocación, WSS, protección de fotogramas y logs, y sesiones ajenas pendientes. |
| **A08 Integridad de software o datos** | **Pendiente:** verificar integridad de artefactos, actualizaciones y datos recibidos. | **Pendiente:** verificar build y procedencia de recursos. | **Pendiente:** fuentes RAG, memoria, herramientas y procedencia de respuestas. |
| **A09 Registro y alertas** | **Parcial:** tres alertas Semgrep en [email.py](../../services/api/services/email.py) parecen falsos positivos: registran tipo de excepción o estado HTTP, no clave ni token; revisar otros logs. | **Pendiente:** revisar datos personales y credenciales en registros y telemetría. | **Hallazgo:** [agent.py](../../services/api/routes/agent.py) registra la pregunta completa cuando bloquea un guardrail; valorar exposición de datos y sanitización. Alertas y retención pendientes. |
| **A10 Manejo de condiciones excepcionales** | **Pendiente:** probar errores de backend y fallos de dependencias sin exposición de detalles ni respuestas inseguras. | **Pendiente:** probar errores de red y comportamiento de proxies. | **Pendiente:** probar fallos de modelo, MCP y guardrails; verificar que no se ejecuten acciones inseguras al fallar. |

### Comprobación local de acceso anónimo

El 2026-12-15 se enviaron peticiones `GET` sin credenciales a la API local. Resultados: `/users` → HTTP 401; `/agent/guardrail-stats` → HTTP 401; `/inventory/products` → HTTP 200. No se registraron los datos de respuesta. Esto confirma que la ruta de inventario responde sin autenticación en este entorno; falta determinar si su información debe ser pública. No demuestra el aislamiento entre usuarios autenticados.

Antes de la corrección, en una prueba manual con una cuenta A de rol `user`, `GET /users` respondió HTTP 200 y el desarrollador observó dos cuentas distintas de la suya en el listado. El desarrollador seleccionó después la cuenta B y comunicó que `GET /users/{id}` desde A respondió HTTP 403. No se conservaron correos ni identificadores. La prueba demostró el rechazo del detalle, pero no evitó la exposición del listado ni acreditó el aislamiento de candidatos o clientes.

**Después, 2026-12-15:** se acordó que solo `admin` liste todas las cuentas y que los demás roles vean únicamente la propia. En una comprobación HTTP aislada con usuarios sintéticos y TinyDB en memoria, `admin` recibió las tres cuentas y `user` y `manager` solo la propia; el detalle ajeno devolvió 403. Tanto el listado como el detalle de productos devolvieron 401 sin credenciales y 200 con una cuenta autenticada en esa comprobación. En la API local activa, ambas rutas devolvieron 401 sin credenciales; el desarrollador confirmó que la interfaz autenticada muestra los productos de prueba. El aislamiento de candidatos y clientes sigue sin probarse.

En una comprobación posterior contra la API local, se generó una credencial de prueba para un usuario activo de rol `user`: `/users` devolvió HTTP 200 y una sola cuenta, coincidente con la propia. No se registraron credenciales, correos ni identificadores. El listado de administrador no se ha probado en la API activa.

Se ejecutaron 20 pruebas existentes de autenticación e inventario con el arranque de base sustituido y SQLite de prueba, sin usar la base compartida, y pasó el lint de los archivos de cliente modificados. Los seeders se ejecutaron con autorización en bases identificadas por el desarrollador como de prueba: insertaron 15 proveedores, 7 productos, 3 entradas y 3 salidas. No se registraron datos personales.

### Credencial WebSocket

**Antes:** el cliente incorporaba el token de sesión en la URL; se observó su exposición en avisos de consola. **Después:** el [cliente](../../uis/backoffice/app/knowledge/page.tsx) conecta sin token en la URL y lo envía en el primer mensaje; la [API](../../services/api/routes/agent.py) exige autenticación antes de recuperar la sesión o emitir su historial y cierra las conexiones no autenticadas tras diez segundos. La comprobación aislada cubrió credenciales inválidas, sesión ajena, mensaje inválido y timeout; las pruebas existentes del chat dieron `6 passed`. Se comprobó que la interfaz local sirve el cliente actualizado y el desarrollador confirmó que el chat conecta y responde.

El token sigue siendo accesible en los fotogramas WebSocket y requiere WSS en producción; no deben registrarse ni compartirse sus contenidos. La corrección no revoca los tokens expuestos anteriormente: su revocación o rotación debe evaluarse por separado. No se ha verificado TLS/WSS en el despliegue.

## Escáneres aportados

Los informes de la raíz pueden contener información sensible. No se reproducen secretos ni fragmentos de archivos restringidos.

- **Semgrep 1.188.0:** 375 archivos declarados, 6 resultados (1 `ERROR`, 5 `WARNING`) y 2 errores de análisis parcial; por tanto la cobertura no está completa. Entre los resultados revisables hay una alerta por falta de `USER` en UI y tres alertas de logs en `email.py` valoradas arriba como probables falsos positivos. Los demás resultados y errores requieren triaje autorizado.
- **Gitleaks:** el JSON contiene `[]`. Sin metadatos de comando, referencias, exclusiones ni código de salida no acredita cobertura completa ni ausencia de secretos. En una ejecución comunicada anteriormente se indicaron 443 commits y ningún hallazgo; no se ha acreditado que corresponda a este JSON.
- **Trivy 0.77.0 anterior:** informe de tipo `repository`, generado el 2026-12-15 a las 15:37 UTC; 4 grupos y 84 registros: 21 `CRITICAL` y 63 `HIGH`, con 52 identificadores distintos y 82 registros que indican versión corregida.
- **Trivy 0.77.0 nuevo:** informe de tipo `repository`, generado el 2026-12-15 a las 16:40 UTC; 7 grupos y 5 registros: 1 `CRITICAL` y 4 `HIGH`, con 5 identificadores distintos. No acredita análisis de imágenes ni versiones desplegadas.

Los registros pueden repetir identificadores entre grupos. La severidad es la del escáner: aplicabilidad, explotabilidad y criticidad para Nexova no se han confirmado. **Los dos informes Trivy tienen distinto número de grupos**, por lo que las cifras no son por sí solas una comparación equivalente ni identifican qué CVE desapareció.

El desarrollador comunica que actualizó Next, ejecutó `npm audit fix` sin `--force` y actualizó Pillow para resolver los críticos de Next, cross-spawn y Pillow. En los tres manifiestos accesibles se ha verificado la declaración `next: ^16.4.1`; [pyproject.toml](../../pyproject.toml) declara `pillow>=13.0.0` y `requires-python >=3.11`. No se han verificado las versiones resueltas en los archivos de bloqueo restringidos ni las imágenes ejecutadas. La desaparición individual de cada CVE y los resultados de build/test quedan pendientes de evidencia autorizada.

### Crítico restante comunicado: python-jose

El desarrollador identifica el crítico restante como **CVE-2026-85394**, python-jose 3.5.0, sin versión corregida en el reporte. La asociación exacta con el JSON y la versión instalada no se han verificado independientemente por la restricción de los archivos de bloqueo. El [aviso público GHSA-3qf3-8w2g-rqmx](https://github.com/advisories/GHSA-3qf3-8w2g-rqmx) clasifica la vulnerabilidad como crítica, afecta hasta 3.5.0 y no indica versión corregida; describe confusión de algoritmos bajo determinadas condiciones.

Se ha observado uso de `jose` en [seguridad API](../../services/api/security.py), [agente](../../services/api/routes/agent.py), [contraseñas](../../services/api/services/passwords.py) y [autenticación MCP](../../mcps/nexova_mcp/auth.py). Los caminos de verificación inspeccionados fijan una lista de algoritmos con HS256; ello es un control parcial, **no una demostración de inmunidad ni una corrección del paquete**. Pendiente verificar todos los consumidores y claves en el entorno autorizado, asegurar separación correcta entre claves simétricas y asimétricas, restringir algoritmos, proteger y rotar secretos cuando corresponda, y evaluar migración a una biblioteca mantenida. Son medidas propuestas, no controles cuya eficacia se haya probado para este caso.

## Correcciones críticas y evidencia antes/después

Para cada CVE de Next/cross-spawn/Pillow: conservar identificador, paquete y versión antes/después en un informe autorizado, repetir Trivy con **el mismo alcance y configuración**, y ejecutar pruebas y builds relevantes. No se han ejecutado esas pruebas en esta fase. Para python-jose: conservar el aviso y el hallazgo actual, documentar la evaluación de aplicabilidad y las mitigaciones verificadas; repetir la comprobación al migrar o aparecer un parche. No marcarlo como corregido por no existir fix.
