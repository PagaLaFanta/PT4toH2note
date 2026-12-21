# -*- coding: utf-8 -*-
"""
Conversor PT4 → iPoker  (programa con ventana)

Convierte manos de torneo de iPoker guardadas en PokerTracker 4 al XML original
del cliente iPoker, el formato que importa Hand2Note.

- Origen: la base de datos de PT4 (solo lectura) o una carpeta con exports de PT4.
- Fechas: todas, después de, antes de o entre dos fechas (incluidas).
- Salida: un XML por torneo/entrada en la carpeta elegida.
- Idioma: español o inglés con las banderitas de arriba a la derecha. Los textos
  están en textos.py y se cambian en vivo, consola incluida.

Se abre con doble clic en el lanzador .pyw, con  pythonw conversor_gui.py  o con
la build PT4toH2note.exe (build.py).
"""
import os, sys, json, queue, threading, traceback, calendar, time
from datetime import date, datetime, timedelta
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import pt4_to_ipoker as conv   # noqa: E402
import pt4_db                  # noqa: E402
import textos                  # noqa: E402
from textos import Tx, Unir, t, fmt_fecha   # noqa: E402

# Carpeta de trabajo (carpetas por defecto de entrada y salida): la del script o,
# en la build de PyInstaller (.exe de un solo archivo), la del .exe; no la carpeta
# temporal donde PyInstaller descomprime el código.
BASE = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, 'frozen', False) else AQUI
AJUSTES = os.path.join(os.environ.get('APPDATA') or BASE, 'ConversorPT4iPoker', 'ajustes.json')

# ── Paleta ───────────────────────────────────────────────────────────────────
BG = '#111318'
CARD = '#1a1d25'
CARD2 = '#242836'
CARD3 = '#2e3344'
FIELD = '#0f1116'
BORDER = '#2a2f3d'
FG = '#e8eaf0'
MUTED = '#8a91a3'
ACCENT = '#35c98a'
ACCENT_H = '#4ad89b'
ACCENT_P = '#2aa873'
ACCENT_DIM = '#17342a'
WARN = '#f2b84b'
DANGER = '#ff6b7a'
INFO = '#7cb8ff'
CONSOLA_BG = '#0b0d11'

F_BASE = ('Segoe UI', 10)
F_SMALL = ('Segoe UI', 9)
F_BOLD = ('Segoe UI Semibold', 10)
F_H = ('Segoe UI Semibold', 11)
F_TITLE = ('Segoe UI Semibold', 17)
F_MONO = ('Consolas', 10)


def parse_fecha(s):
    s = (s or '').strip()
    for f in ('%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y', '%Y-%m-%d', '%d/%m/%y'):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    raise ValueError(s)


def duracion(seg):
    seg = int(round(seg))
    if seg < 60:
        return f'{seg} s'
    m, s = divmod(seg, 60)
    return f'{m} min {s:02d} s' if m < 60 else f'{m // 60} h {m % 60:02d} min'


def texto_error(e):
    """Lo que se enseña de una excepción: traducible si el mensaje es nuestro, literal si no."""
    if isinstance(e, pt4_db.ErrorConexion):
        return e.tx()
    if e.args and isinstance(e.args[0], (Tx, Unir)):
        return e.args[0]
    return str(e)


# ── Icono ────────────────────────────────────────────────────────────────────
def dibujar_icono(lado):
    """Pica negra sobre cuadrado verde redondeado (icono de la ventana y del .exe)."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new('RGBA', (lado, lado), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, lado - 1, lado - 1), radius=int(lado * 0.24), fill=ACCENT)
    try:
        fnt = ImageFont.truetype('seguisym.ttf', int(lado * 0.68))
    except OSError:
        fnt = ImageFont.load_default()
    d.text((lado / 2, lado * 0.53), '♠', font=fnt, fill='#0b1410', anchor='mm')
    return im


# ── Banderas ─────────────────────────────────────────────────────────────────
def _banda(d, p0, p1, n, a, b, color):
    """Franja paralela al segmento p0→p1, entre los desplazamientos a y b sobre la normal n."""
    (x0, y0), (x1, y1), (nx, ny) = p0, p1, n
    d.polygon([(x0 + nx * a, y0 + ny * a), (x1 + nx * a, y1 + ny * a),
               (x1 + nx * b, y1 + ny * b), (x0 + nx * b, y0 + ny * b)], fill=color)


def dibujar_bandera(cod, w, h, fondo=BG):
    """Bandera de España ('es') o del Reino Unido ('en') de w×h píxeles. Se dibuja a 8×
    y se reduce para que quede nítida, con esquinas redondeadas y un filo claro para
    que se distinga sobre el fondo oscuro."""
    from PIL import Image, ImageDraw
    k = 8
    W, H = w * k, h * k
    im = Image.new('RGB', (W, H))
    d = ImageDraw.Draw(im)
    if cod == 'es':
        d.rectangle((0, 0, W, H), fill='#AA151B')
        d.rectangle((0, H * 0.25, W, H * 0.75), fill='#F1BF00')
    else:
        u = H / 30.0                       # unidad de las proporciones oficiales
        cx, cy = W / 2.0, H / 2.0
        d.rectangle((0, 0, W, H), fill='#012169')
        largo = (cx ** 2 + cy ** 2) ** 0.5
        brazos = []
        # aspas: la roja va desplazada a un lado distinto en cada brazo (molinete)
        for ex, ey, abajo in ((0, 0, True), (W, 0, False), (W, H, False), (0, H, True)):
            ux, uy = (ex - cx) / largo, (ey - cy) / largo
            n = (-uy, ux) if (ux > 0) == abajo else (uy, -ux)
            fin = (ex + ux * 6 * u, ey + uy * 6 * u)
            brazos.append((fin, n))
        for fin, n in brazos:
            _banda(d, (cx, cy), fin, n, -3 * u, 3 * u, 'white')
        for fin, n in brazos:
            _banda(d, (cx, cy), fin, n, 0, 2 * u, '#C8102E')
        d.rectangle((cx - 5 * u, 0, cx + 5 * u, H), fill='white')
        d.rectangle((0, cy - 5 * u, W, cy + 5 * u), fill='white')
        d.rectangle((cx - 3 * u, 0, cx + 3 * u, H), fill='#C8102E')
        d.rectangle((0, cy - 3 * u, W, cy + 3 * u), fill='#C8102E')
    radio = max(k, int(H * 0.14))
    mascara = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, W - 1, H - 1), radius=radio, fill=255)
    lienzo = Image.new('RGB', (W, H), fondo)
    lienzo.paste(im, (0, 0), mascara)
    filo = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(filo).rounded_rectangle((0, 0, W - 1, H - 1), radius=radio,
                                           outline=(255, 255, 255, 46), width=k)
    lienzo = Image.alpha_composite(lienzo.convert('RGBA'), filo).convert('RGB')
    return lienzo.resize((w, h), getattr(Image, 'Resampling', Image).LANCZOS)


def atenuar(im, fondo=BG, cuanto=0.55):
    from PIL import Image
    return Image.blend(im, Image.new('RGB', im.size, fondo), cuanto)


# ── Calendario desplegable ───────────────────────────────────────────────────
class Calendario(tk.Toplevel):
    def __init__(self, app, ancla, inicial, al_elegir):
        super().__init__(app)
        self.overrideredirect(True)
        self.attributes('-topmost', True)
        self.configure(bg=BORDER)
        self.app, self.al_elegir, self.sel = app, al_elegir, inicial
        d = inicial or date.today()
        self.anio, self.mes = d.year, d.month
        px = app.px
        cuerpo = tk.Frame(self, bg=CARD, padx=px(10), pady=px(8))
        cuerpo.pack(padx=1, pady=1)
        cab = tk.Frame(cuerpo, bg=CARD)
        cab.pack(fill='x')
        self._flecha(cab, '‹', -1).pack(side='left')
        self.titulo = tk.Label(cab, bg=CARD, fg=FG, font=F_BOLD)
        self.titulo.pack(side='left', expand=True)
        self._flecha(cab, '›', 1).pack(side='right')
        self.rejilla = tk.Frame(cuerpo, bg=CARD)
        self.rejilla.pack(pady=(px(6), 0))
        pie = tk.Frame(cuerpo, bg=CARD)
        pie.pack(fill='x', pady=(px(6), 0))
        hoy = tk.Label(pie, text=t('hoy'), bg=CARD, fg=ACCENT, font=F_SMALL, cursor='hand2')
        hoy.pack(side='left')
        hoy.bind('<Button-1>', lambda e: self.elegir(date.today()))
        self.pintar()
        self.update_idletasks()
        x = ancla.winfo_rootx()
        y = ancla.winfo_rooty() + ancla.winfo_height() + px(4)
        self.geometry(f'+{x}+{y}')
        self.bind('<Escape>', lambda e: self.destroy())
        self.bind('<FocusOut>', lambda e: self.destroy() if e.widget is self else None)
        self.after(20, self.focus_force)

    def _flecha(self, padre, texto, paso):
        l = tk.Label(padre, text=texto, bg=CARD, fg=MUTED, font=('Segoe UI', 14), cursor='hand2',
                     padx=self.app.px(8))
        l.bind('<Button-1>', lambda e: self.mover(paso))
        l.bind('<Enter>', lambda e: l.configure(fg=FG))
        l.bind('<Leave>', lambda e: l.configure(fg=MUTED))
        return l

    def mover(self, paso):
        m = self.mes - 1 + paso
        self.anio, self.mes = self.anio + m // 12, m % 12 + 1
        self.pintar()

    def pintar(self):
        for w in self.rejilla.winfo_children():
            w.destroy()
        idioma = textos.idioma()
        self.titulo.configure(text=f'{textos.MESES[idioma][self.mes - 1].capitalize()} {self.anio}')
        for c, dname in enumerate(textos.DIAS[idioma]):
            tk.Label(self.rejilla, text=dname, bg=CARD, fg=MUTED, font=F_SMALL, width=3).grid(row=0, column=c)
        hoy = date.today()
        for f, semana in enumerate(calendar.Calendar(0).monthdayscalendar(self.anio, self.mes), 1):
            for c, dia in enumerate(semana):
                if not dia:
                    tk.Label(self.rejilla, text='', bg=CARD, width=3).grid(row=f, column=c)
                    continue
                d = date(self.anio, self.mes, dia)
                es_sel = d == self.sel
                fondo = ACCENT if es_sel else CARD
                color = '#0b1410' if es_sel else (ACCENT if d == hoy else FG)
                l = tk.Label(self.rejilla, text=str(dia), bg=fondo, fg=color, width=3,
                             font=F_BOLD if (es_sel or d == hoy) else F_BASE, cursor='hand2',
                             pady=self.app.px(3))
                l.grid(row=f, column=c, padx=1, pady=1)
                l.bind('<Button-1>', lambda e, d=d: self.elegir(d))
                if not es_sel:
                    l.bind('<Enter>', lambda e, l=l: l.configure(bg=CARD3))
                    l.bind('<Leave>', lambda e, l=l: l.configure(bg=CARD))

    def elegir(self, d):
        self.al_elegir(d)
        self.destroy()


# ── Ventana principal ────────────────────────────────────────────────────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.escala = max(1.0, self.winfo_fpixels('1i') / 96.0)
        self._ajustes = self._leer_ajustes()
        textos.poner_idioma(self._ajustes.get('idioma') or textos.idioma_sistema())
        self.title(t('app'))
        self.configure(bg=BG)
        self.geometry(f'{self.px(1180)}x{self.px(800)}')
        self.minsize(self.px(1000), self.px(700))
        self.q = queue.Queue()
        self.cancelar = threading.Event()
        self.hilo = None
        self.cal = None
        self.bases = pt4_db.bases_configuradas()
        self._controles = []
        self._tr = {}            # textos en pantalla, para volver a escribirlos al cambiar de idioma
        self._lineas = []        # consola: (hora, nivel, texto)
        self._tx_fechas = ''

        self._estilos()
        self._icono()
        self._variables()
        self._construir()
        self._cargar_ajustes()
        self.protocol('WM_DELETE_WINDOW', self.cerrar)
        self.after(80, self.procesar_cola)
        self._bienvenida()

    def px(self, n):
        return int(round(n * self.escala))

    def T(self, w, valor, **otros):
        """Pone en el widget un texto (Tx traducible o str literal) y lo apunta para
        volver a escribirlo en el otro idioma si se cambia."""
        self._tr[str(w)] = (w, valor)
        w.configure(text=str(valor), **otros)
        return w

    # ── estilo ────────────────────────────────────────────────────────────
    def _estilos(self):
        st = ttk.Style(self)
        st.theme_use('clam')
        st.configure('.', background=CARD, foreground=FG, fieldbackground=FIELD, bordercolor=BORDER,
                     lightcolor=BORDER, darkcolor=BORDER, troughcolor=CARD2, font=F_BASE,
                     focuscolor=ACCENT, selectbackground=ACCENT_DIM, selectforeground=FG)
        pad = (self.px(8), self.px(6))
        st.configure('TEntry', fieldbackground=FIELD, foreground=FG, insertcolor=FG, padding=pad)
        st.map('TEntry', bordercolor=[('focus', ACCENT)], lightcolor=[('focus', ACCENT)],
               fieldbackground=[('disabled', CARD)], foreground=[('disabled', '#565c6c')])
        st.configure('TCombobox', fieldbackground=FIELD, background=CARD2, foreground=FG,
                     arrowcolor=FG, padding=pad, arrowsize=self.px(14))
        st.map('TCombobox', fieldbackground=[('readonly', FIELD), ('disabled', CARD)],
               foreground=[('readonly', FG), ('disabled', '#565c6c')],
               selectbackground=[('readonly', FIELD)], selectforeground=[('readonly', FG)],
               bordercolor=[('focus', ACCENT)], lightcolor=[('focus', ACCENT)],
               background=[('active', CARD3)])
        self.option_add('*TCombobox*Listbox.background', FIELD)
        self.option_add('*TCombobox*Listbox.foreground', FG)
        self.option_add('*TCombobox*Listbox.selectBackground', ACCENT_DIM)
        self.option_add('*TCombobox*Listbox.selectForeground', FG)
        self.option_add('*TCombobox*Listbox.font', F_BASE)
        self.option_add('*TCombobox*Listbox.borderWidth', 0)

        st.configure('Accent.TButton', background=ACCENT, foreground='#0b1410', font=('Segoe UI Semibold', 11),
                     padding=(self.px(26), self.px(10)), borderwidth=0, relief='flat',
                     bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT)
        st.map('Accent.TButton',
               background=[('disabled', '#1f3a30'), ('pressed', ACCENT_P), ('active', ACCENT_H)],
               foreground=[('disabled', '#4f7a67')],
               bordercolor=[('disabled', '#1f3a30'), ('active', ACCENT_H)],
               lightcolor=[('disabled', '#1f3a30'), ('active', ACCENT_H)],
               darkcolor=[('disabled', '#1f3a30'), ('active', ACCENT_H)])
        for nombre, color in (('Ghost', FG), ('Danger', DANGER)):
            st.configure(f'{nombre}.TButton', background=CARD2, foreground=color, borderwidth=0,
                         padding=(self.px(12), self.px(6)), relief='flat',
                         bordercolor=CARD2, lightcolor=CARD2, darkcolor=CARD2)
            st.map(f'{nombre}.TButton',
                   background=[('disabled', CARD), ('pressed', BORDER), ('active', CARD3)],
                   foreground=[('disabled', '#565c6c')],
                   bordercolor=[('active', CARD3), ('disabled', CARD)],
                   lightcolor=[('active', CARD3), ('disabled', CARD)],
                   darkcolor=[('active', CARD3), ('disabled', CARD)])
        st.configure('Accent.Horizontal.TProgressbar', troughcolor=CARD2, background=ACCENT,
                     bordercolor=CARD2, lightcolor=ACCENT, darkcolor=ACCENT, thickness=self.px(8))
        st.configure('Vertical.TScrollbar', background=CARD2, troughcolor=CONSOLA_BG, bordercolor=CONSOLA_BG,
                     arrowcolor=MUTED, lightcolor=CARD2, darkcolor=CARD2, gripcount=0)
        st.map('Vertical.TScrollbar', background=[('active', CARD3)])

    def _icono(self):
        """Icono de la ventana (pica sobre fondo verde) y banderas, dibujados con Pillow si está."""
        self._img_icono = self._img_cabecera = None
        self._img_banderas = {}
        try:
            from PIL import ImageTk
            self._img_icono = ImageTk.PhotoImage(dibujar_icono(64))
            self._img_cabecera = ImageTk.PhotoImage(dibujar_icono(self.px(40)))
            self.iconphoto(True, self._img_icono)
            for cod in textos.IDIOMAS:
                im = dibujar_bandera(cod, self.px(22), self.px(15))
                self._img_banderas[cod] = (ImageTk.PhotoImage(im), ImageTk.PhotoImage(atenuar(im)))
        except Exception:
            self._img_banderas = {}

    # ── variables ─────────────────────────────────────────────────────────
    def _variables(self):
        self.v_fuente = tk.StringVar(value='bd')
        self.v_bd = tk.StringVar()
        self.v_base = tk.StringVar()
        self.v_host = tk.StringVar(value='localhost')
        self.v_puerto = tk.StringVar(value='5432')
        self.v_usuario = tk.StringVar(value='postgres')
        self.v_clave = tk.StringVar()
        carpeta = os.path.join(BASE, conv.IN_DIR)
        self.v_carpeta = tk.StringVar(value=carpeta if os.path.isdir(carpeta) else '')
        self.v_modo = tk.StringVar(value='todas')
        self.v_desde = tk.StringVar()
        self.v_hasta = tk.StringVar()
        self.v_salida = tk.StringVar(value=os.path.join(BASE, conv.OUT_DIR))
        for v in (self.v_modo, self.v_desde, self.v_hasta):
            v.trace_add('write', lambda *_: self._actualizar_fechas())
        self.v_fuente.trace_add('write', lambda *_: self._actualizar_fuente())

    # ── construccion ──────────────────────────────────────────────────────
    def _tarjeta(self, padre, numero, titulo):
        borde = tk.Frame(padre, bg=BORDER)
        dentro = tk.Frame(borde, bg=CARD, padx=self.px(16), pady=self.px(14))
        dentro.pack(fill='both', expand=True, padx=1, pady=1)
        cab = tk.Frame(dentro, bg=CARD)
        cab.pack(fill='x', pady=(0, self.px(10)))
        if numero:
            tk.Label(cab, text=str(numero), bg=ACCENT_DIM, fg=ACCENT, font=F_BOLD,
                     width=2).pack(side='left', padx=(0, self.px(9)))
        self.T(tk.Label(cab, bg=CARD, fg=FG, font=F_H), titulo).pack(side='left')
        return borde, dentro, cab

    def _segmentado(self, padre, var, opciones):
        fr = tk.Frame(padre, bg=CARD2, padx=self.px(3), pady=self.px(3))
        botones = {}
        for valor, texto in opciones:
            b = tk.Radiobutton(fr, value=valor, variable=var, indicatoron=False,
                               bg=CARD2, fg=MUTED, selectcolor=ACCENT_DIM, activebackground=CARD3,
                               activeforeground=FG, bd=0, highlightthickness=0, relief='flat',
                               offrelief='flat', padx=self.px(12), pady=self.px(5), font=F_BASE,
                               cursor='hand2')
            self.T(b, texto).pack(side='left', padx=1)
            botones[valor] = b
            self._controles.append(b)

        def pintar(*_):
            for v, b in botones.items():
                sel = var.get() == v
                b.configure(fg=ACCENT if sel else MUTED, font=F_BOLD if sel else F_BASE)
        var.trace_add('write', pintar)
        pintar()
        return fr

    def _etiqueta(self, padre, valor, **kw):
        l = tk.Label(padre, bg=kw.pop('bg', CARD), fg=kw.pop('fg', MUTED),
                     font=kw.pop('font', F_SMALL), anchor='w', justify='left', **kw)
        return self.T(l, valor)

    def _boton(self, padre, valor, comando, estilo='Ghost.TButton', **kw):
        return self.T(ttk.Button(padre, style=estilo, command=comando, cursor='hand2', **kw), valor)

    def _chip(self, padre, texto, accion):
        l = tk.Label(padre, bg=CARD2, fg=MUTED, font=F_SMALL, cursor='hand2',
                     padx=self.px(9), pady=self.px(3))
        l.bind('<Button-1>', lambda e: accion() if not self._ocupado() else None)
        l.bind('<Enter>', lambda e: l.configure(fg=FG, bg=CARD3))
        l.bind('<Leave>', lambda e: l.configure(fg=MUTED, bg=CARD2))
        return self.T(l, texto)

    def _construir(self):
        px = self.px
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # cabecera
        cab = tk.Frame(self, bg=BG, padx=px(22), pady=px(16))
        cab.grid(row=0, column=0, sticky='ew')
        if self._img_cabecera:
            tk.Label(cab, image=self._img_cabecera, bg=BG).pack(side='left', padx=(0, px(12)))
        bloque = tk.Frame(cab, bg=BG)
        bloque.pack(side='left')
        self.T(tk.Label(bloque, bg=BG, fg=FG, font=F_TITLE), Tx('app')).pack(anchor='w')
        self.T(tk.Label(bloque, bg=BG, fg=MUTED, font=F_BASE), Tx('subtitulo')).pack(anchor='w')
        derecha = tk.Frame(cab, bg=BG)
        derecha.pack(side='right', fill='y')
        self._construir_banderas(derecha)
        if self.bases:
            pill, pill_fg = Tx('pt4_ok', n=len(self.bases)), ACCENT
        else:
            pill, pill_fg = Tx('pt4_no'), WARN
        self.T(tk.Label(derecha, bg=CARD2, fg=pill_fg, font=F_SMALL, padx=px(12), pady=px(5)),
               pill).pack(side='bottom', anchor='e')

        # cuerpo
        cuerpo = tk.Frame(self, bg=BG, padx=px(22))
        cuerpo.grid(row=1, column=0, sticky='nsew')
        cuerpo.columnconfigure(1, weight=1)
        cuerpo.rowconfigure(0, weight=1)
        izq = tk.Frame(cuerpo, bg=BG)
        izq.grid(row=0, column=0, sticky='nsw', padx=(0, px(16)))
        der = tk.Frame(cuerpo, bg=BG)
        der.grid(row=0, column=1, sticky='nsew')
        self._tarjeta_origen(izq)
        self._tarjeta_fechas(izq)
        self._tarjeta_salida(der)
        self._tarjeta_consola(der)

        # pie
        pie = tk.Frame(self, bg=BG, padx=px(22), pady=px(16))
        pie.grid(row=2, column=0, sticky='ew')
        pie.columnconfigure(0, weight=1)
        self.barra = ttk.Progressbar(pie, style='Accent.Horizontal.TProgressbar', maximum=100)
        self.barra.grid(row=0, column=0, columnspan=3, sticky='ew', pady=(0, px(12)))
        self.lbl_estado = self.T(tk.Label(pie, bg=BG, fg=MUTED, font=F_BASE, anchor='w'), Tx('listo'))
        self.lbl_estado.grid(row=1, column=0, sticky='w')
        self.btn_cancelar = self._boton(pie, Tx('cancelar'), self.pedir_cancelar, 'Danger.TButton',
                                        state='disabled')
        self.btn_cancelar.grid(row=1, column=1, padx=(0, px(10)))
        self.btn_convertir = self._boton(pie, Tx('convertir'), self.convertir, 'Accent.TButton')
        self.btn_convertir.grid(row=1, column=2)
        self._actualizar_fuente()
        self._actualizar_fechas()

    def _construir_banderas(self, padre):
        """Dos banderitas arriba a la derecha; la del idioma activo, encendida y subrayada."""
        px = self.px
        fila = tk.Frame(padre, bg=BG)
        fila.pack(side='top', anchor='e')
        self._banderas = {}
        for cod in textos.IDIOMAS:
            celda = tk.Frame(fila, bg=BG)
            celda.pack(side='left', padx=(px(7), 0))
            if self._img_banderas:
                l = tk.Label(celda, bg=BG, bd=0, cursor='hand2')
            else:
                l = tk.Label(celda, text=cod.upper(), bg=BG, font=F_SMALL, cursor='hand2')
            l.pack()
            raya = tk.Frame(celda, bg=BG, height=px(2))
            raya.pack(fill='x', pady=(px(3), 0))
            l.bind('<Button-1>', lambda e, c=cod: self.cambiar_idioma(c))
            l.bind('<Enter>', lambda e, c=cod: self._pintar_banderas(c))
            l.bind('<Leave>', lambda e: self._pintar_banderas())
            self._banderas[cod] = (l, raya)
        self._pintar_banderas()

    def _pintar_banderas(self, encima=None):
        actual = textos.idioma()
        for cod, (l, raya) in self._banderas.items():
            vivo = cod in (actual, encima)
            if self._img_banderas:
                l.configure(image=self._img_banderas[cod][0 if vivo else 1])
            else:
                l.configure(fg=FG if vivo else MUTED)
            raya.configure(bg=ACCENT if cod == actual else BG)

    def _tarjeta_origen(self, padre):
        px = self.px
        borde, c, _ = self._tarjeta(padre, 1, Tx('origen'))
        borde.pack(fill='x', pady=(0, px(14)))
        self._segmentado(c, self.v_fuente, [('bd', Tx('fuente_bd')),
                                            ('carpeta', Tx('fuente_carpeta'))]).pack(anchor='w')

        # panel base de datos
        self.panel_bd = tk.Frame(c, bg=CARD)
        self._etiqueta(self.panel_bd, Tx('base_datos')).pack(anchor='w', pady=(px(10), px(2)))
        self.combo = ttk.Combobox(self.panel_bd, textvariable=self.v_bd, state='readonly',
                                  values=[str(b) for b in self.bases], width=44)
        self.combo.pack(fill='x')
        self.combo.bind('<<ComboboxSelected>>', lambda e: self._base_elegida())
        self._controles.append(self.combo)
        fila = tk.Frame(self.panel_bd, bg=CARD)
        fila.pack(fill='x', pady=(px(8), 0))
        self.btn_probar = self._boton(fila, Tx('probar'), self.probar_conexion)
        self.btn_probar.pack(side='left')
        self._controles.append(self.btn_probar)
        self.lbl_detalles = self.T(tk.Label(fila, bg=CARD, fg=MUTED, font=F_SMALL, cursor='hand2'),
                                   Tx('detalles_cerrados'))
        self.lbl_detalles.pack(side='right')
        self.lbl_detalles.bind('<Button-1>', lambda e: self._alternar_detalles())
        self.lbl_bd = self._etiqueta(self.panel_bd, '', wraplength=px(420))
        self.lbl_bd.pack(anchor='w', pady=(px(8), 0))

        self.detalles = tk.Frame(self.panel_bd, bg=CARD)
        campos = [(Tx('campo_base'), self.v_base, None, 0, 0, 2),
                  (Tx('campo_servidor'), self.v_host, None, 1, 0, 1),
                  (Tx('campo_puerto'), self.v_puerto, None, 1, 1, 1),
                  (Tx('campo_usuario'), self.v_usuario, None, 2, 0, 1),
                  (Tx('campo_clave'), self.v_clave, '•', 2, 1, 1)]
        for texto, var, show, f, col, span in campos:
            celda = tk.Frame(self.detalles, bg=CARD)
            celda.grid(row=f, column=col, columnspan=span, sticky='ew',
                       padx=(0 if col == 0 else px(8), 0), pady=(px(6), 0))
            self._etiqueta(celda, texto).pack(anchor='w')
            e = ttk.Entry(celda, textvariable=var, show=show or '')
            e.pack(fill='x', pady=(px(2), 0))
            self._controles.append(e)
        self.detalles.columnconfigure(0, weight=3)
        self.detalles.columnconfigure(1, weight=2)
        self._detalles_visibles = False

        # panel carpeta
        self.panel_carpeta = tk.Frame(c, bg=CARD)
        self._etiqueta(self.panel_carpeta, Tx('ayuda_carpeta'),
                       wraplength=px(420)).pack(anchor='w', pady=(px(10), px(2)))
        fila = tk.Frame(self.panel_carpeta, bg=CARD)
        fila.pack(fill='x')
        e = ttk.Entry(fila, textvariable=self.v_carpeta)
        e.pack(side='left', fill='x', expand=True)
        b = self._boton(fila, Tx('examinar'),
                        lambda: self._elegir_carpeta(self.v_carpeta, Tx('titulo_carpeta_exports')))
        b.pack(side='left', padx=(px(8), 0))
        self._controles += [e, b]

    def _tarjeta_fechas(self, padre):
        px = self.px
        borde, c, _ = self._tarjeta(padre, 2, Tx('fechas'))
        borde.pack(fill='x', pady=(0, px(14)))
        self._segmentado(c, self.v_modo, [('todas', Tx('modo_todas')), ('despues', Tx('modo_despues')),
                                          ('antes', Tx('modo_antes')), ('entre', Tx('modo_entre'))]
                         ).pack(anchor='w')
        fila = tk.Frame(c, bg=CARD)
        fila.pack(fill='x', pady=(px(10), 0))
        self.ent_fecha = {}
        for i, (clave, var) in enumerate((('desde', self.v_desde), ('hasta', self.v_hasta))):
            celda = tk.Frame(fila, bg=CARD)
            celda.grid(row=0, column=i, sticky='w', padx=(0, px(14)))
            self._etiqueta(celda, Tx(clave)).pack(anchor='w')
            caja = tk.Frame(celda, bg=CARD)
            caja.pack(anchor='w', pady=(px(2), 0))
            e = ttk.Entry(caja, textvariable=var, width=12)
            e.pack(side='left')
            b = ttk.Button(caja, text='▾', width=2, style='Ghost.TButton', cursor='hand2',
                           command=lambda v=var, ancla=caja: self._abrir_calendario(v, ancla))
            b.pack(side='left', padx=(px(4), 0))
            self.ent_fecha[clave] = (e, b)
        chips = tk.Frame(c, bg=CARD)
        chips.pack(anchor='w', pady=(px(10), 0))
        for clave in ('hoy', 'ayer', 'ult7', 'ult30', 'este_mes', 'este_anio'):
            self._chip(chips, Tx(clave), lambda clave=clave: self._poner_rango(*self._atajo(clave))).pack(
                side='left', padx=(0, px(6)))
        self.lbl_fechas = self._etiqueta(c, '', wraplength=px(420))
        self.lbl_fechas.pack(anchor='w', pady=(px(10), 0))
        fila = tk.Frame(c, bg=CARD)
        fila.pack(fill='x', pady=(px(8), 0))
        self.btn_contar = self._boton(fila, Tx('contar'), self.contar_manos)
        self.btn_contar.pack(side='left')
        self._controles.append(self.btn_contar)
        self.lbl_conteo = self._etiqueta(fila, '', fg=FG, font=F_BASE)
        self.lbl_conteo.pack(side='left', padx=(px(10), 0))

    def _tarjeta_salida(self, padre):
        px = self.px
        borde, c, _ = self._tarjeta(padre, 3, Tx('salida'))
        borde.pack(fill='x', pady=(0, px(14)))
        fila = tk.Frame(c, bg=CARD)
        fila.pack(fill='x')
        e = ttk.Entry(fila, textvariable=self.v_salida)
        e.pack(side='left', fill='x', expand=True)
        b = self._boton(fila, Tx('examinar'), lambda: self._elegir_carpeta(self.v_salida, Tx('salida')))
        b.pack(side='left', padx=(px(8), 0))
        self._boton(fila, Tx('abrir'), self.abrir_salida).pack(side='left', padx=(px(6), 0))
        self._controles += [e, b]
        # el ancho de esta columna cambia con la ventana: el texto se ajusta a lo que haya
        ayuda = self._etiqueta(c, Tx('ayuda_salida'), wraplength=px(300))
        ayuda.pack(anchor='w', fill='x', pady=(px(8), 0))
        ayuda.bind('<Configure>', lambda e: ayuda.configure(wraplength=max(px(200), e.width - px(4))))

    def _tarjeta_consola(self, padre):
        px = self.px
        borde, c, cab = self._tarjeta(padre, None, Tx('consola'))
        borde.pack(fill='both', expand=True)
        self._boton(cab, Tx('limpiar'), self.limpiar_consola).pack(side='right')
        self._boton(cab, Tx('copiar'), self.copiar_consola).pack(side='right', padx=(0, px(6)))
        marco = tk.Frame(c, bg=CONSOLA_BG)
        marco.pack(fill='both', expand=True)
        self.consola = tk.Text(marco, bg=CONSOLA_BG, fg=FG, insertbackground=FG, font=F_MONO, bd=0,
                               relief='flat', wrap='word', padx=px(12), pady=px(10), state='disabled',
                               highlightthickness=0, selectbackground=ACCENT_DIM, spacing1=px(1),
                               spacing3=px(1), cursor='arrow')
        sb = ttk.Scrollbar(marco, orient='vertical', command=self.consola.yview)
        self.consola.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.consola.pack(side='left', fill='both', expand=True)
        for tag, color in (('ts', '#4b5163'), ('info', FG), ('ok', ACCENT), ('aviso', WARN),
                           ('error', DANGER), ('dim', MUTED), ('titulo', INFO)):
            self.consola.tag_configure(tag, foreground=color)
        self.consola.tag_configure('titulo', font=('Consolas', 10, 'bold'))

    # ── idioma ────────────────────────────────────────────────────────────
    def cambiar_idioma(self, cod):
        if cod == textos.idioma() or cod not in textos.IDIOMAS:
            return
        textos.poner_idioma(cod)
        self.title(t('app'))
        for clave, (w, valor) in list(self._tr.items()):
            try:
                w.configure(text=str(valor))
            except tk.TclError:          # widget que ya no existe
                del self._tr[clave]
        self._repintar_consola()
        self._pintar_banderas(cod)
        if self.cal is not None and self.cal.winfo_exists():
            self.cal.destroy()
        self._guardar_ajustes()

    # ── comportamiento ────────────────────────────────────────────────────
    def _actualizar_fuente(self):
        if not hasattr(self, 'panel_bd'):
            return
        if self.v_fuente.get() == 'bd':
            self.panel_carpeta.pack_forget()
            self.panel_bd.pack(fill='x')
        else:
            self.panel_bd.pack_forget()
            self.panel_carpeta.pack(fill='x')
        self._estado_botones()

    def _alternar_detalles(self):
        self._detalles_visibles = not self._detalles_visibles
        if self._detalles_visibles:
            self.detalles.pack(fill='x', pady=(self.px(4), 0))
            self.T(self.lbl_detalles, Tx('detalles_abiertos'))
        else:
            self.detalles.pack_forget()
            self.T(self.lbl_detalles, Tx('detalles_cerrados'))

    def _base_elegida(self):
        i = self.combo.current()
        if 0 <= i < len(self.bases):
            b = self.bases[i]
            self.v_base.set(b.base)
            self.v_host.set(b.host)
            self.v_puerto.set(str(b.puerto))
            self.v_usuario.set(b.usuario)
            self.v_clave.set(b.clave)
        self.T(self.lbl_bd, Tx('pulsa_probar'), fg=MUTED)
        self.T(self.lbl_conteo, '')

    def bd_actual(self):
        i = self.combo.current()
        etiqueta = self.bases[i].etiqueta if 0 <= i < len(self.bases) else 'manual'
        base = self.v_base.get().strip()
        if not base:
            raise ValueError(Tx('err_elige_bd'))
        try:
            puerto = int(self.v_puerto.get().strip())
        except ValueError:
            raise ValueError(Tx('err_puerto'))
        return pt4_db.BaseDatos(etiqueta=etiqueta, nombre=self.v_bd.get() or base, base=base,
                                host=self.v_host.get().strip() or 'localhost', puerto=puerto,
                                usuario=self.v_usuario.get().strip() or 'postgres',
                                clave=self.v_clave.get())

    def rango(self):
        """(desde, hasta_exclusivo) como datetime; None si no aplica."""
        modo = self.v_modo.get()
        d0 = d1 = None
        if modo in ('despues', 'entre'):
            try:
                d0 = parse_fecha(self.v_desde.get())
            except ValueError:
                raise ValueError(Tx('err_desde'))
        if modo in ('antes', 'entre'):
            try:
                d1 = parse_fecha(self.v_hasta.get())
            except ValueError:
                raise ValueError(Tx('err_hasta'))
        if d0 and d1 and d0 > d1:
            raise ValueError(Tx('err_orden'))
        return (datetime.combine(d0, datetime.min.time()) if d0 else None,
                datetime.combine(d1 + timedelta(days=1), datetime.min.time()) if d1 else None)

    def _actualizar_fechas(self):
        if not hasattr(self, 'ent_fecha'):
            return
        modo = self.v_modo.get()
        ocupado = self._ocupado()
        for clave, (e, b) in self.ent_fecha.items():
            activo = (clave == 'desde' and modo in ('despues', 'entre')) or \
                     (clave == 'hasta' and modo in ('antes', 'entre'))
            estado = 'normal' if activo and not ocupado else 'disabled'
            e.configure(state=estado)
            b.configure(state=estado)
        try:
            d0, d1 = self.rango()
        except ValueError as ex:
            self.T(self.lbl_fechas, texto_error(ex), fg=WARN)
            return
        nota = Tx('f_nota')
        if modo == 'todas':
            valor = Tx('f_todas')
        elif modo == 'despues':
            valor = Unir(Tx('f_despues', d0=d0), nota)
        elif modo == 'antes':
            valor = Unir(Tx('f_antes', d1=d1 - timedelta(days=1)), nota)
        else:
            valor = Unir(Tx('f_entre', d0=d0, d1=d1 - timedelta(days=1)), nota)
        self._tx_fechas = valor
        self.T(self.lbl_fechas, valor, fg=MUTED)
        self.T(self.lbl_conteo, '')

    def _atajo(self, clave):
        hoy = date.today()
        return {'hoy': (hoy, hoy),
                'ayer': (hoy - timedelta(1), hoy - timedelta(1)),
                'ult7': (hoy - timedelta(6), hoy),
                'ult30': (hoy - timedelta(29), hoy),
                'este_mes': (hoy.replace(day=1), hoy),
                'este_anio': (hoy.replace(month=1, day=1), hoy)}[clave]

    def _poner_rango(self, d0, d1):
        self.v_desde.set(fmt_fecha(d0))
        self.v_hasta.set(fmt_fecha(d1))
        self.v_modo.set('entre')

    def _abrir_calendario(self, var, ancla):
        if self.cal is not None and self.cal.winfo_exists():
            self.cal.destroy()
        try:
            inicial = parse_fecha(var.get())
        except ValueError:
            inicial = None
        self.cal = Calendario(self, ancla, inicial, lambda d: var.set(fmt_fecha(d)))

    def _elegir_carpeta(self, var, titulo):
        actual = var.get().strip()
        r = filedialog.askdirectory(parent=self, title=str(titulo),
                                    initialdir=actual if os.path.isdir(actual) else BASE)
        if r:
            var.set(os.path.normpath(r))

    def abrir_salida(self):
        d = self.v_salida.get().strip()
        if os.path.isdir(d):
            os.startfile(d)
        else:
            self.escribir(Tx('salida_no_existe'), 'aviso')

    def _ocupado(self):
        return self.hilo is not None and self.hilo.is_alive()

    def _estado_botones(self):
        ocupado = self._ocupado()
        for w in self._controles:
            try:
                w.configure(state='disabled' if ocupado else ('readonly' if w is self.combo else 'normal'))
            except tk.TclError:
                pass
        if not ocupado and self.v_fuente.get() != 'bd':
            self.btn_contar.configure(state='disabled')
        self.btn_convertir.configure(state='disabled' if ocupado else 'normal')
        self.btn_cancelar.configure(state='normal' if ocupado else 'disabled')
        self._actualizar_fechas()

    # ── consola ───────────────────────────────────────────────────────────
    def escribir(self, valor, nivel='info'):
        """Añade una línea a la consola. valor puede ser Tx (se traduce si cambia el idioma) o str."""
        linea = (datetime.now().strftime('%H:%M:%S'), nivel, valor)
        self._lineas.append(linea)
        self.consola.configure(state='normal')
        self._insertar(linea)
        self.consola.see('end')
        self.consola.configure(state='disabled')

    def _insertar(self, linea):
        hora, nivel, valor = linea
        self.consola.insert('end', hora + '  ', 'ts')
        icono = {'ok': '✔ ', 'aviso': '⚠ ', 'error': '✖ '}.get(nivel, '')
        self.consola.insert('end', icono + str(valor) + '\n', nivel)

    def _repintar_consola(self):
        abajo = self.consola.yview()[1] >= 0.999
        arriba = self.consola.yview()[0]
        self.consola.configure(state='normal')
        self.consola.delete('1.0', 'end')
        for linea in self._lineas:
            self._insertar(linea)
        self.consola.configure(state='disabled')
        if abajo:
            self.consola.see('end')
        else:
            self.consola.yview_moveto(arriba)

    def limpiar_consola(self):
        self._lineas.clear()
        self.consola.configure(state='normal')
        self.consola.delete('1.0', 'end')
        self.consola.configure(state='disabled')

    def copiar_consola(self):
        self.clipboard_clear()
        self.clipboard_append(self.consola.get('1.0', 'end').strip())
        self.T(self.lbl_estado, Tx('consola_copiada'))

    def _bienvenida(self):
        self.escribir(Tx('bienvenida', app=Tx('app')), 'titulo')
        cfg = pt4_db.localizar_cfg()
        if cfg:
            self.escribir(Tx('cfg_pt4', ruta=str(cfg)), 'dim')
            self.escribir(Tx('bases_cfg', n=len(self.bases)), 'dim')
        else:
            self.escribir(Tx('sin_cfg'), 'aviso')
        self.escribir(Tx('solo_lectura'), 'dim')

    # ── hilos de trabajo ──────────────────────────────────────────────────
    # Los hilos solo mandan Tx a la cola; el texto se escribe en el hilo de la ventana.
    def probar_conexion(self):
        try:
            bd = self.bd_actual()
        except ValueError as e:
            self.T(self.lbl_bd, texto_error(e), fg=WARN)
            return
        self.T(self.lbl_bd, Tx('conectando'), fg=MUTED)
        self.btn_probar.configure(state='disabled')

        def trabajo():
            try:
                conn = pt4_db.conectar(bd)
                try:
                    inf = pt4_db.info(conn)
                finally:
                    conn.close()
                self.q.put(('conexion', bd, inf, None))
            except Exception as e:
                self.q.put(('conexion', bd, None, texto_error(e)))
        threading.Thread(target=trabajo, daemon=True).start()

    def contar_manos(self):
        try:
            bd = self.bd_actual()
            d0, d1 = self.rango()
        except ValueError as e:
            self.T(self.lbl_conteo, texto_error(e), fg=WARN)
            return
        self.T(self.lbl_conteo, Tx('contando'), fg=MUTED)
        self.btn_contar.configure(state='disabled')

        def trabajo():
            try:
                conn = pt4_db.conectar(bd)
                try:
                    n, nt = pt4_db.contar(conn, d0, d1)
                finally:
                    conn.close()
                self.q.put(('conteo', n, nt, None))
            except Exception as e:
                self.q.put(('conteo', None, None, texto_error(e)))
        threading.Thread(target=trabajo, daemon=True).start()

    def convertir(self):
        try:
            d0, d1 = self.rango()
            salida = self.v_salida.get().strip()
            if not salida:
                raise ValueError(Tx('err_salida'))
            p = {'fuente': self.v_fuente.get(), 'desde': d0, 'hasta': d1,
                 'salida': os.path.normpath(salida)}
            if p['fuente'] == 'bd':
                p['bd'] = self.bd_actual()
            else:
                carpeta = self.v_carpeta.get().strip()
                p['carpeta'] = os.path.normpath(carpeta) if carpeta else ''
                if not carpeta or not os.path.isdir(p['carpeta']):
                    raise ValueError(Tx('err_carpeta'))
        except ValueError as e:
            messagebox.showwarning(t('app'), str(texto_error(e)), parent=self)
            return
        existentes = 0
        if os.path.isdir(p['salida']):
            existentes = sum(1 for f in os.listdir(p['salida']) if f.lower().endswith('.xml'))
        if existentes and not messagebox.askyesno(t('app'), t('confirmar_salida', n=existentes), parent=self):
            return
        self._guardar_ajustes()
        self.cancelar.clear()
        self.barra['value'] = 0
        self.t_inicio = time.time()
        self.escribir('─' * 46, 'ts')
        if p['fuente'] == 'bd':
            origen = Tx('origen_bd', base=p['bd'].base)
        else:
            origen = Tx('origen_carpeta', ruta=p['carpeta'])
        self.escribir(Tx('iniciada', origen=origen), 'titulo')
        self.escribir(self._tx_fechas, 'dim')
        self.T(self.lbl_estado, Tx('preparando'), fg=FG)
        self._fuente_run = p['fuente']
        self.hilo = threading.Thread(target=self._trabajo, args=(p,), daemon=True)
        self.hilo.start()
        self._estado_botones()

    def _trabajo(self, p):
        log = lambda m, n='info': self.q.put(('log', m, n))   # noqa: E731
        prog = lambda f, h, t: self.q.put(('prog', f, h, t))  # noqa: E731
        resultado = 'error'
        try:
            os.makedirs(p['salida'], exist_ok=True)
            if p['fuente'] == 'bd':
                bd = p['bd']
                log(Tx('conectando_a', base=bd.base, host=bd.host, puerto=str(bd.puerto)))
                conn = pt4_db.conectar(bd)
                try:
                    n, nt = pt4_db.contar(conn, p['desde'], p['hasta'])
                    log(Tx('seleccionadas', manos=Tx('n_manos', n=n), torneos=Tx('n_torneos', n=nt)))
                    if not n:
                        log(Tx('sin_manos_rango'), 'aviso')
                        resultado = 'vacio'
                        return
                    sm = pt4_db.resumenes(conn, p['desde'], p['hasta'])
                    log(Tx('resultados', n=sum(len(v) for v in sm.values())))
                    st = conv.convertir(pt4_db.manos(conn, p['desde'], p['hasta']), sm, p['salida'],
                                        p['desde'], p['hasta'], total=n, log=log, progreso=prog,
                                        cancelar=self.cancelar)
                finally:
                    conn.close()
            else:
                hand_files, summary_files = conv.listar_entrada([p['carpeta']])
                log(Tx('ficheros', manos=Tx('n_ficheros_manos', n=len(hand_files)),
                       resumenes=Tx('n_resumenes', n=len(summary_files))))
                if not hand_files:
                    log(Tx('carpeta_sin_manos'), 'aviso')
                    resultado = 'vacio'
                    return
                sm = conv.resumenes_de_ficheros(summary_files)
                st = conv.convertir(conv.manos_de_ficheros(hand_files, prog, self.cancelar), sm,
                                    p['salida'], p['desde'], p['hasta'], log=log, progreso=prog,
                                    cancelar=self.cancelar)
            if st['fuera_de_fechas']:
                log(Tx('fuera_rango', n=st['fuera_de_fechas']), 'dim')
            if st['manos']:
                log(Tx('resumen', manos=Tx('n_convertidas', n=st['manos']),
                       archivos=Tx('n_xml', n=st['archivos']), torneos=Tx('n_torneos', n=st['torneos']),
                       tiempo=duracion(st['segundos'])), 'ok')
                log(Tx('salida_ruta', ruta=p['salida']), 'dim')
                log(Tx('siguiente'), 'dim')
                resultado = 'ok'
            else:
                log(Tx('ninguna'), 'aviso')
                resultado = 'vacio'
        except conv.Cancelado:
            log(Tx('cancelada'), 'aviso')
            resultado = 'cancelado'
        except pt4_db.ErrorConexion as e:
            log(e.tx(), 'error')
        except Exception as e:
            log(Tx('inesperado', error=f'{type(e).__name__}: {e}'), 'error')
            for linea in traceback.format_exc().rstrip().splitlines()[-8:]:
                log('   ' + linea, 'dim')
        finally:
            self.q.put(('fin', resultado))

    def pedir_cancelar(self):
        self.cancelar.set()
        self.btn_cancelar.configure(state='disabled')
        self.T(self.lbl_estado, Tx('cancelando'), fg=WARN)

    def procesar_cola(self):
        try:
            while True:
                msg = self.q.get_nowait()
                tipo = msg[0]
                if tipo == 'log':
                    self.escribir(msg[1], msg[2])
                elif tipo == 'prog':
                    self._progreso(*msg[1:])
                elif tipo == 'conexion':
                    _, bd, inf, err = msg
                    self.btn_probar.configure(state='disabled' if self._ocupado() else 'normal')
                    if err:
                        self.T(self.lbl_bd, Unir('✖  ', err), fg=DANGER)
                        self.escribir(err, 'error')
                    else:
                        manos = Tx('n_manos_ipoker', n=inf['manos'])
                        con_fechas = inf['desde'] is not None
                        rango_lbl = Tx('rango_lbl', d0=inf['desde'], d1=inf['hasta']) if con_fechas else ''
                        rango_txt = Tx('rango_txt', d0=inf['desde'], d1=inf['hasta']) if con_fechas else ''
                        self.T(self.lbl_bd, Tx('conectado', manos=manos, rango=rango_lbl), fg=ACCENT)
                        self.escribir(Tx('conexion_ok', base=bd.base, manos=manos, rango=rango_txt), 'ok')
                elif tipo == 'conteo':
                    _, n, nt, err = msg
                    self.btn_contar.configure(
                        state='normal' if not self._ocupado() and self.v_fuente.get() == 'bd' else 'disabled')
                    if err:
                        self.T(self.lbl_conteo, Tx('conteo_error'), fg=DANGER)
                        self.escribir(err, 'error')
                    else:
                        self.T(self.lbl_conteo, Tx('conteo', manos=Tx('n_manos', n=n),
                                                   torneos=Tx('n_torneos', n=nt)), fg=FG)
                elif tipo == 'fin':
                    self._fin(msg[1])
        except queue.Empty:
            pass
        self.after(80, self.procesar_cola)

    def _progreso(self, fase, hecho, total):
        if fase == 'leer':
            clave = 'leyendo_archivos' if self._fuente_run == 'carpeta' else 'leyendo_manos'
            self.barra['value'] = 50 * hecho / total if total else 0
            self.T(self.lbl_estado, Tx(clave, hecho=hecho, total=total), fg=FG)
        else:
            self.barra['value'] = 50 + (50 * hecho / total if total else 50)
            self.T(self.lbl_estado, Tx('convirtiendo', hecho=hecho, total=total), fg=FG)

    def _fin(self, resultado):
        self.hilo = None
        finales = {'ok': (Tx('fin_ok', tiempo=duracion(time.time() - self.t_inicio)), ACCENT),
                   'vacio': (Tx('fin_vacio'), WARN),
                   'cancelado': (Tx('fin_cancelado'), WARN),
                   'error': (Tx('fin_error'), DANGER)}
        valor, color = finales.get(resultado, (Tx('listo'), MUTED))
        if resultado == 'ok':
            self.barra['value'] = 100
        self.T(self.lbl_estado, valor, fg=color)
        self._estado_botones()

    # ── ajustes ───────────────────────────────────────────────────────────
    def _leer_ajustes(self):
        try:
            with open(AJUSTES, encoding='utf-8') as fh:
                a = json.load(fh)
            return a if isinstance(a, dict) else {}
        except (OSError, ValueError):
            return {}

    def _cargar_ajustes(self):
        a = self._ajustes
        etiquetas = [b.etiqueta for b in self.bases]
        i = etiquetas.index(a['bd']) if a.get('bd') in etiquetas else (0 if self.bases else -1)
        if i >= 0:
            self.combo.current(i)
            self._base_elegida()
        else:
            self._alternar_detalles()
            self.T(self.lbl_bd, Tx('escribe_conexion'), fg=MUTED)
        if i >= 0 and a.get('bd') == etiquetas[i]:
            for clave, var in (('host', self.v_host), ('puerto', self.v_puerto), ('usuario', self.v_usuario)):
                if a.get(clave):
                    var.set(a[clave])
        for clave, var in (('fuente', self.v_fuente), ('carpeta', self.v_carpeta), ('modo', self.v_modo),
                           ('desde', self.v_desde), ('hasta', self.v_hasta), ('salida', self.v_salida)):
            if a.get(clave):
                var.set(a[clave])

    def _guardar_ajustes(self):
        i = self.combo.current()
        a = {'idioma': textos.idioma(),
             'fuente': self.v_fuente.get(), 'bd': self.bases[i].etiqueta if 0 <= i < len(self.bases) else '',
             'host': self.v_host.get(), 'puerto': self.v_puerto.get(), 'usuario': self.v_usuario.get(),
             'carpeta': self.v_carpeta.get(), 'modo': self.v_modo.get(), 'desde': self.v_desde.get(),
             'hasta': self.v_hasta.get(), 'salida': self.v_salida.get()}
        # la contrasena NO se guarda: sale de PokerTracker.cfg o se escribe cada vez
        try:
            os.makedirs(os.path.dirname(AJUSTES), exist_ok=True)
            with open(AJUSTES, 'w', encoding='utf-8') as fh:
                json.dump(a, fh, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def cerrar(self):
        if self._ocupado():
            if not messagebox.askyesno(t('app'), t('salir_en_marcha'), parent=self):
                return
            self.cancelar.set()
            self._esperar_y_cerrar()
            return
        self._guardar_ajustes()
        self.destroy()

    def _esperar_y_cerrar(self):
        if self._ocupado():
            self.after(150, self._esperar_y_cerrar)
        else:
            self._guardar_ajustes()
            self.destroy()


def _dpi():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def main():
    _dpi()
    try:
        App().mainloop()
    except Exception:
        # con pythonw no hay consola: el error se ensena en una ventana
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror(t('app'), t('error_arrancar') + '\n\n' + traceback.format_exc()[-1500:])
        r.destroy()


if __name__ == '__main__':
    main()
