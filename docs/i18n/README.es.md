# Chartaurus

[English](../../README.md) · [Deutsch](README.de.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · Español · [Français](README.fr.md) · [Português](README.pt-BR.md)

<img src="../img/hero.png" alt="Chartaurus, una app de trading gratuita para tus propias cuentas" width="100%">

Opera tus propias cuentas desde una sola app: monedas en Kraken, Binance, Coinbase, OKX, Bybit y Bitvavo, acciones y ETF de EE. UU. en Alpaca. Chartaurus muestra el precio, la comisión y la pérdida posible antes de cada orden, y trae las herramientas que suelen costar una cuota mensual. Es gratuita y de código abierto, funciona en tu propio ordenador, y tu dinero y tus claves se quedan contigo.

**Al operar puedes perder todo lo que pongas, y de ninguna estrategia de aquí se sabe que gane dinero.** Chartaurus no da consejos. Lee [SAFETY.md](../../SAFETY.md) antes de activar las operaciones reales.

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="Comprar junto al gráfico en vivo"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="Precio, comisión, pérdida en el stop y cada comprobación antes de que salga una orden"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="El escáner"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="Las cuentas que puedes conectar"></td>
  </tr>
</table>

Las órdenes de estas imágenes usan dinero de práctica.

## Empieza en tres pasos

1. Descarga la app para tu sistema desde la [última versión](https://github.com/SenseiIssei/Chartaurus/releases/latest) y ábrela.
2. Conecta tu exchange o tu bróker. La app te guía y comprueba qué puede hacer tu clave. ¿Aún no tienes cuenta, o no te sientes listo? Empieza con dinero de práctica o con la cuenta demo de un exchange.
3. Elige un mercado, escribe un importe, mira la vista previa y confirma. Para órdenes reales, activa antes las operaciones reales, una vez después de cada inicio.

| Plataforma | Archivo |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS (Apple silicon e Intel) | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` o `.rpm` |
| Línea de comandos | `chartaurus-cli-<version>-<platform>`: `chartaurus` y el motor sin ventana `pythia-server`, ver [cli/README.md](../../cli/README.md) |

Las versiones aún no están firmadas. Windows pregunta una vez (Más información y luego Ejecutar de todas formas); en macOS, haz clic derecho en la app y elige Abrir la primera vez.

## Qué puedes hacer

- **Comprar y vender.** Órdenes de mercado, límite y stop en dólares o euros, con stop-loss y objetivo, en una sola página con el gráfico, el libro de órdenes y tus posiciones. Un clic en un precio del libro rellena una orden límite. Los stops quedan en el exchange, así que también funcionan con Chartaurus cerrado.
- **Mantener el control.** Tú fijas lo máximo que gastas por orden y por día. El botón Stop de cada página detiene al instante las compras nuevas, y sigues pudiendo vender.
- **Leer el mercado.** Velas en vivo de 1 minuto a 1 día para monedas, perpetuos y, con tu propia clave gratuita de Alpaca, acciones y ETF de EE. UU. Herramientas de dibujo, indicadores y vistas del gráfico que guardas con un nombre, líneas de tus propias fórmulas, patrones de gráfico con su propio historial, libro de órdenes, mapa del mercado, escáner, noticias y calendario económico.
- **Recibir avisos.** Alertas de precio en la app o en tu chat de Telegram, Discord o Slack, y con un servidor propio también con todos los dispositivos apagados. La página Ideas muestra cada hora lo que destaca, dice qué habla en contra y que sus reglas perdieron dinero en nuestra prueba.
- **Planificar y revisar.** Cuánto comprar para la pérdida que aceptas, un diario de operaciones que distingue habilidad de suerte, todas las cuentas en una cartera y archivos para tu declaración de impuestos.
- **Practicar primero.** Opera días pasados vela a vela, o precios en vivo con dinero de práctica.
- **Automatizar, si quieres.** Los autopilotos usan dinero de práctica hasta que tú decidas otra cosa, cada uno con su importe y su regla de pérdida. Los planes automáticos compran según un calendario, mantienen una mezcla o arrastran un stop en tu cuenta; cada inicio lo confirmas escribiendo una frase. Los bots de rejilla y de escalones solo practican.
- **Traer tu IA.** Conecta las herramientas propias de un exchange (MCP), deja que tu programa de IA lea Chartaurus o pregunta al asistente de Chartaurus. Ninguno puede enviar una orden: ellos la preparan, tú la confirmas.

[docs/DAYTRADING.md](../DAYTRADING.md) compara cada herramienta con lo que cobran los servicios de pago. [docs/CONNECT.md](../CONNECT.md) dice qué funciona en cada exchange (ambos en inglés).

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

- Una instalación nueva no envía ninguna orden real. Activas las operaciones reales en cada cuenta escribiendo una frase, y cada reinicio las desactiva de nuevo.
- Cada orden manual tiene una vista previa, y solo tu confirmación la envía, una única vez.
- Las claves están en el llavero del sistema o en el entorno del servidor, y nunca se registran ni se envían a la interfaz. Una clave que puede retirar fondos se rechaza para órdenes reales manuales, siempre que el exchange lo indique.
- La app y el motor no tienen ninguna función de retirada, depósito o transferencia.
- Con dinero real se compra y se vende, sin apalancamiento. La venta en corto de acciones está desactivada hasta que la permitas. Polymarket es solo de lectura.

La lista completa está en [SAFETY.md](../../SAFETY.md). Los problemas de seguridad van por [SECURITY.md](../../SECURITY.md).

## Cómo está hecho

<img src="../img/architecture.svg" alt="Chartaurus: la interfaz arriba, el motor en Rust, el laboratorio y el grabador, los mercados abajo" width="100%">

Un motor en Rust hace las operaciones, encima hay una app de escritorio y una interfaz web, y un laboratorio en Python decide qué puede operar el motor. El gestor de riesgos está delante de cada orden, con botón de emergencia, límites de pérdida y topes de exposición; si algo no está claro, la rechaza. Una cartera del laboratorio solo llega a un autopiloto junto con sus pruebas.

## Para desarrolladores

Compilación, servidor, laboratorio, comprobaciones y estructura de carpetas están en el [README en inglés](../../README.md#for-developers).

## Licencia

[MIT](../../LICENSE). A los datos de mercado se les aplican las condiciones de cada fuente. Si Chartaurus te resulta útil, puedes apoyarlo en [GitHub Sponsors](https://github.com/sponsors/SenseiIssei), [con PayPal](https://paypal.me/DevMercySF) o [en Ko-fi](https://ko-fi.com/senseiissei).
