# -*- coding: utf-8 -*-
"""
Convierte manos exportadas por PokerTracker4 (formato texto iPoker) al XML
original de iPoker que acepta Hand2Note.

Programa con ventana (lee tambien directamente de la base de PT4):
      pythonw conversor_gui.py      (o doble clic en el lanzador .pyw)

Consola:
      python pt4_to_ipoker.py [carpeta_o_fichero_pt4 ...] [--salida CARPETA]
                              [--desde AAAA-MM-DD] [--hasta AAAA-MM-DD]
      (sin rutas: procesa todos los .txt de "Ipoker procesado por PT4")
Salida: un XML por torneo/entrada (por defecto en "Convertidas para H2N").
"""
import sys, os, re, glob, argparse, shutil, tempfile, time
from collections import defaultdict, Counter

UNKNOWN = Counter()   # lineas no reconocidas (agregadas por forma)
from datetime import datetime, timedelta

from textos import Tx   # mensajes que tambien enseña la ventana (en su idioma)

# Hora: PT4 etiqueta las manos como "/GMT", pero NO las convierte. Para las salas
# iPoker que no tiene en su tabla de zonas (Config/iPoker.cfg, Default=GMT) toma
# la hora local del cliente como si fuera GMT. Asi que la hora del export ya es la
# hora local de Madrid que escribe el cliente: se copia tal cual.
# (Verificado con 748 manos crudas de julio-2026 y con las horas de inicio de los
# torneos, que no se desplazan entre verano e invierno.)

OUT_DIR = "Convertidas para H2N"
IN_DIR = "Ipoker procesado por PT4"

RE_GAME = re.compile(r'^GAME #(\d+) Version:(\S+) .*?(Texas Hold\'em NL|Texas Hold\'em PL|Texas Hold\'em|Omaha PL|Omaha Hi-Lo|Omaha)\s+Tournament (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})')
RE_TABLEINFO = re.compile(r'^Table Info: Size: (\d+), Blinds: ([\d.,]*\d)/([\d.,]*\d)(?:, Ante: ([\d.,]*\d))?')
RE_TABLESIZE = re.compile(r'^Table Size (\d+)\s*$')
RE_TABLE = re.compile(r'^Table (.+), (\d+)(?:-E(\d+))? \(Tournament: (.+) Buy-In: (.*?)\)\s*$')
RE_SEAT = re.compile(r'^Seat (\d+): (.+) \([€$]([\d.,]*\d) in chips\)((?:\s*\((?:REBUY|ADDON)\))*)(\s+DEALER)?\s*$')
RE_ACTION = re.compile(r'^(.+?): (Post Ante(?: Allin)?|Post SB(?: Allin)?|Post BB(?: Allin)?|Fold|Check|Call|Bet|Raise \(NF\)|Allin)(?: [€$]([\d.,]*\d))?\s*$')
RE_DEALT = re.compile(r'^Dealt to (.+?) \[(.+)\]\s*$')
RE_SHOW = re.compile(r'^(.+?): (?:Shows|Mucks) \[(.+?)\]')
RE_WINS = re.compile(r'^(.+?): wins [€$]([\d.,]*\d)')
RE_BOARD = re.compile(r'^\*\*\* (FLOP|TURN|RIVER) \*\*\* \[(.+)\]')

RE_SUM_FILE = re.compile(r'T#(\d+)(?:-E(\d+))?')

def parse_summary_file(path, summaries):
    """Resumen de torneo de PT4: aporta place/won del heroe y horas inicio/fin."""
    m = RE_SUM_FILE.search(os.path.basename(path))
    if not m:
        return
    txt = read_text(path)
    ms = re.search(r'^Started: (\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})', txt, re.M)
    mf = re.search(r'^Finished: (\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})', txt, re.M)
    if not (ms and mf):
        return
    players = {}
    for pm in re.finditer(r'^Place: (\d+), Player: (.+?), Won: [€$]([\d.,]*\d)', txt, re.M):
        players[pm.group(2)] = (int(pm.group(1)), usnum(pm.group(3)))
    summaries[m.group(1)].append({
        'entry': int(m.group(2)) if m.group(2) else 0,
        'started': datetime.strptime(ms.group(1), '%Y/%m/%d %H:%M:%S'),
        'finished': datetime.strptime(mf.group(1), '%Y/%m/%d %H:%M:%S'),
        'players': players,
    })

GAMETYPE_MAP = {
    "Texas Hold'em NL": 'Holdem NL', "Texas Hold'em PL": 'Holdem PL',
    "Texas Hold'em": 'Holdem', 'Omaha PL': 'Omaha PL',
    'Omaha Hi-Lo': 'Omaha Hi-Lo', 'Omaha': 'Omaha',
}

def usnum(s):
    """Importe en cualquiera de los formatos que mezcla PT4:
    '19,150.00' (US), '9,00' (europeo), '1.200.00' (miles con punto + bug),
    '1,500' (solo miles), '50.00'. Regla: separador con exactamente 2 digitos
    finales = decimal; el resto son separadores de miles."""
    s = s.strip()
    if len(s) > 3 and s[-3] in '.,':
        return float(s[:-3].replace('.', '').replace(',', '') + '.' + s[-2:])
    return float(s.replace('.', '').replace(',', ''))

def read_text(path):
    """Los exports nuevos de PT4 son UTF-8; los antiguos (v22) son cp1252."""
    raw = open(path, 'rb').read()
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return raw.decode('cp1252')

def eu(x):
    """1234567.5 -> '1.234.567,50' (formato europeo de iPoker)"""
    s = f'{x:,.2f}'                      # 1,234,567.50
    return s.replace(',', '#').replace('.', ',').replace('#', '.')

def eu_money(x, cur='€'):
    return cur + eu(x)

def esc(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;')
             .replace('>', '&gt;').replace('"', '&quot;'))

class Hand:
    __slots__ = ('gamecode','version','gametype','date','tablesize','sb','bb','ante',
                 'tablename','tourneycode','tourneyname','buyin_parts','currency',
                 'entry','seats','dealer','hero','hero_cards','shown','wins','rounds','order')
    def __init__(self):
        self.sb = self.bb = self.ante = 0.0
        self.tablesize = 0
        self.tablename = None
        self.tourneycode = None
        self.tourneyname = ''
        self.entry = 0
        self.buyin_parts = []
        self.seats = {}      # name -> (seat, chips, rebuy, addon)
        self.order = []      # seat order of appearance
        self.dealer = None
        self.hero = None
        self.hero_cards = None
        self.shown = {}      # name -> cards str
        self.wins = defaultdict(float)
        self.rounds = [[], [], [], [], []]  # 0=blinds/antes 1=pre 2=flop 3=turn 4=river
        self.currency = '€'

def parse_file(path, hands, unknown=None):
    parse_text(read_text(path), hands, unknown)

def parse_text(text, hands, unknown=None):
    """Parsea texto con una o varias manos (separadas por linea en blanco)."""
    UNKNOWN = unknown if unknown is not None else globals()['UNKNOWN']
    blocks = re.split(r'\n\s*\n', text)
    for block in blocks:
        lines = [l.rstrip('\r') for l in block.strip().split('\n') if l.strip()]
        if not lines or not lines[0].startswith('GAME #'):
            continue
        m = RE_GAME.match(lines[0])
        if not m:
            continue
        h = Hand()
        h.gamecode, h.version = m.group(1), m.group(2)
        h.gametype = GAMETYPE_MAP.get(m.group(3), 'Holdem NL')
        h.date = m.group(4)
        if '$' in block and '€' not in block:
            h.currency = '$'
        street = 1
        summary = False
        ok = True
        for line in lines[1:]:
            mi = RE_TABLEINFO.match(line)
            if mi:
                h.tablesize = int(mi.group(1))
                h.sb, h.bb = usnum(mi.group(2)), usnum(mi.group(3))
                h.ante = usnum(mi.group(4)) if mi.group(4) else 0.0
                continue
            mts = RE_TABLESIZE.match(line)   # formato antiguo (v22): sin blinds
            if mts:
                h.tablesize = int(mts.group(1))
                continue
            mt = RE_TABLE.match(line)
            if mt:
                # group(1) = "nombre torneo, id de mesa" (asi es el tablename del crudo)
                h.tablename = mt.group(1)
                h.tourneycode = mt.group(2)
                h.entry = int(mt.group(3)) if mt.group(3) else 0
                h.tourneyname = mt.group(4)
                raw_bi = mt.group(5).replace('Buy-In:', '').strip()
                h.buyin_parts = ([usnum(p.strip().lstrip('€$')) for p in raw_bi.split('+')]
                                 if raw_bi else [])
                continue
            ms = RE_SEAT.match(line)
            if ms:
                seat, name, chips = int(ms.group(1)), ms.group(2), usnum(ms.group(3))
                flags = ms.group(4) or ''
                h.seats[name] = (seat, chips, 1 if 'REBUY' in flags else 0,
                                 1 if 'ADDON' in flags else 0)
                h.order.append(name)
                if ms.group(5):
                    h.dealer = name
                continue
            if line.startswith('*** '):
                mb = RE_BOARD.match(line)
                if mb:
                    street = {'FLOP': 2, 'TURN': 3, 'RIVER': 4}[mb.group(1)]
                    h.rounds[street].append(('BOARD', mb.group(1).capitalize(), mb.group(2)))
                elif line.startswith('*** HOLE'):
                    street = 1
                elif line.startswith('*** SUMMARY'):
                    summary = True
                continue
            if summary:
                mw = RE_WINS.match(line)
                if mw:
                    h.wins[mw.group(1)] += usnum(mw.group(2))
                    continue
                msh = RE_SHOW.match(line)
                if msh:
                    h.shown[msh.group(1)] = msh.group(2)
                continue
            md = RE_DEALT.match(line)
            if md:
                h.hero, h.hero_cards = md.group(1), md.group(2)
                continue
            ma = RE_ACTION.match(line)
            if ma:
                name, act = ma.group(1), ma.group(2)
                if act.startswith('Post'):
                    act = act.replace(' Allin', '')   # ciega/ante que deja all-in
                amt = usnum(ma.group(3)) if ma.group(3) else 0.0
                tgt = 0 if act.startswith('Post') else street
                h.rounds[tgt].append(('ACT', name, act, amt))
                continue
            # línea no reconocida fuera del summary
            if not summary and ': ' in line:
                UNKNOWN[re.sub(r'[€$][\d.,]*\d', '€X', line.split(': ', 1)[-1])] += 1
        if ok and h.seats:
            # formato antiguo: sin linea de blinds -> derivarlas de los posts
            if h.bb == 0:
                for it in h.rounds[0]:
                    if it[0] == 'ACT':
                        if it[2] == 'Post SB':
                            h.sb = max(h.sb, it[3])
                        elif it[2] == 'Post BB':
                            h.bb = max(h.bb, it[3])
                        elif it[2] == 'Post Ante':
                            h.ante = max(h.ante, it[3])
                if h.bb == 0:
                    h.bb = h.sb * 2
                if h.sb == 0:
                    h.sb = h.bb / 2
            if h.tablesize == 0:
                seatnos = {s[0] for s in h.seats.values()}
                h.tablesize = 6 if seatnos <= {1, 3, 5, 6, 8, 10} else 10
            hands.append(h)

def build_game_xml(h, session_code, hero):
    out = []
    # --- calcular acciones con tipos iPoker y contribuciones ---
    contrib = defaultdict(float)        # total apostado en toda la mano (para attr bet)
    actions_by_round = {}
    ano = 0
    for rnd in range(5):
        items = h.rounds[rnd]
        if not items:
            continue
        acts = []
        street_total = defaultdict(float)   # aportado en esta calle (incl. ciegas si rnd<=1)
        if rnd == 1:
            for it in h.rounds[0]:
                if it[0] == 'ACT' and it[2] in ('Post SB', 'Post BB'):
                    street_total[it[1]] += it[3]
        for it in items:
            if it[0] == 'BOARD':
                acts.append(('CARDS', it[1], it[2]))
                continue
            _, name, act, amt = it
            if act == 'Post Ante':
                t, s = 15, amt
            elif act == 'Post SB':
                t, s = 1, amt
            elif act == 'Post BB':
                t, s = 2, amt
            elif act == 'Fold':
                t, s = 0, 0.0
            elif act == 'Check':
                t, s = 4, 0.0
            elif act == 'Call':
                t, s = 3, amt
                street_total[name] += amt
            elif act == 'Bet':
                t, s = 5, amt
                street_total[name] += amt
            elif act == 'Raise (NF)':
                t, s = 23, amt                      # PT4 da la cantidad "hasta"
                delta = amt - street_total[name]
                contrib[name] += max(delta, 0.0)
                street_total[name] = amt
                ano += 1
                acts.append(('ACT', ano, name, t, s))
                continue
            else:
                # Allin: el crudo SIEMPRE lo escribe como tipo 7 con importe
                # incremental. PT4 solo usa "Allin" para calls all-in y subidas
                # all-in incompletas; las subidas completas (aunque sean all-in)
                # las exporta como "Raise (NF)" -> tipo 23.
                t, s = 7, amt
                street_total[name] += amt
            contrib[name] += amt
            ano += 1
            acts.append(('ACT', ano, name, t, s))
        actions_by_round[rnd] = acts

    # Atributo bet: el cliente iPoker NO cuenta la ante de un jugador cuya ultima
    # accion de la mano es una subida preflop (la "subida hasta" absorbe la ante);
    # en cualquier otro caso si la cuenta. Verificado en 748 manos crudas.
    last_act = {}
    for rnd in range(1, 5):
        for it in h.rounds[rnd]:
            if it[0] == 'ACT':
                last_act[it[1]] = (rnd, it[2])
    for it in h.rounds[0]:
        if it[0] == 'ACT' and it[2] == 'Post Ante' and last_act.get(it[1]) == (1, 'Raise (NF)'):
            contrib[it[1]] -= it[3]

    # --- XML del juego ---
    out.append(f' <game gamecode="{h.gamecode}">')
    out.append('  <general>')
    out.append(f'   <startdate>{h.date}</startdate>')
    out.append(f'   <smallblind>{eu(h.sb)}</smallblind>')
    out.append(f'   <bigblind>{eu(h.bb)}</bigblind>')
    out.append(f'   <ante>{eu(h.ante)}</ante>')
    out.append('   <players>')
    for name in sorted(h.seats, key=lambda n: h.seats[n][0]):
        seat, chips, rebuy, addon = h.seats[name]
        dealer = 1 if name == h.dealer else 0
        reg = session_code if name == hero else ''
        out.append(f'    <player addon="{addon}" bet="{eu(contrib[name])}" chips="{eu(chips)}" '
                   f'dealer="{dealer}" name="{esc(name)}" rebuy="{rebuy}" reg_code="{reg}" '
                   f'seat="{seat}" win="{eu(h.wins.get(name, 0.0))}"/>')
    out.append('   </players>')
    out.append('  </general>')
    for rnd in range(5):
        if rnd not in actions_by_round and not (rnd == 1 and h.seats):
            continue
        acts = actions_by_round.get(rnd, [])
        if rnd != 1 and not acts:
            continue
        out.append(f'  <round no="{rnd}">')
        if rnd == 1:
            for name in sorted(h.seats, key=lambda n: h.seats[n][0]):
                if name == hero and h.hero_cards:
                    cards = h.hero_cards
                else:
                    cards = h.shown.get(name, 'X X')
                out.append(f'   <cards player="{esc(name)}" type="Pocket">{cards}</cards>')
        # el crudo escribe primero las acciones de la calle y al final sus cartas
        for a in acts:
            if a[0] != 'CARDS':
                _, no, name, t, s = a
                out.append(f'   <action no="{no}" player="{esc(name)}" sum="{eu(s)}" type="{t}"/>')
        for a in acts:
            if a[0] == 'CARDS':
                out.append(f'   <cards type="{a[1]}">{a[2]}</cards>')
        out.append('  </round>')
    out.append(' </game>')
    return '\n'.join(out), contrib

def write_sessions(hands, summaries=None, out_dir=OUT_DIR):
    os.makedirs(out_dir, exist_ok=True)
    summaries = summaries or {}
    by_tourney = defaultdict(list)
    for h in hands:
        # cada re-entrada (-E2, -E3...) es una sesion distinta, como en el cliente
        by_tourney[(h.tourneycode, h.entry)].append(h)
    for hs in by_tourney.values():
        hs.sort(key=lambda h: (h.date, int(h.gamecode)))
    # emparejar cada sesion con su resumen de torneo, por orden cronologico
    # (la numeracion -E de manos y resumenes no coincide; el orden temporal si)
    match = {}
    by_code = defaultdict(list)
    for key in by_tourney:
        by_code[key[0]].append(key)
    for code, keys in by_code.items():
        keys.sort(key=lambda k: by_tourney[k][0].date)
        cands = sorted(summaries.get(code, []), key=lambda s: s['started'])
        if len(cands) == len(keys):
            for k, s in zip(keys, cands):
                match[k] = s
        else:
            used = set()
            for k in keys:
                t0 = datetime.strptime(by_tourney[k][0].date, '%Y-%m-%d %H:%M:%S')
                best = bestd = None
                for i, s in enumerate(cands):
                    if i in used:
                        continue
                    d = abs((t0 - s['started']).total_seconds())
                    if bestd is None or d < bestd:
                        best, bestd = i, d
                if best is not None and bestd < 6 * 3600:
                    used.add(best)
                    match[k] = cands[best]
    files = 0
    for (code, entry), hs in by_tourney.items():
        first = hs[0]
        hero = next((h.hero for h in hs if h.hero), None) or ''
        cur_sym = first.currency
        cur = 'EUR' if cur_sym == '€' else 'USD'
        session_code = code if not entry else f'{code}{entry:02d}'
        games, total_bets, total_wins = [], 0.0, 0.0
        for h in hs:
            gx, contrib = build_game_xml(h, session_code, hero)
            games.append(gx)
            if hero in h.seats:
                total_bets += contrib.get(hero, 0.0)
                total_wins += h.wins.get(hero, 0.0)
        sm = match.get((code, entry))
        place, win_amt = 0, 0.0
        if sm and hero in sm['players']:
            place, win_amt = sm['players'][hero]
        if sm:
            dur = sm['finished'] - sm['started']
        else:
            t0 = datetime.strptime(hs[0].date, '%Y-%m-%d %H:%M:%S')
            t1 = datetime.strptime(hs[-1].date, '%Y-%m-%d %H:%M:%S')
            dur = t1 - t0
        hh, rem = divmod(int(dur.total_seconds()), 3600)
        mm, ss = divmod(rem, 60)
        buyin = first.buyin_parts or [0.0]
        buyin_str = ' + '.join(eu_money(p, cur_sym) for p in buyin)
        chipsin = next((h.seats[hero][1] for h in hs if hero in h.seats), 0.0)
        g = []
        g.append('<?xml version="1.0" encoding="utf-8"?>')
        g.append(f'<session sessioncode="{session_code}">')
        g.append(' <general>')
        g.append(f'  <client_version>{first.version}</client_version>')
        g.append('  <mode>real</mode>')
        g.append(f'  <gametype>{first.gametype}</gametype>')
        g.append(f'  <tablename>{esc(first.tablename)}</tablename>')
        g.append(f'  <tournamentcurrency>{cur}</tournamentcurrency>')
        g.append(f'  <duration>{hh:02d}:{mm:02d}:{ss:02d}</duration>')
        g.append(f'  <gamecount>{len(hs)}</gamecount>')
        g.append(f'  <startdate>{hs[0].date}</startdate>')
        g.append(f'  <currency>{cur}</currency>')
        g.append(f'  <nickname>{esc(hero)}</nickname>')
        g.append(f'  <bets>{eu(total_bets)}</bets>')
        g.append(f'  <wins>{eu(total_wins)}</wins>')
        g.append(f'  <chipsin>{eu(chipsin)}</chipsin>')
        g.append('  <chipsout>0,00</chipsout>')
        g.append('  <statuspoints>SPs0,00</statuspoints>')
        g.append('  <awardpoints>SPs0,00</awardpoints>')
        g.append('  <ipoints>SPs0,00</ipoints>')
        g.append(f'  <tablesize>{first.tablesize}</tablesize>')
        g.append(f'  <tournamentcode>{code}</tournamentcode>')
        g.append(f'  <tournamentname>{esc(first.tourneyname)}</tournamentname>')
        g.append(f'  <place>{place}</place>')
        g.append(f'  <buyin>{buyin_str}</buyin>')
        g.append(f'  <totalbuyin>{eu_money(sum(buyin), cur_sym)}</totalbuyin>')
        g.append(f'  <win>{eu_money(win_amt, cur_sym)}</win>')
        g.append(' </general>')
        g.extend(games)
        g.append('</session>')
        path = os.path.join(out_dir, f'{session_code}.xml')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(g) + '\n')
        files += 1
    return files, len(hands)

# ── Motor reutilizable (consola y programa con ventana) ─────────────────────

RE_TOURNEY_CODE = re.compile(r', (\d+)(?:-E\d+)? \(Tournament:')

class Cancelado(Exception):
    """El usuario ha pulsado Cancelar."""

def _log_consola(msg, nivel='info'):
    pref = {'aviso': 'AVISO: ', 'error': 'ERROR: '}.get(nivel, '')
    print(pref + str(msg), flush=True)   # msg puede ser un Tx (textos.py): sale en espanol

def listar_entrada(rutas):
    """Separa los .txt exportados de PT4 en ficheros de manos y resumenes de torneo."""
    hand_files, summary_files = [], []
    for a in rutas:
        paths = sorted(glob.glob(os.path.join(a, '*.txt'))) if os.path.isdir(a) else [a]
        for p in paths:
            (summary_files if 'Summary' in os.path.basename(p) else hand_files).append(p)
    return hand_files, summary_files

def resumenes_de_ficheros(summary_files):
    summaries = defaultdict(list)
    for p in summary_files:
        parse_summary_file(p, summaries)
    return summaries

def manos_de_ficheros(hand_files, progreso=None, cancelar=None):
    """Genera el texto de cada mano de los ficheros exportados de PT4."""
    for i, p in enumerate(hand_files, 1):
        if cancelar is not None and cancelar.is_set():
            raise Cancelado()
        for block in re.split(r'\n\s*\n', read_text(p)):
            if block.strip().startswith('GAME #'):
                yield block
        if progreso:
            progreso('leer', i, len(hand_files))

def _fecha_txt(d):
    return d.strftime('%Y-%m-%d %H:%M:%S') if d else None

def convertir(manos, summaries, out_dir, desde=None, hasta=None, total=None,
              log=_log_consola, progreso=None, cancelar=None):
    """Convierte un flujo de manos de PT4 (texto) en XML de iPoker, torneo a torneo.

    manos:     iterable con el texto de cada mano (fichero exportado o base de PT4).
    summaries: {codigo_torneo: [resumen, ...]} (puesto/premio del heroe, inicio/fin).
    desde/hasta (datetime; hasta EXCLUSIVO): se convierte el torneo COMPLETO si alguna
               de sus manos cae en el rango, para que un archivo nunca quede a medias.
    total:     numero de manos esperado (solo para el progreso de la fase de lectura).
    progreso(fase, hecho, total) con fase 'leer' o 'convertir'.
    cancelar:  threading.Event; si se activa se lanza Cancelado.
    """
    t0 = time.time()
    stats = {'leidas': 0, 'manos': 0, 'archivos': 0, 'torneos': 0,
             'fuera_de_fechas': 0, 'sin_torneo': 0, 'desconocidas': Counter()}
    d0, d1 = _fecha_txt(desde), _fecha_txt(hasta)

    def check():
        if cancelar is not None and cancelar.is_set():
            raise Cancelado()

    tmpdir = tempfile.mkdtemp(prefix='pt4ipoker_')
    try:
        # fase 1: trocear las manos por torneo a disco (pueden ser GBs)
        buffers = defaultdict(list)
        pending = 0
        def flush():
            for code, blocks in buffers.items():
                with open(os.path.join(tmpdir, code + '.txt'), 'a', encoding='utf-8') as fh:
                    fh.write('\n\n'.join(blocks) + '\n\n')
            buffers.clear()
        for block in manos:
            b = block.strip()
            if not b.startswith('GAME #'):
                continue
            stats['leidas'] += 1
            m = RE_TOURNEY_CODE.search(b)
            if not m:
                stats['sin_torneo'] += 1
                continue
            buffers[m.group(1)].append(b)
            pending += len(b)
            if pending > 100_000_000:
                flush()
                pending = 0
            if stats['leidas'] % 5000 == 0:
                check()
                if progreso and total:
                    progreso('leer', stats['leidas'], total)
        flush()
        check()
        if progreso and total:
            progreso('leer', stats['leidas'], total)

        # fase 2: convertir torneo a torneo (memoria acotada) con dedupe por gamecode
        buckets = sorted(glob.glob(os.path.join(tmpdir, '*.txt')))
        for i, bpath in enumerate(buckets, 1):
            check()
            hands = []
            parse_file(bpath, hands, stats['desconocidas'])
            seen = set()
            hands = [h for h in hands if h.gamecode not in seen and not seen.add(h.gamecode)]
            if (d0 or d1) and not any((not d0 or h.date >= d0) and (not d1 or h.date < d1)
                                      for h in hands):
                stats['fuera_de_fechas'] += 1
            elif hands:
                f, n = write_sessions(hands, summaries, out_dir)
                stats['archivos'] += f
                stats['manos'] += n
                stats['torneos'] += 1
            os.remove(bpath)
            if progreso and (i % 25 == 0 or i == len(buckets)):
                progreso('convertir', i, len(buckets))
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    stats['segundos'] = time.time() - t0
    if stats['sin_torneo']:
        log(Tx('sin_torneo', n=stats['sin_torneo']), 'aviso')
    if stats['desconocidas']:
        log(Tx('lineas_raras'), 'aviso')
        for shape, n in stats['desconocidas'].most_common(10):
            log(f'  {n:8d}  {shape}', 'aviso')
    return stats

def _fecha_arg(s):
    return datetime.strptime(s, '%Y-%m-%d')

def main():
    ap = argparse.ArgumentParser(
        description='Manos de PT4 (texto iPoker) -> XML original de iPoker para Hand2Note')
    ap.add_argument('rutas', nargs='*', default=[IN_DIR],
                    help=f'carpetas o ficheros exportados de PT4 (por defecto "{IN_DIR}")')
    ap.add_argument('--salida', default=OUT_DIR, help=f'carpeta de salida (por defecto "{OUT_DIR}")')
    ap.add_argument('--desde', type=_fecha_arg, help='AAAA-MM-DD, incluido')
    ap.add_argument('--hasta', type=_fecha_arg, help='AAAA-MM-DD, incluido')
    a = ap.parse_args()

    hand_files, summary_files = listar_entrada(a.rutas)
    summaries = resumenes_de_ficheros(summary_files)
    print(f'{len(summary_files)} resumenes, {len(hand_files)} archivos de manos')

    def prog(fase, hecho, total):
        if fase == 'leer' and hecho % 100 == 0:
            print(f'  leidos {hecho}/{total} archivos')
        elif fase == 'convertir' and hecho % 1000 == 0:
            print(f'  convertidos {hecho}/{total} torneos')

    hasta = a.hasta + timedelta(days=1) if a.hasta else None
    st = convertir(manos_de_ficheros(hand_files, prog), summaries, a.salida,
                   a.desde, hasta, progreso=prog)
    if st['fuera_de_fechas']:
        print(f"{st['fuera_de_fechas']} torneos fuera del rango de fechas")
    print(f"{st['manos']} manos convertidas -> {st['archivos']} archivos XML en \"{a.salida}\"")

if __name__ == '__main__':
    main()
