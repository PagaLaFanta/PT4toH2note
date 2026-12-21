# -*- coding: utf-8 -*-
"""
Lectura de manos de torneo de iPoker directamente de la base de PokerTracker 4.

PT4 guarda cada mano como texto en `tourney_hand_histories.history`, con el MISMO
formato que su export "iPoker Network_HandsExport_*.txt"; asi que el conversor
recibe exactamente lo mismo que con un export, sin pasar por PT4.
Los resumenes (puesto/premio del heroe, inicio/fin de cada entrada) salen de
`tourney_summary` + `tourney_results`, que es de donde los saca el export de PT4.

SOLO LECTURA: la sesion se abre read-only por dos caminos independientes (opcion
de arranque del servidor y set_session). Es la base de produccion de PT4.

Las credenciales se leen del propio PokerTracker.cfg de PT4 (o se escriben en
la ventana); nunca se guardan en ningun otro sitio.
"""
import os, re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path

import textos

RUTAS_CFG = [
    Path(os.environ.get('LOCALAPPDATA', '')) / 'PokerTracker 4' / 'Config' / 'PokerTracker.cfg',
    Path(os.environ.get('APPDATA', '')) / 'PokerTracker 4' / 'Config' / 'PokerTracker.cfg',
]


@dataclass(frozen=True)
class BaseDatos:
    etiqueta: str          # DB1, DB2... como las numera PT4
    nombre: str            # nombre visible en PT4
    base: str              # nombre real en PostgreSQL
    host: str = 'localhost'
    puerto: int = 5432
    usuario: str = 'postgres'
    clave: str = field(default='', repr=False)   # repr=False: nunca sale en logs

    def con(self, **cambios):
        return replace(self, **cambios)

    def __str__(self):
        return f'{self.nombre}  ({self.base})' if self.nombre != self.base else self.base


def localizar_cfg():
    for p in RUTAS_CFG:
        if p.is_file():
            return p
    return None


def bases_configuradas():
    """Bases que PT4 tiene configuradas en su PokerTracker.cfg (seccion [Database])."""
    cfg = localizar_cfg()
    if not cfg:
        return []
    datos, seccion = {}, None
    for linea in cfg.read_text(encoding='utf-8', errors='replace').splitlines():
        s = linea.strip()
        if not s or s[0] in ';#':
            continue
        if s[0] == '[' and s[-1] == ']':
            seccion = s[1:-1].strip().lower()
            continue
        if seccion == 'database' and '=' in s:
            k, _, v = s.partition('=')
            datos[k.strip()] = v.strip()

    def campo(pref, nombre, alt):
        return datos.get(pref + nombre) or datos.get('Default.Postgres.' + nombre) or alt

    salida = []
    for i in sorted({int(m.group(1)) for k in datos if (m := re.match(r'DB(\d+)\.', k))}):
        pref = f'DB{i}.Postgres.'
        base = datos.get(pref + 'Database')
        if not base:
            continue
        salida.append(BaseDatos(
            etiqueta=f'DB{i}', nombre=datos.get(f'DB{i}.Name') or base, base=base,
            host=campo(pref, 'Server', 'localhost'), puerto=int(campo(pref, 'Port', '5432')),
            usuario=campo(pref, 'User', 'postgres'), clave=campo(pref, 'Password', '')))
    return salida


class ErrorConexion(Exception):
    """Error con un mensaje entendible: clave de textos.py + datos, para poder
    enseñarlo en el idioma de la ventana."""
    def __init__(self, clave, **datos):
        super().__init__(clave)
        self.clave, self.datos = clave, datos

    def tx(self):
        return textos.Tx(self.clave, **self.datos)

    def __str__(self):
        return str(self.tx())


def _connect(bd, dbname, timeout):
    import psycopg2
    return psycopg2.connect(
        host=bd.host, port=bd.puerto, user=bd.usuario, password=bd.clave, dbname=dbname,
        connect_timeout=timeout, application_name='Conversor PT4 a iPoker (solo lectura)',
        options='-c default_transaction_read_only=on')


def conectar(bd, timeout=8):
    """Conexion de SOLO LECTURA. Traduce los errores a un mensaje entendible."""
    try:
        import psycopg2  # noqa: F401
    except ImportError:
        raise ErrorConexion('db_psycopg2')
    try:
        conn = _connect(bd, bd.base, timeout)
    except Exception as e:
        raise _explicar(bd, e, timeout) from None
    # autocommit=False: los cursores con nombre (streaming) necesitan transaccion
    conn.set_session(readonly=True, autocommit=False)
    return conn


def _explicar(bd, e, timeout):
    """ErrorConexion con la causa probable del fallo al conectar."""
    if isinstance(e, UnicodeDecodeError) and isinstance(e.object, (bytes, bytearray)):
        # PostgreSQL en espanol manda el error en cp1252 y psycopg2 no lo sabe leer
        raw = bytes(e.object).decode('cp1252', 'replace')
    else:
        raw = str(e)
    lineas = [l.strip() for l in raw.strip().splitlines() if l.strip()]
    txt = re.sub(r'^(FATAL|ERROR):\s*', '', lineas[0]) if lineas else ''
    low = txt.lower()
    if 'password' in low or 'contrase' in low or 'autentifica' in low or 'authentication' in low:
        return ErrorConexion('db_clave', usuario=bd.usuario, host=bd.host, puerto=str(bd.puerto))
    if 'no existe la base' in low or ('database' in low and 'does not exist' in low):
        return ErrorConexion('db_no_existe', base=bd.base)
    if 'could not connect' in low or 'connection refused' in low or 'timeout' in low or 'no se pudo' in low:
        return ErrorConexion('db_sin_servidor', host=bd.host, puerto=str(bd.puerto))
    # causa no reconocida: se pregunta a la base "postgres" si la base existe
    try:
        c = _connect(bd, 'postgres', timeout)
        try:
            with c.cursor() as cur:
                cur.execute('select 1 from pg_database where datname = %s', (bd.base,))
                existe = cur.fetchone() is not None
        finally:
            c.close()
        if not existe:
            return ErrorConexion('db_no_existe', base=bd.base)
    except Exception:
        pass
    return ErrorConexion('db_otro', base=bd.base, detalle=txt or type(e).__name__)


def id_sitio_ipoker(conn):
    with conn.cursor() as cur:
        cur.execute("select id_site from lookup_sites where site_name = 'iPoker'")
        r = cur.fetchone()
    if not r:
        raise ErrorConexion('db_sin_ipoker')
    return r[0]


def info(conn):
    """Manos de torneo de iPoker en la base y su rango de fechas."""
    site = id_sitio_ipoker(conn)
    with conn.cursor() as cur:
        cur.execute('select count(*), min(date_played), max(date_played) '
                    'from tourney_hand_summary where id_site = %s', (site,))
        n, d0, d1 = cur.fetchone()
    conn.rollback()
    return {'manos': n, 'desde': d0, 'hasta': d1}


# Seleccion: todos los torneos (con TODAS sus entradas -E1, -E2...) que tengan
# alguna mano en el rango. Asi cada archivo de salida queda completo.
_SEL = """
    sel AS (
        SELECT DISTINCT split_part(t.tourney_no, '-', 1) AS code
          FROM tourney_hand_summary s
          JOIN tourney_summary t ON t.id_tourney = s.id_tourney
         WHERE s.id_site = %(site)s
           AND (%(desde)s::timestamp IS NULL OR s.date_played >= %(desde)s::timestamp)
           AND (%(hasta)s::timestamp IS NULL OR s.date_played <  %(hasta)s::timestamp)
    ),
    tor AS (
        SELECT t.id_tourney, t.tourney_no, t.date_start, t.date_end
          FROM tourney_summary t
          JOIN sel ON sel.code = split_part(t.tourney_no, '-', 1)
         WHERE t.id_site = %(site)s
    )"""


def contar(conn, desde=None, hasta=None):
    """(manos, torneos) que se convertirian con ese rango (hasta EXCLUSIVO)."""
    p = {'site': id_sitio_ipoker(conn), 'desde': desde, 'hasta': hasta}
    with conn.cursor() as cur:
        cur.execute('WITH' + _SEL + """
            SELECT count(*), count(DISTINCT split_part(tor.tourney_no, '-', 1))
              FROM tourney_hand_summary s JOIN tor ON tor.id_tourney = s.id_tourney
             WHERE s.id_site = %(site)s""", p)
        r = cur.fetchone()
    conn.rollback()
    return r


def resumenes(conn, desde=None, hasta=None):
    """{codigo: [{'entry','started','finished','players':{nombre:(puesto, premio)}}]}
    con el mismo contenido que los "T#... - Summary.txt" del export de PT4."""
    p = {'site': id_sitio_ipoker(conn), 'desde': desde, 'hasta': hasta}
    por_torneo = {}
    with conn.cursor() as cur:
        cur.execute('WITH' + _SEL + """
            SELECT tor.id_tourney, tor.tourney_no, tor.date_start, tor.date_end,
                   p.player_name, r.val_finish, r.amt_won
              FROM tor
              LEFT JOIN tourney_results r ON r.id_tourney = tor.id_tourney
              LEFT JOIN player p ON p.id_player = r.id_player""", p)
        for idt, tno, d0, d1, name, place, won in cur:
            if d0 is None or d1 is None:
                continue     # igual que el export: sin inicio/fin no hay resumen util
            m = re.match(r'(\d+)(?:-E(\d+))?', tno or '')
            if not m:
                continue
            t = por_torneo.setdefault(idt, {
                'code': m.group(1), 'entry': int(m.group(2)) if m.group(2) else 0,
                'started': d0, 'finished': d1, 'players': {}})
            if name is not None:
                t['players'][name] = (int(place or 0), float(won or 0))
    conn.rollback()
    out = defaultdict(list)
    for t in por_torneo.values():
        out[t.pop('code')].append(t)
    return out


def manos(conn, desde=None, hasta=None, lote=2000):
    """Genera el texto de cada mano seleccionada (streaming con cursor de servidor)."""
    p = {'site': id_sitio_ipoker(conn), 'desde': desde, 'hasta': hasta}
    cur = conn.cursor(name='pt4_ipoker_manos')
    cur.itersize = lote
    try:
        cur.execute('WITH' + _SEL + """
            SELECT h.history
              FROM tourney_hand_summary s
              JOIN tor ON tor.id_tourney = s.id_tourney
              JOIN tourney_hand_histories h ON h.id_hand = s.id_hand
             WHERE s.id_site = %(site)s""", p)
        for (history,) in cur:
            if history:
                yield history
    finally:
        cur.close()
        conn.rollback()
