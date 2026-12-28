# Chartaurus

[English](../../README.md) · [Deutsch](README.de.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · Español · [Français](README.fr.md) · [Português](README.pt-BR.md)

<img src="../img/hero.png" alt="Chartaurus, una cabina de trading que empieza con dinero de práctica y cuenta cada intento" width="100%">

Prueba ideas de trading en mercados reales sin arriesgar un céntimo. Chartaurus te da una cuenta de práctica, autopilotos que operan por ti y un laboratorio abierto que muestra qué ideas aguantaron y cuáles no. Es gratis, funciona en tu propio ordenador y no necesita registro.

**No se sabe de ninguna estrategia de aquí que gane dinero.** La mayoría de las ideas que probamos fallaron, y puedes leer cada una. Lee [SAFETY.md](../../SAFETY.md) antes de conectar una cuenta real.

<table>
  <tr>
    <td width="50%"><img src="../img/app-home.png" alt="Pantalla de inicio"></td>
    <td width="50%"><img src="../img/app-autopilot.png" alt="Un autopiloto con dinero de práctica"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-research.png" alt="Cada cartera en papel y cada estudio con su veredicto"></td>
    <td width="50%"><img src="../img/app-realmoney.png" alt="La página que dice si se opera con dinero real"></td>
  </tr>
</table>

Inicio y Autopilot muestran datos de ejemplo. Research muestra nuestras propias carteras en papel el 22 de diciembre de 2026.

## Empieza en tres pasos

1. Descarga la app para tu sistema desde la [última versión](https://github.com/SenseiIssei/Chartaurus/releases/latest) y ábrela.
2. Haz el breve recorrido y elige una cantidad de dinero de práctica y lo prudente que debe ser el autopiloto.
3. Mira cómo opera a precios reales, junto a lo que habría dado simplemente mantener Bitcoin.

| Plataforma | Archivo |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS (Apple silicon e Intel) | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` o `.rpm` |
| Línea de comandos | `chartaurus-cli-<version>-<platform>`: `pythia` y el motor sin ventana `pythia-server`, ver [cli/README.md](../../cli/README.md) |

Las versiones aún no están firmadas. Windows pregunta una vez (Más información y luego Ejecutar de todas formas); en macOS, haz clic derecho en la app y elige Abrir la primera vez.

## Qué puedes hacer

- **Usar autopilotos.** Cada uno opera su propia cantidad hasta que lo paras o salta su regla de pérdidas. Pon varios en paralelo y compáralos.
- **Ver qué funciona y qué no.** La página Research lista cada estudio con su veredicto en palabras sencillas, los fallos con la misma claridad que los éxitos. Conectada a un servidor que ejecuta el laboratorio, también muestra cómo van ahora las carteras en papel.
- **Seguir los mercados.** Cripto, acciones de EE. UU. y ETF, con predicciones que después se comparan con lo que pasó de verdad.
- **Recibir avisos.** Llegan por Telegram o por cualquier webhook, en inglés o alemán.
- **Saber cuándo va en serio.** Una página dice si se está operando con dinero real, cuánto puede perder como máximo y cómo pararlo. Todo empieza con dinero de práctica y solo tú puedes cambiarlo.

## Qué ha encontrado la investigación

<img src="../img/forward.png" alt="Rendimiento de los autopilotos en papel desde el 15 de octubre de 2026 frente a BTC" width="100%">

Los autopilotos en papel funcionan desde el 15 de octubre de 2026. En ese tiempo Bitcoin perdió un 44 %. El autopiloto principal está casi plano, con +0,3 %, porque sus reglas lo mantuvieron en efectivo la mayor parte del tiempo. Dos experimentos que apuestan a que unas monedas suben y otras bajan ganan un 28 % y un 21 % desde el 21 de octubre. Dos meses es demasiado poco para llamarlo habilidad, y ambos suspendieron nuestra prueba más estricta.

<img src="../img/research_funnel.png" alt="Intentos contados a lo largo del tiempo y el veredicto de cada estudio" width="100%">

El laboratorio ha documentado 258 estudios hasta ahora. 128 fallaron y 2 se detuvieron antes de ejecutarse. 16 pasaron la prueba que se fijaron, pero aún no están confirmados, 25 siguen evaluándose en papel y los otros 87 son mediciones y herramientas.

<img src="../img/scoreboard.png" alt="Sharpe fuera de muestra de las estrategias probadas frente a BTC y la barra de ruido" width="100%">

¿Por qué tan estricto? Si pruebas miles de ideas, algunas parecerán brillantes solo por suerte. La línea discontinua es lo que lograría la mejor de 7.661 estrategias al azar: un Sharpe de alrededor de 3,33 (rendimiento por unidad de riesgo). Nuestras mejores carteras quedan más o menos entre 1 y 1,3, y mantener Bitcoin en 0,74. Las líneas finas muestran cuánto se mueven dos carteras según el momento de ejecución y al volver a entrenar su modelo con datos prácticamente iguales; una salta entre 1,3 y 1,9. Un número así no demuestra nada, y por eso siguen con dinero de práctica.

<img src="../img/by_year.png" alt="Sharpe por año de cinco carteras que siguen en marcha" width="100%">

Cada estudio se escribe antes de su primera ejecución y se prueba, con costes incluidos, en datos que no ha visto. Todos los veredictos están en [`research/lab/README.md`](../../research/lab/README.md), y [`scripts/readme_charts.py`](../../scripts/readme_charts.py) dibuja estos gráficos e indica la fuente de cada número.

## Seguridad

- Una instalación nueva no opera nada real. Los autopilotos empiezan en papel o en la cuenta demo de un mercado.
- Operar en real exige tus propias claves y una confirmación escrita por cada mercado. Nada se activa solo.
- Las claves están en el llavero del sistema o en el entorno del servidor. Nunca se registran ni se envían a la interfaz.
- La app y el motor no pueden retirar, ingresar ni transferir dinero. Da a las claves API solo permiso para operar.
- Con dinero real, las criptomonedas al contado solo se compran, y la venta en corto de acciones está desactivada hasta que la permitas. La cuenta de práctica puede simular cortos. Polymarket es solo de lectura.

La lista completa está en [SAFETY.md](../../SAFETY.md). Los problemas de seguridad van por [SECURITY.md](../../SECURITY.md).

## Cómo está hecho

<img src="../img/architecture.svg" alt="Chartaurus: la interfaz arriba, el motor en Rust, el laboratorio y el grabador, los mercados abajo" width="100%">

Un motor en Rust hace las operaciones, encima hay una app de escritorio y una interfaz web, y un laboratorio en Python decide qué puede operar el motor. El gestor de riesgos está delante de cada orden, con botón de emergencia, límites de pérdida y topes de exposición; si algo no está claro, la rechaza. Una cartera del laboratorio solo llega a un autopiloto junto con sus pruebas.

## Para desarrolladores

Compilación, servidor, laboratorio, comprobaciones y estructura de carpetas están en el [README en inglés](../../README.md#for-developers).

## Licencia

[MIT](../../LICENSE). A los datos de mercado se les aplican las condiciones de cada fuente. Si Chartaurus te resulta útil, puedes [apoyarlo en Ko-fi](https://ko-fi.com/senseiissei).
