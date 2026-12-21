# -*- coding: utf-8 -*-
"""
Textos del programa en español e inglés.

Lo que se enseña en pantalla se guarda como Tx (clave + datos) y se convierte en
texto en el momento de mostrarlo. Así, al cambiar de idioma se puede volver a
escribir todo (etiquetas, avisos y la consola) en el idioma nuevo.

- Las entradas con dos formas ('singular', 'plural') eligen según el dato n.
- Los números enteros salen con separador de miles del idioma (1.234 / 1,234) y
  las fechas como dd/mm/aaaa en los dos idiomas. Lo que tenga que salir tal cual
  (un puerto, una ruta) se pasa como str.
"""
from datetime import date, datetime

IDIOMAS = ('es', 'en')
_idioma = 'es'


def idioma():
    return _idioma


def poner_idioma(cod):
    global _idioma
    if cod in IDIOMAS:
        _idioma = cod


def idioma_sistema():
    """'es' si Windows está en español; 'en' en cualquier otro caso."""
    try:
        import ctypes
        lang = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return 'es' if (lang & 0x3FF) == 0x0A else 'en'
    except Exception:
        import locale
        loc = (locale.getlocale()[0] or '').lower()
        return 'es' if loc.startswith(('es', 'spanish')) else 'en'


def num(n):
    s = f'{n:,}'
    return s.replace(',', '.') if _idioma == 'es' else s


def fmt_fecha(d):
    return d.strftime('%d/%m/%Y')


def _valor(v):
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return num(v)
    if isinstance(v, (date, datetime)):
        return fmt_fecha(v)
    return str(v)


class Tx:
    """Texto traducible: se escribe en el idioma activo cada vez que se pide str()."""
    __slots__ = ('clave', 'datos')

    def __init__(self, clave, **datos):
        self.clave, self.datos = clave, datos

    def __str__(self):
        p = TEXTOS[_idioma].get(self.clave)
        if p is None:
            p = TEXTOS['es'].get(self.clave, self.clave)
        if isinstance(p, tuple):
            p = p[0] if self.datos.get('n') == 1 else p[1]
        return p.format(**{k: _valor(v) for k, v in self.datos.items()}) if self.datos else p

    def __repr__(self):
        return f'Tx({self.clave!r})'


class Unir:
    """Varios trozos (Tx o str) seguidos, traducidos cada uno por su lado."""
    __slots__ = ('partes',)

    def __init__(self, *partes):
        self.partes = partes

    def __str__(self):
        return ''.join(str(p) for p in self.partes)


def t(clave, **datos):
    return str(Tx(clave, **datos))


MESES = {
    'es': ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
           'septiembre', 'octubre', 'noviembre', 'diciembre'],
    'en': ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
           'September', 'October', 'November', 'December'],
}
DIAS = {   # la semana empieza en lunes en los dos idiomas
    'es': ['L', 'M', 'X', 'J', 'V', 'S', 'D'],
    'en': ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'],
}

TEXTOS = {
    'es': {
        # cabecera y pie
        'app': 'Conversor PT4 → iPoker',
        'subtitulo': 'Devuelve las manos de iPoker guardadas en PokerTracker 4 a su XML original, '
                     'listo para importar en Hand2Note.',
        'pt4_ok': ('●  PT4 detectado · {n} base', '●  PT4 detectado · {n} bases'),
        'pt4_no': '●  PT4 no encontrado',
        'listo': 'Listo.',
        'cancelar': 'Cancelar',
        'convertir': 'Convertir',
        # 1. origen
        'origen': 'Origen de las manos',
        'fuente_bd': 'Base de datos PT4',
        'fuente_carpeta': 'Carpeta de exports',
        'base_datos': 'Base de datos',
        'probar': 'Probar conexión',
        'detalles_cerrados': 'Detalles de conexión  ▸',
        'detalles_abiertos': 'Detalles de conexión  ▾',
        'campo_base': 'Base (PostgreSQL)',
        'campo_servidor': 'Servidor',
        'campo_puerto': 'Puerto',
        'campo_usuario': 'Usuario',
        'campo_clave': 'Contraseña',
        'ayuda_carpeta': 'Carpeta con los .txt exportados de PT4 (manos y resúmenes «T#… Summary.txt»)',
        'examinar': 'Examinar…',
        'titulo_carpeta_exports': 'Carpeta con los exports de PT4',
        'pulsa_probar': 'Pulsa «Probar conexión» para comprobarla.',
        'escribe_conexion': 'Escribe los datos de conexión de la base de PT4.',
        'conectando': 'Conectando…',
        'conectado': '●  Conectado · {manos}{rango}',
        'conexion_ok': 'Conexión correcta con «{base}»: {manos}{rango}.',
        'n_manos_ipoker': ('{n} mano de torneo iPoker', '{n} manos de torneo iPoker'),
        'rango_lbl': ' · {d0} → {d1}',
        'rango_txt': ', {d0} → {d1}',
        # 2. fechas
        'fechas': 'Fechas',
        'modo_todas': 'Todas',
        'modo_despues': 'Después de',
        'modo_antes': 'Antes de',
        'modo_entre': 'Entre',
        'desde': 'Desde',
        'hasta': 'Hasta',
        'hoy': 'Hoy',
        'ayer': 'Ayer',
        'ult7': 'Últimos 7 días',
        'ult30': 'Últimos 30 días',
        'este_mes': 'Este mes',
        'este_anio': 'Este año',
        'f_todas': 'Se convertirán todos los torneos de iPoker.',
        'f_despues': 'Torneos con manos desde el {d0} (incluido).',
        'f_antes': 'Torneos con manos hasta el {d1} (incluido).',
        'f_entre': 'Torneos con manos del {d0} al {d1} (ambos incluidos).',
        'f_nota': ' Si un torneo tiene alguna mano en el rango, se convierte entero.',
        'contar': 'Contar manos',
        'contando': 'Contando…',
        'conteo': '{manos} · {torneos}',
        'conteo_error': '✖ error',
        # 3. salida y consola
        'salida': 'Carpeta de salida',
        'abrir': 'Abrir',
        'ayuda_salida': 'Un XML por torneo/entrada. Si ya existe el archivo de un torneo, se sustituye; '
                        'el resto de la carpeta no se toca.',
        'salida_no_existe': 'La carpeta de salida todavía no existe; se creará al convertir.',
        'consola': 'Consola',
        'limpiar': 'Limpiar',
        'copiar': 'Copiar',
        'consola_copiada': 'Consola copiada al portapapeles.',
        'bienvenida': '{app} listo.',
        'cfg_pt4': 'Configuración de PT4: {ruta}',
        'bases_cfg': ('{n} base de datos configurada en PT4.', '{n} bases de datos configuradas en PT4.'),
        'sin_cfg': 'No encuentro la configuración de PT4 (PokerTracker.cfg). '
                   'Puedes escribir los datos de conexión a mano en «Detalles de conexión».',
        'solo_lectura': 'La base de datos se abre siempre en modo solo lectura: PT4 no se modifica.',
        # avisos de datos mal puestos
        'err_elige_bd': 'Elige una base de datos de PT4.',
        'err_puerto': 'El puerto tiene que ser un número (normalmente 5432).',
        'err_desde': 'La fecha «Desde» no es válida. Usa el formato dd/mm/aaaa.',
        'err_hasta': 'La fecha «Hasta» no es válida. Usa el formato dd/mm/aaaa.',
        'err_orden': 'La fecha «Desde» es posterior a «Hasta».',
        'err_salida': 'Elige la carpeta de salida.',
        'err_carpeta': 'La carpeta de exports de PT4 no existe.',
        'confirmar_salida': (
            'La carpeta de salida ya tiene {n} archivo XML.\n\n'
            'Los torneos que se vuelvan a convertir se sustituirán; el resto no se toca.\n\n¿Continuar?',
            'La carpeta de salida ya tiene {n} archivos XML.\n\n'
            'Los torneos que se vuelvan a convertir se sustituirán; el resto no se toca.\n\n¿Continuar?'),
        'salir_en_marcha': 'Hay una conversión en marcha. ¿Cancelarla y salir?',
        'error_arrancar': 'Error al arrancar:',
        # conversión
        'origen_bd': 'base «{base}»',
        'origen_carpeta': 'carpeta {ruta}',
        'iniciada': 'Conversión iniciada desde {origen}.',
        'preparando': 'Preparando…',
        'conectando_a': 'Conectando a «{base}» ({host}:{puerto}) en modo solo lectura…',
        'seleccionadas': 'Seleccionadas {manos} de {torneos}.',
        'n_manos': ('{n} mano', '{n} manos'),
        'n_torneos': ('{n} torneo', '{n} torneos'),
        'sin_manos_rango': 'No hay manos de torneo de iPoker en ese rango de fechas.',
        'resultados': ('Resultados de torneo cargados ({n} entrada).',
                       'Resultados de torneo cargados ({n} entradas).'),
        'ficheros': '{manos} y {resumenes}.',
        'n_ficheros_manos': ('{n} archivo de manos', '{n} archivos de manos'),
        'n_resumenes': ('{n} resumen de torneo', '{n} resúmenes de torneo'),
        'carpeta_sin_manos': 'La carpeta no tiene archivos de manos (*.txt) exportados de PT4.',
        'leyendo_archivos': 'Leyendo archivos…  {hecho} / {total}',
        'leyendo_manos': 'Leyendo manos…  {hecho} / {total}',
        'convirtiendo': 'Convirtiendo torneos…  {hecho} / {total}',
        'fuera_rango': ('{n} torneo quedó fuera del rango de fechas.',
                        '{n} torneos quedaron fuera del rango de fechas.'),
        'resumen': '{manos} → {archivos} ({torneos}) en {tiempo}.',
        'n_convertidas': ('{n} mano convertida', '{n} manos convertidas'),
        'n_xml': ('{n} archivo XML', '{n} archivos XML'),
        'salida_ruta': 'Salida: {ruta}',
        'siguiente': 'Siguiente paso: importa esa carpeta en Hand2Note.',
        'ninguna': 'No se ha convertido ninguna mano.',
        'cancelando': 'Cancelando…',
        'cancelada': 'Conversión cancelada. Los archivos ya escritos se conservan.',
        'inesperado': 'Error inesperado: {error}',
        'fin_ok': '✔  Terminado en {tiempo}.',
        'fin_vacio': 'Nada que convertir.',
        'fin_cancelado': 'Cancelado.',
        'fin_error': '✖  Error: mira la consola.',
        # motor (pt4_to_ipoker.py)
        'sin_torneo': ('{n} mano sin línea de torneo ignorada (cash u otro formato).',
                       '{n} manos sin línea de torneo ignoradas (cash u otro formato).'),
        'lineas_raras': 'Líneas no reconocidas (veces · forma):',
        # base de datos (pt4_db.py)
        'db_psycopg2': 'Falta el módulo psycopg2. Instálalo con:  pip install psycopg2-binary',
        'db_clave': 'Usuario o contraseña incorrectos para {usuario}@{host}:{puerto}.',
        'db_no_existe': 'La base «{base}» no existe en el servidor (PT4 la tiene configurada, pero se borró).',
        'db_sin_servidor': 'No hay servidor PostgreSQL en {host}:{puerto}. '
                           '¿Está arrancado el servicio de PostgreSQL de PT4?',
        'db_otro': 'No se pudo conectar a «{base}»: {detalle}',
        'db_sin_ipoker': 'Esta base de PT4 no tiene la sala iPoker.',
    },
    'en': {
        'app': 'PT4 → iPoker Converter',
        'subtitulo': 'Turns the iPoker hands stored in PokerTracker 4 back into their original XML, '
                     'ready to import into Hand2Note.',
        'pt4_ok': ('●  PT4 found · {n} database', '●  PT4 found · {n} databases'),
        'pt4_no': '●  PT4 not found',
        'listo': 'Ready.',
        'cancelar': 'Cancel',
        'convertir': 'Convert',
        'origen': 'Hand source',
        'fuente_bd': 'PT4 database',
        'fuente_carpeta': 'Export folder',
        'base_datos': 'Database',
        'probar': 'Test connection',
        'detalles_cerrados': 'Connection details  ▸',
        'detalles_abiertos': 'Connection details  ▾',
        'campo_base': 'Database (PostgreSQL)',
        'campo_servidor': 'Server',
        'campo_puerto': 'Port',
        'campo_usuario': 'User',
        'campo_clave': 'Password',
        'ayuda_carpeta': 'Folder with the .txt files exported from PT4 (hands and “T#… Summary.txt” summaries)',
        'examinar': 'Browse…',
        'titulo_carpeta_exports': 'Folder with the PT4 exports',
        'pulsa_probar': 'Click “Test connection” to check it.',
        'escribe_conexion': 'Enter the connection details of the PT4 database.',
        'conectando': 'Connecting…',
        'conectado': '●  Connected · {manos}{rango}',
        'conexion_ok': 'Connected to “{base}”: {manos}{rango}.',
        'n_manos_ipoker': ('{n} iPoker tournament hand', '{n} iPoker tournament hands'),
        'fechas': 'Dates',
        'modo_todas': 'All',
        'modo_despues': 'After',
        'modo_antes': 'Before',
        'modo_entre': 'Between',
        'desde': 'From',
        'hasta': 'To',
        'hoy': 'Today',
        'ayer': 'Yesterday',
        'ult7': 'Last 7 days',
        'ult30': 'Last 30 days',
        'este_mes': 'This month',
        'este_anio': 'This year',
        'f_todas': 'All iPoker tournaments will be converted.',
        'f_despues': 'Tournaments with hands on or after {d0}.',
        'f_antes': 'Tournaments with hands on or before {d1}.',
        'f_entre': 'Tournaments with hands from {d0} to {d1} (both included).',
        'f_nota': ' If a tournament has any hand in the range, the whole tournament is converted.',
        'contar': 'Count hands',
        'contando': 'Counting…',
        'salida': 'Output folder',
        'abrir': 'Open',
        'ayuda_salida': 'One XML file per tournament entry. If a tournament’s file already exists, '
                        'it is replaced; nothing else in the folder is touched.',
        'salida_no_existe': 'The output folder doesn’t exist yet; it will be created when you convert.',
        'consola': 'Console',
        'limpiar': 'Clear',
        'copiar': 'Copy',
        'consola_copiada': 'Console copied to the clipboard.',
        'bienvenida': '{app} ready.',
        'cfg_pt4': 'PT4 configuration: {ruta}',
        'bases_cfg': ('{n} database configured in PT4.', '{n} databases configured in PT4.'),
        'sin_cfg': 'Can’t find the PT4 configuration (PokerTracker.cfg). '
                   'You can type the connection details under “Connection details”.',
        'solo_lectura': 'The database is always opened read-only: PT4 is never modified.',
        'err_elige_bd': 'Choose a PT4 database.',
        'err_puerto': 'The port must be a number (usually 5432).',
        'err_desde': 'The “From” date isn’t valid. Use the format dd/mm/yyyy.',
        'err_hasta': 'The “To” date isn’t valid. Use the format dd/mm/yyyy.',
        'err_orden': 'The “From” date is after the “To” date.',
        'err_salida': 'Choose the output folder.',
        'err_carpeta': 'The PT4 export folder doesn’t exist.',
        'confirmar_salida': (
            'The output folder already has {n} XML file.\n\n'
            'Tournaments that are converted again will be replaced; nothing else is touched.\n\nContinue?',
            'The output folder already has {n} XML files.\n\n'
            'Tournaments that are converted again will be replaced; nothing else is touched.\n\nContinue?'),
        'salir_en_marcha': 'A conversion is running. Cancel it and quit?',
        'error_arrancar': 'Startup error:',
        'origen_bd': 'database “{base}”',
        'origen_carpeta': 'folder {ruta}',
        'iniciada': 'Conversion started from {origen}.',
        'preparando': 'Preparing…',
        'conectando_a': 'Connecting to “{base}” ({host}:{puerto}) in read-only mode…',
        'seleccionadas': 'Selected {manos} from {torneos}.',
        'n_manos': ('{n} hand', '{n} hands'),
        'n_torneos': ('{n} tournament', '{n} tournaments'),
        'sin_manos_rango': 'There are no iPoker tournament hands in that date range.',
        'resultados': ('Tournament results loaded ({n} entry).', 'Tournament results loaded ({n} entries).'),
        'ficheros': '{manos} and {resumenes}.',
        'n_ficheros_manos': ('{n} hand file', '{n} hand files'),
        'n_resumenes': ('{n} tournament summary', '{n} tournament summaries'),
        'carpeta_sin_manos': 'The folder has no hand files (*.txt) exported from PT4.',
        'leyendo_archivos': 'Reading files…  {hecho} / {total}',
        'leyendo_manos': 'Reading hands…  {hecho} / {total}',
        'convirtiendo': 'Converting tournaments…  {hecho} / {total}',
        'fuera_rango': ('{n} tournament was outside the date range.',
                        '{n} tournaments were outside the date range.'),
        'resumen': '{manos} → {archivos} ({torneos}) in {tiempo}.',
        'n_convertidas': ('{n} hand converted', '{n} hands converted'),
        'n_xml': ('{n} XML file', '{n} XML files'),
        'salida_ruta': 'Output: {ruta}',
        'siguiente': 'Next step: import that folder into Hand2Note.',
        'ninguna': 'No hands were converted.',
        'cancelando': 'Cancelling…',
        'cancelada': 'Conversion cancelled. Files already written are kept.',
        'inesperado': 'Unexpected error: {error}',
        'fin_ok': '✔  Done in {tiempo}.',
        'fin_vacio': 'Nothing to convert.',
        'fin_cancelado': 'Cancelled.',
        'fin_error': '✖  Error: see the console.',
        'sin_torneo': ('{n} hand without a tournament line skipped (cash game or another format).',
                       '{n} hands without a tournament line skipped (cash games or another format).'),
        'lineas_raras': 'Unrecognised lines (count · shape):',
        'db_psycopg2': 'The psycopg2 module is missing. Install it with:  pip install psycopg2-binary',
        'db_clave': 'Wrong user name or password for {usuario}@{host}:{puerto}.',
        'db_no_existe': 'The database “{base}” doesn’t exist on the server '
                        '(PT4 still has it configured, but it was deleted).',
        'db_sin_servidor': 'No PostgreSQL server at {host}:{puerto}. Is PT4’s PostgreSQL service running?',
        'db_otro': 'Couldn’t connect to “{base}”: {detalle}',
        'db_sin_ipoker': 'This PT4 database has no iPoker site.',
    },
}
