# -*- coding: utf-8 -*-
"""
Genera index.html a partir de TEXTOS.md (contenido) y este archivo (estructura:
imagen, cámara, capas y pines de cada paso).

    python tools/build_index.py

Fotos: se colocan en img/fotos/<id-de-sección>/<orden>_<pie de foto>.jpg
(ver img/fotos/LEEME.md, generado automáticamente). Si no hay fotos para una
sección, se muestra un marcador con la ruta esperada.

Si TEXTOS.md tiene un error, el script se detiene con un mensaje y NO toca
index.html.
"""
import json, math, os, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textos import Textos, TextosError, fmt, attr
import sankey, donut

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOTOS_DIR = os.path.join(ROOT, "img", "fotos")

def rd(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()

def _mensaje_amable(tipo, valor, tb):
    if issubclass(tipo, TextosError):
        sys.stderr.write("\nERROR EN LOS TEXTOS: %s\n(index.html no se modificó.)\n\n" % valor)
    else:
        sys.__excepthook__(tipo, valor, tb)
sys.excepthook = _mensaje_amable

try:
    _datos_insp = os.path.join(ROOT, "data", "inspecciones.json")
    _insp = json.load(open(_datos_insp, encoding="utf-8"))["total"] if os.path.exists(_datos_insp) else 92
    T = Textos(os.path.join(ROOT, "TEXTOS.md"), {"inspecciones": _insp})
except FileNotFoundError:
    sys.exit("ERROR: no se encuentra TEXTOS.md")

SECCIONES_FOTOS = []   # (id, carpeta esperada) para el LEEME

# ─── helpers de marcado ────────────────────────────────────────────────────
def frame(name):
    return '<img class="frame" data-frame="%s" src="img/mapa/%s.webp" alt="" loading="lazy" decoding="async">' % (name, name)

def ov(id_, tint="", src=None):
    return '<img class="ov %s" data-ov="%s" src="img/mapa/ov-%s.webp" alt="" loading="lazy" decoding="async">' % (tint, id_, src or id_)

def pin(id_, x, y, label, sub="", side=""):
    return ('<div class="pin %s" data-id="%s" style="--px:%s;--py:%s"><i></i><span class="lbl">%s<small>%s</small></span></div>'
            % (side, id_, x, y, label, sub))

def mlabel(id_, x, y, text):
    return '<div class="maplabel" data-id="%s" style="--px:%s;--py:%s"><span>%s</span></div>' % (id_, x, y, text)

# ─── fotos: una carpeta por sección, nombre = "<orden>_<pie de foto>.ext" ──
def fotos_de(id_):
    d = os.path.join(FOTOS_DIR, id_)
    SECCIONES_FOTOS.append(id_)
    if not os.path.isdir(d):
        return []
    out = []
    for fn in os.listdir(d):
        m = re.match(r'^(\d+(?:\.\d+)?)_\s*(.+)\.(jpe?g|png|webp)$', fn, re.I)
        if not m:
            continue
        orden, cap = float(m.group(1)), m.group(2)
        # nombres con doble numeración ("50_1.3_Texto"): vale el segundo número y el pie no lleva ninguno
        while True:
            inner = re.match(r'^(\d+(?:\.\d+)?)_\s*(.+)$', cap)
            if not inner:
                break
            orden, cap = float(inner.group(1)), inner.group(2)
        out.append((orden, "img/fotos/%s/%s" % (id_, fn), cap.strip()))
    out.sort(key=lambda r: (r[0], r[2]))
    return [(src, cap) for _, src, cap in out]

def slide(src, cap, contain=False):
    src = urllib.parse.quote(src, safe="/")
    a = ' data-src="%s" data-cap="%s"' % (src, attr(cap))
    if contain:
        a += " data-contain"
    return "<figure class=\"bu-slide\"%s></figure>" % a

def carousel(id_=None, extra=None, etiqueta="Fotos del proyecto"):
    """Arma un carrusel. `id_` toma las fotos de img/fotos/<id_>/ (si hay).
    `extra` agrega imágenes fijas del propio sitio: [(src, pie, contain?), ...]."""
    slides = [slide(src, cap) for src, cap in (fotos_de(id_) if id_ else [])]
    for e in (extra or []):
        src, cap = e[0], e[1]
        contain = e[2] if len(e) > 2 else False
        slides.append(slide(src, cap, contain))
    if not slides:
        slides = ['<figure class="bu-slide bu-pend" data-pend="img/fotos/%s/1_&lt;pie de foto&gt;.jpg"></figure>' % id_]
    return ('<div class="burbuja" data-carousel aria-label="%s">'
            '<div class="bu-track">%s</div><div class="bu-dots"></div>'
            '<button class="bu-btn bu-prev" type="button" aria-label="Anterior">‹</button>'
            '<button class="bu-btn bu-next" type="button" aria-label="Siguiente">›</button></div>'
            % (etiqueta, "".join(slides)))

ESTADOS = {"terminado": "Terminado", "obra": "En obra", "licitacion": "En licitación", "curso": "En marcha", "planeacion": "En planeación"}

# ─── datos abiertos (datos.html) ───────────────────────────────────────────
# frentes en el orden de la página; "general" va primero y no tiene capítulo propio
EJES_DATOS = ["general", "calidad", "inundaciones", "ecosistemas", "espacio-publico"]
# la tarjeta de introducción de cada frente lleva el enlace a sus datos (si ya hay archivos)
CARD_EJE = {"calidad-0": "calidad", "inundaciones-0": "inundaciones", "ecosistemas-0": "ecosistemas", "ecosistemas-4": "espacio-publico"}

def archivos_datos():
    """Líneas archivo1:, archivo2:… de ## datos -> [(eje, nombre, qué contiene, formato, href)]."""
    sec = T.sec("datos")
    claves = sorted((k for k in sec if re.match(r"^archivo\d+$", k)), key=lambda k: int(k[7:]))
    out = []
    for k in claves:
        partes = [x.strip() for x in sec[k].split("|")]
        if len(partes) != 5 or not all(partes):
            raise TextosError('En "## datos", "%s:" debe ser "nombre | qué contiene | formato | archivo o enlace | frente".' % k)
        nombre, desc, formato, href, eje = partes
        if eje not in EJES_DATOS:
            raise TextosError('En "## datos", "%s:" tiene el frente "%s"; usa uno de estos: %s.' % (k, eje, ", ".join(EJES_DATOS)))
        if not re.match(r"^https?://", href) and not os.path.exists(os.path.join(ROOT, href)):
            raise TextosError('En "## datos", "%s:" apunta a "%s", pero ese archivo no está en el repositorio.' % (k, href))
        out.append((eje, nombre, desc, formato, href))
    return out

DATOS = archivos_datos()

def enlace_datos(eje):
    if not any(d[0] == eje for d in DATOS):
        return ""
    return '<a class="dt-link" href="datos.html#datos-%s">%s →</a>' % (eje, T.t("datos", "enlace_eje"))

def card(id_):
    h = '<div class="card"><div class="tag">%s</div>' % T.t(id_, "etiqueta")
    est = T.raw(id_, "estado", requerido=False)
    if est:
        partes = [x.strip() for x in est.split("|", 1)]
        if len(partes) != 2 or partes[0] not in ESTADOS:
            raise TextosError('En "## %s", "estado:" debe ser "tipo | texto" con tipo = %s.' % (id_, ", ".join(ESTADOS)))
        h += '<div class="estado e-%s"><i></i><b>%s</b><span>· %s</span></div>' % (partes[0], ESTADOS[partes[0]], fmt(partes[1]))
    h += '<h3>%s</h3>' % T.t(id_, "titulo")
    for campo in ("texto", "texto2", "texto3"):
        v = T.t(id_, campo, requerido=(campo == "texto"))
        if v:
            h += "<p>%s</p>" % v
    cifra = T.raw(id_, "cifra", requerido=False)
    if cifra:
        partes = [x.strip() for x in cifra.split("|", 1)]
        if len(partes) != 2:
            raise TextosError('En "## %s", el campo "cifra:" debe ser "número | explicación".' % id_)
        h += '<div class="kf"><b>%s</b><span>%s</span></div>' % (fmt(partes[0]), fmt(partes[1]))
    av = T.raw(id_, "avance", requerido=False)
    if av:
        n = [x.strip() for x in av.split("|")]
        if len(n) != 4:
            raise TextosError('En "## %s", "avance:" debe ser "terminado | en obra | en planeación | unidad".' % id_)
        h += ('<div class="avance"><div class="av-bar"><i class="a1" style="flex:%s"></i><i class="a2" style="flex:%s"></i><i class="a3" style="flex:%s"></i></div>'
              '<div class="av-leg"><span class="a1">%s %s terminado</span><span class="a2">%s %s en obra</span><span class="a3">%s %s en planeación</span></div></div>'
              % (n[0], n[1], n[2], n[0], n[3], n[1], n[3], n[2], n[3]))
    chips = T.lista(id_, "chips", requerido=False)
    if chips:
        h += '<ul class="facts">%s</ul>' % "".join("<li>%s</li>" % fmt(c) for c in chips)
    fuente = T.t(id_, "fuente", requerido=False)
    if fuente:
        h += '<div class="fuente">%s</div>' % fuente
    if id_ in CARD_EJE:
        h += enlace_datos(CARD_EJE[id_])
    return h + "</div>"

def step(cam, frame_, card_html, bub="", **kw):
    at = ' data-frame="%s" data-cam="%s"' % (frame_, cam)
    for k, v in kw.items():
        at += ' data-%s="%s"' % (k, v)
    return '<article class="step"%s>%s%s</article>' % (at, card_html, bub)

def banner_html(texto, num=None):
    """'Un río más limpio | Calidad del agua' -> lema grande + frente chico (con el número del lema)."""
    if "|" not in texto:
        return '<div class="banner">%s</div>' % texto
    a, b = [x.strip() for x in texto.split("|", 1)]
    n = '<b class="bn">%s</b>' % num if num else ""
    return '<div class="banner dos">%s<span class="bt"><strong>%s</strong><small>%s</small></span></div>' % (n, a, b)

def cap(id_, tema, banner, canvas_inner, steps, extra_stage="", num=None):
    return ('<section class="cap tema-%s" id="%s" data-tema="%s" data-nav="light">'
            '<div class="cap-stage"><div class="canvas">%s</div>%s%s</div>'
            '<div class="cap-steps">%s</div></section>' % (tema, id_, tema, canvas_inner, extra_stage, banner_html(banner, num), "".join(steps)))

# ═══════════════════════════════════════════════════════════════════════════
#  COORDENADAS (marco 16:9 de los renders; comparten cámara: int / base / acc)
# ═══════════════════════════════════════════════════════════════════════════
INT = dict(bojay=(0.585, 0.165), trescult=(0.575, 0.352), rosas=(0.455, 0.527),
           sanlorenzo=(0.537, 0.693), chamizal=(0.391, 0.934))
# marco "col" (vista amplia con colectores y PTAR Atotonilco) — cámara distinta
COL = dict(atot=(0.615, 0.815), cfe=(0.881, 0.455), colec=(0.53, 0.52), endho=(0.55, 0.12))

def sitio_pins():
    pops = dict(bojay="3 mil hab.", trescult="4 mil hab.", rosas="24 mil hab.", sanlorenzo="20 mil hab.", chamizal="10 mil hab.")
    names = dict(bojay="Bojay", trescult="Tres Culturas", rosas="Río Rosas", sanlorenzo="San Lorenzo", chamizal="Chamizal")
    sides = dict(bojay="l", trescult="r", rosas="l", sanlorenzo="r", chamizal="r")
    return "".join(pin(k, INT[k][0], INT[k][1], names[k], pops[k], sides[k]) for k in INT)

# ═══════════════════════════════════════════════════════════════════════════
#  EL PROYECTO (tres hexágonos que se tocan en una esquina: el río)
# ═══════════════════════════════════════════════════════════════════════════
def hexes_svg():
    R = 112.0
    W = R * 0.8660254
    V = (260.0, 250.0)
    cen = dict(rosa=(V[0], V[1] - R), naranja=(V[0] + W, V[1] + R / 2), verde=(V[0] - W, V[1] + R / 2))

    def poly(c):
        x, y = c
        pts = [(x, y - R), (x + W, y - R / 2), (x + W, y + R / 2), (x, y + R), (x - W, y + R / 2), (x - W, y - R / 2)]
        return " ".join("%.1f,%.1f" % p for p in pts)

    ico = dict(
        rosa='<path class="ico" d="M0 -30 C10 -15 16 -8 16 0 A16 16 0 0 1 -16 0 C-16 -8 -10 -15 0 -30 Z"/>',
        naranja='<path class="ico" d="M-20 -6 q5 -7 10 0 t10 0 t10 0 t10 0 M-20 6 q5 -7 10 0 t10 0 t10 0 t10 0"/>',
        verde='<path class="ico" d="M-16 12 C-18 -12 2 -26 18 -22 C22 -4 10 14 -16 12 Z M-16 12 L4 -8"/>',
    )
    def tile(k):
        partes = T.lista("hexagonos", k)
        x, y = cen[k]
        t = '<g class="h h-%s"><polygon points="%s"/>' % (k, poly(cen[k]))
        t += '<g transform="translate(%.1f,%.1f)">%s</g>' % (x, y - 44, ico[k])
        for j, linea in enumerate(partes[:3]):
            t += '<text class="lab" x="%.1f" y="%.1f">%s</text>' % (x, y + 14 + 17 * j, fmt(linea))
        return t + "</g>"

    centro = T.lista("hexagonos", "centro", esperado=2)
    svg = '<svg viewBox="0 12 520 428" role="img" aria-label="Calidad del agua, inundaciones y ecosistemas se tocan en un mismo punto: el río Tula">'
    svg += tile("rosa") + tile("naranja") + tile("verde")
    svg += ('<g class="nodo"><circle class="anillo" cx="%.1f" cy="%.1f" r="34"/><circle class="disco" cx="%.1f" cy="%.1f" r="34"/>'
            '<text x="%.1f" y="%.1f">%s</text><text x="%.1f" y="%.1f">%s</text></g>'
            % (V[0], V[1], V[0], V[1], V[0], V[1] - 2, fmt(centro[0]), V[0], V[1] + 15, fmt(centro[1])))
    return svg + "</svg>"

HEXES = '<div class="hexes" data-focus="all">%s</div>' % hexes_svg()

# ═══════════════════════════════════════════════════════════════════════════
#  EL PROYECTO: UN SOLO ESCENARIO CONTINUO (hexágonos + los cuatro frentes)
#  El mapa y el banner (número + lema) permanecen; solo cambian la imagen, el número
#  y la tarjeta de abajo. Los ids de pines/capas de Inundaciones llevan prefijo "in-".
# ═══════════════════════════════════════════════════════════════════════════
RAIL_COLORES = {"limpio": "#c07a72", "seguro": "#c9661f", "vivo": "#6f6b19", "todos": "#9a7421"}

def card_proyecto0():
    """Primera tarjeta de proyecto.html: los cuatro mensajes como botones numerados."""
    h = card("proyecto-0")
    lemas = "".join('<a class="p0-l" href="#lema-%s" style="--c:%s"><b>%d</b><span>%s</span></a>'
                    % (k, RAIL_COLORES[k], n + 1, T.t("lema-" + k, "titulo")) for n, k in enumerate(("limpio", "seguro", "vivo", "todos")))
    return h[:-6] + '<div class="p0-lemas">%s</div></div>' % lemas

def ancla(k, idv):
    """Ancla invisible al inicio de cada frente (guía lateral e índice)."""
    return '<div class="s-lema" id="lema-%s" aria-hidden="true"><i id="%s"></i></div>' % (k, idv)

def ban(num, clave):
    a, b = [x.strip() for x in T.raw(clave, "banner").split("|", 1)]
    return "%s|%s|%s" % (num, a, b)

canvas_unico = (frame("int") + frame("col") + frame("base") + frame("acc")
    # inundaciones
    + ov("in-sanlorenzo", "tint-naranja", "sanlorenzo") + ov("in-chamizal", "tint-naranja", "chamizal")
    + ov("in-trescult", "tint-naranja", "trescult") + ov("in-rosas", "tint-naranja", "rosas")
    + '<img class="ov tint-naranja-x2" data-ov="tramo" src="img/mapa/ov-rio.webp" alt="" loading="lazy" decoding="async" style="clip-path: inset(30% 30% 24% 40%)">'
    # ecosistemas y espacio público
    + ov("rio") + ov("bojay", "tint-verde") + ov("trescult", "tint-verde") + ov("rosas", "tint-verde") + ov("sanlorenzo", "tint-verde") + ov("chamizal", "tint-verde")
    # pines: calidad
    + pin("atot", *COL["atot"], label="PTAR Atotonilco", sub="", side="")
    + pin("cvig", *COL["atot"], label="Centro de Vigilancia del Agua", sub="", side="")
    + pin("colec", *COL["colec"], label="Colectores del río Tula", sub="", side="r")
    + pin("cfe", *COL["cfe"], label="PTAR de la CFE", sub="", side="l")
    + pin("boya", *COL["endho"], label="Boya · presa Endhó", sub="", side="")
    # pines: inundaciones
    + pin("in-sanlorenzo", *INT["sanlorenzo"], label="San Lorenzo", side="r")
    + pin("in-chamizal", *INT["chamizal"], label="El Chamizal", side="r")
    + pin("in-trescult", *INT["trescult"], label="Tres Culturas", side="r")
    + pin("in-rosas", *INT["rosas"], label="Río Rosas", side="l")
    # pines y rótulos: ecosistemas y espacio público
    + sitio_pins()
    + mlabel("endho", 0.63, 0.115, "Presa Endhó")
    + mlabel("anp", 0.34, 0.22, "Nueva Área Natural<br>Protegida")
    + mlabel("parque", 0.62, 0.465, "Parque Nacional y<br>Atlantes de Tula"))

pasos = [
    step(".5,.5,1", "int", card_proyecto0(), wash=".93", tema="rosa", ban="|" + T.raw("proyecto", "banner") + "|"),
    ancla("limpio", "calidad"),
    step(".55,.5,1.05", "col", card("calidad-0"), pins="", tema="rosa", ban=ban(1, "calidad")),
    step(".615,.79,2.3", "col", card("calidad-1"), carousel("calidad-1"), pins="atot", tema="rosa", ban=ban(1, "calidad")),
    step(".64,.47,1.35", "col", card("calidad-3"), carousel("calidad-3"), pins="colec cfe", tema="rosa", ban=ban(1, "calidad")),
    step(".55,.47,1.25", "col", card("calidad-2"), carousel("calidad-2"), pins="", tema="rosa", ban=ban(1, "calidad")),
    step(".55,.46,1.05", "col", card("calidad-4"), carousel("calidad-4"), pins="boya cvig", tema="rosa", ban=ban(1, "calidad")),
    ancla("seguro", "inundaciones"),
    step(".5,.55,1.05", "int", card("inundaciones-0"), tema="naranja", ban=ban(2, "inundaciones")),
    step(".46,.81,1.9", "int", card("inundaciones-1"), carousel("inundaciones-1"), ov="in-sanlorenzo in-chamizal", pins="in-sanlorenzo in-chamizal", tema="naranja", ban=ban(2, "inundaciones")),
    step(".5,.44,1.6", "int", card("inundaciones-2"), carousel("inundaciones-2"), ov="tramo", pins="in-trescult in-rosas", tema="naranja", ban=ban(2, "inundaciones")),
    step(".55,.5,1.0", "col", card("inundaciones-3"), carousel("inundaciones-3"), tema="naranja", ban=ban(2, "inundaciones")),
    ancla("vivo", "ecosistemas"),
    step(".5,.55,1.05", "int", card("ecosistemas-0"), labels="endho parque", tema="verde", ban=ban(3, "ecosistemas")),
    step(".5,.5,1.7", "int", card("ecosistemas-1"), carousel("ecosistemas-1"), tema="verde", ban=ban(3, "ecosistemas")),
    step(".585,.17,2.3", "int", card("ecosistemas-2"), carousel("ecosistemas-2"), ov="bojay", pins="bojay", tema="verde", ban=ban(3, "ecosistemas")),
    step(".36,.24,1.6", "base", card("ecosistemas-3"), carousel("ecosistemas-3"), ov="rio", labels="anp parque", tema="verde", ban=ban(3, "ecosistemas")),
    ancla("todos", "espacio-publico"),
    # Cámara desplazada hacia arriba para que Bojay (cerca del borde superior) no se corte; incluye las isócronas (marco "acc").
    step(".5,.4,1.0", "acc", card("ecosistemas-4"), carousel("ecosistemas-4"),
         ov="bojay trescult rosas sanlorenzo chamizal", pins="bojay trescult rosas sanlorenzo chamizal", tema="verde", ban=ban(4, "espacio-publico")),
]
proyecto_cap = ('<section class="cap tema-rosa" id="proyecto" data-tema="rosa" data-nav="light">'
                '<div class="cap-stage"><div class="canvas">%s</div><div class="wash"></div>%s'
                '<div class="banner dos" id="capBanner"><b class="bn"></b><span class="bt"><strong></strong><small></small></span><span class="bpaso" id="bPaso" aria-live="off"></span></div></div>'
                '<div class="cap-steps">%s</div></section>' % (canvas_unico, "", "".join(pasos)))

# ═══════════════════════════════════════════════════════════════════════════
#  RESUMEN (mapa con las 5 metas; se resalta la que está en foco)
# ═══════════════════════════════════════════════════════════════════════════
# (cámara, marco, capas [+ "tint-x" para recolorear], pines, etiquetas, título, detalle, descripción)
# (cámara, marco, capas [+ "tint-x" para recolorear], pines, etiquetas); título y texto: ## resumen-N en TEXTOS.md
METAS = [
    (".55,.5,1.05", "col", "", "atot colec cfe", ""),
    (".55,.47,1.25", "col", "", "", ""),
    (".5,.55,1.05", "int", "sanlorenzo chamizal trescult rosas tint-naranja", "sanlorenzo chamizal trescult rosas", ""),
    (".36,.24,1.3", "base", "rio", "", "anp parque"),
    (".5,.55,1.05", "int", "bojay trescult rosas sanlorenzo chamizal tint-verde", "bojay trescult rosas sanlorenzo chamizal", ""),
]

def resumen_canvas():
    ovs, tint_por_ov = set(), {}
    for _, _, ovlist, _, _ in METAS:
        parts = ovlist.split()
        tint = next((p for p in parts if p.startswith("tint-")), "")
        for name in parts:
            if not name.startswith("tint-"):
                ovs.add(name)
                tint_por_ov.setdefault(name, tint)
    html = frame("int") + frame("col") + frame("base") + frame("acc")
    for name in sorted(ovs):
        html += ov(name, tint_por_ov.get(name, ""))
    html += sitio_pins()
    html += pin("atot", *COL["atot"], label="PTAR Atotonilco", side="")
    html += pin("colec", *COL["colec"], label="Colectores del río Tula", side="r")
    html += pin("cfe", *COL["cfe"], label="PTAR de la CFE", side="l")
    html += mlabel("anp", 0.34, 0.22, "Nueva Área Natural<br>Protegida")
    html += mlabel("parque", 0.62, 0.465, "Parque Nacional y<br>Atlantes de Tula")
    return html

META_ICONOS = [
    '<path d="M12 3C16 9 19 12 19 15.5A7 7 0 0 1 5 15.5C5 12 8 9 12 3Z"/>',
    '<circle cx="11" cy="11" r="6"/><path d="M16 16l5 5"/>',
    '<path d="M3 9q3-4 6 0t6 0t6 0M3 15q3-4 6 0t6 0t6 0"/>',
    '<path d="M12 21v-6M12 15c-4 0-6-3-5-6 0-2 2-4 5-4s5 2 5 4c1 3-1 6-5 6z"/>',
    '<path d="M12 21s-6-5.2-6-10a6 6 0 0 1 12 0c0 4.8-6 10-6 10z"/><circle cx="12" cy="11" r="2.2"/>',
]
META_COLOR = ["rosa", "rosa", "naranja", "verde", "verde"]

def resumen_meta(i, cam, frame_, ovlist, pins, labels):
    k = "resumen-%d" % (i + 1)
    titulo, desc = T.t(k, "titulo"), T.t(k, "texto")
    kp = [x.strip() for x in T.raw(k, "cifra").split("|", 1)]
    ov_sin_tint = " ".join(x for x in ovlist.split() if not x.startswith("tint-"))
    return ('<li class="meta" tabindex="0" role="button" aria-expanded="false" style="--c:var(--%s-fill);--cd:var(--%s-dark)" '
            'data-cam="%s" data-frame="%s" data-ov="%s" data-pins="%s" data-labels="%s" data-n="%d" data-t="%s" data-d="%s" data-kv="%s" data-ks="%s">'
            '<span class="meta-top"><span class="meta-ico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">%s</svg></span>'
            '<em>%d</em></span><span class="meta-kpi"><b class="cnt">%s</b><small>%s</small></span><strong>%s</strong><i class="meta-bar"></i></li>'
            % (META_COLOR[i], META_COLOR[i], cam, frame_, ov_sin_tint, pins, labels, i + 1, attr(titulo), attr(T.raw(k, "texto")), attr(kp[0]), attr(kp[1]),
               META_ICONOS[i], i + 1, fmt(kp[0]), fmt(kp[1]), T.t(k, "corto")))

def resumen():
    metas_html = "".join(resumen_meta(i, *m) for i, m in enumerate(METAS))
    return ('<section class="s-resumen tema-azul" id="resumen" data-nav="light" data-fit><div class="fit-in">'
            '<div class="section-inner"><span class="s-tag">%s</span><h2 class="s-title">%s</h2>'
            '<p class="s-subtitle">%s</p>%s</div>'
            '<div class="resumen-wrap"><div class="resumen-stage" id="resumenStage"><div class="canvas">%s</div><div class="wash"></div></div>'
            '<div class="rc" id="rc"><i class="rc-bar"><b></b></i><div class="rc-top"><span class="rc-n"></span><span class="rc-of">%s</span></div>'
            '<div class="rc-kpi"><b id="rcK"></b><small id="rcS"></small></div><h3 id="rcT"></h3><p id="rcP"></p>'
            '<div class="rc-nav"><button type="button" class="rc-prev" aria-label="Meta anterior">‹</button><span class="rc-dots">%s</span><button type="button" class="rc-next" aria-label="Meta siguiente">›</button></div></div>'
            '<ul class="resumen-metas" id="resumenMetas" hidden>%s</ul></div></div></section>'
            % (T.t("resumen", "etiqueta"), T.t("resumen", "titulo"), T.t("resumen", "subtitulo"),
               ('<p class="s-body">%s</p>' % T.t("resumen", "texto")) if T.raw("resumen", "texto", requerido=False) not in (None, '""') else "",
               resumen_canvas(), "de 5 metas", "".join('<button type="button" aria-label="Meta %d"></button>' % (n + 1) for n in range(len(METAS))),
               metas_html))

# ═══════════════════════════════════════════════════════════════════════════
#  PARTICIPA
# ═══════════════════════════════════════════════════════════════════════════
def participa():
    enlaces = T.lista("participa", "enlaces")
    desc = [x.strip() for x in T.raw("participa", "descripciones").split("|")]
    filas = ""
    for n, e_ in enumerate(enlaces):
        texto, url = [x.strip() for x in e_.split("->", 1)]
        filas += ('<a class="pt-a" href="%s" target="_blank" rel="noopener"><b>%d</b><span><strong>%s</strong><em>%s</em></span><i>→</i></a>'
                  % (attr(url), n + 1, fmt(texto), fmt(desc[n]) if n < len(desc) else ""))
    fotos = "".join('<figure><img src="%s" alt="%s" loading="lazy"><figcaption>%s</figcaption></figure>' % (urllib.parse.quote(src, safe="/"), attr(cap), attr(cap))
                    for src, cap in fotos_de("participa")[:5])
    return ('<section class="s-participa" id="participa" data-nav="light"><div class="pt-fotos">%s</div>'
            '<div class="pt-in"><div class="pt-t"><span class="s-tag">%s</span><h2 class="s-title">%s</h2><p class="s-body">%s</p></div>'
            '<div class="pt-as">%s</div></div></section>'
            % (fotos, T.t("participa", "etiqueta"), T.t("participa", "titulo"), T.t("participa", "texto"), filas))

# ═══════════════════════════════════════════════════════════════════════════
#  HISTORIA (mapa SVG + textos por época)
# ═══════════════════════════════════════════════════════════════════════════
def historia_section():
    ticks = [("0", "700 mil a.C."), ("14", "1449"), ("28", "1789"), ("42", "1900"), ("56", "1950"), ("75", "2000"), ("100", "hoy")]
    ticks_html = "".join('<span class="hs-tick" style="left:%s%%">%s</span>' % t for t in ticks)
    steps = ""
    for i in range(9):
        k = "historia-%d" % i
        fuente = T.t(k, "fuente", requerido=False)
        fuente_html = ('<div class="fuente">%s</div>' % fuente) if fuente else ""
        steps += ('<article class="step hs-step" data-step="%d" data-banner="%s" data-here="%s"><div class="card">'
                  '<div class="tag">%s</div><h3>%s</h3><p>%s</p>%s</div></article>'
                  % (i, attr(T.raw(k, "banner")), attr(T.raw(k, "linea")), T.t(k, "epoca"), T.t(k, "titulo"), T.t(k, "texto"), fuente_html))
    return ('<section class="s-historia" id="historia" data-nav="light">'
            '<div class="hs-intro-plain reveal"><span class="s-tag">%s</span><h2 class="s-title">%s</h2><p class="s-body">%s</p></div>'
            '<div class="cap hist tema-azul" data-nav="light"><div class="cap-stage">%s'
            '<div class="banner" id="hsBanner">%s</div>'
            '<div class="hs-timeline"><div class="hs-timeline-here" id="hsHere">%s</div>'
            '<div class="hs-timeline-track"><div class="hs-timeline-fill" id="hsFill"></div><div class="hs-timeline-dot" id="hsDot"></div>%s</div></div>'
            '</div><div class="cap-steps" id="hsSteps">%s</div></div></section>'
            % (T.t("historia-intro", "etiqueta"), T.t("historia-intro", "titulo"), T.t("historia-intro", "texto"),
               rd("tools/fragmentos/historia_mapa.html"), T.t("historia-0", "banner"), T.t("historia-0", "linea"), ticks_html, steps))

# ═══════════════════════════════════════════════════════════════════════════
#  PÁGINA
# ═══════════════════════════════════════════════════════════════════════════
# índice: 7 entradas. La portada (index.html) es corta; el detalle vive en proyecto.html, historia.html y actores.html.
INDICE = [
    ("problema", "index.html#problema", "#025d6e"),
    ("promesa", "index.html#promesa", "#025d6e"),
    ("solucion", "index.html#solucion", "#025d6e"),
    ("franja", "index.html#franja", "#025d6e"),
    ("participa", "index.html#participa", "#b05510"),
    # detalle (no interrumpe el recorrido): se leen en este orden
    ("historia", "historia.html", "#6b6b6b"),
    ("agua", "agua.html", "#6b6b6b"),
    ("proyecto", "proyecto.html", "#6b6b6b"),
    ("actores", "actores.html", "#6b6b6b"),
    ("datos", "datos.html", "#6b6b6b"),
]
# orden de lectura de las páginas de detalle
SABER = [("historia", "historia.html"), ("agua", "agua.html"), ("proyecto", "proyecto.html"), ("actores", "actores.html")]

# imagen de cada columna del índice (se carga al abrir el panel); si hay fotos en la carpeta, se usa la primera
IDX_IMG = {"agua": ("img/mapa/base.webp", "72% 62%"), "historia": ("img/mapa/historia-final.webp", "40% 50%")}
IDX_FOTO = {"problema": "diagnostico", "promesa": "promesa-1", "solucion": "calidad-1", "franja": "inundaciones-1",
            "proyecto": "ecosistemas-2", "actores": "ecosistemas-3", "participa": "participa"}

def indice(pagina="index"):
    """Columnas del panel del índice. En index.html los enlaces a la portada son anclas; en las demás páginas llevan index.html."""
    lista = ""
    for n, (k, h, c) in enumerate(INDICE, 1):
        if pagina == "index" and h.startswith("index.html#"):
            h = h[len("index.html"):]
        img, pos = IDX_IMG.get(k, ("img/mapa/base.webp", "50% 50%"))
        carpeta = IDX_FOTO.get(k)
        if carpeta:
            fp = fotos_de(carpeta)
            if fp:
                img, pos = fp[0][0], "50% 50%"
        key = "indice-" + k
        lista += ('<li><a href="%s" style="--c:%s;--bp:%s" data-img="%s"><span class="ic-n">%02d</span><span class="ic-img"></span>'
                  '<span class="ic-t">%s</span><small>%s</small></a></li>'
                  % (h, c, pos, urllib.parse.quote(img, safe="/"), n, T.t(key, "titulo"), T.t(key, "descripcion")))
    return lista

idx_list = indice("index")
idx_list_otro = indice("otro")

FILTROS = '''<svg width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false"><defs>
<filter id="f-rosa"    color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="0 0 0 0 0.753  0 0 0 0 0.478  0 0 0 0 0.447  0 0 0 1 0"/></filter>
<filter id="f-naranja" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="0 0 0 0 0.788  0 0 0 0 0.400  0 0 0 0 0.122  0 0 0 1 0"/></filter>
<filter id="f-naranja-x2" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="0 0 0 0 0.788  0 0 0 0 0.400  0 0 0 0 0.122  0 0 0 2.6 0"/></filter>
<filter id="f-verde"   color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="0 0 0 0 0.435  0 0 0 0 0.420  0 0 0 0 0.100  0 0 0 1 0"/></filter>
<filter id="f-slate"   color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="0 0 0 0 0.396  0 0 0 0 0.455  0 0 0 0 0.545  0 0 0 1 0"/></filter>
</defs></svg>'''

PRECARGA = ""

def video_portada():
    global PRECARGA
    """Video de fondo de la portada: img/video/portada_*.mp4 si existe; si no, el primero de diagnostico_*."""
    d = os.path.join(ROOT, "img", "video")
    if not os.path.isdir(d):
        return ""
    vids = sorted(f for f in os.listdir(d) if f.lower().endswith(".mp4") and not f.endswith("_m.mp4") and f.startswith(("portada_", "diagnostico_")))
    vids.sort(key=lambda f: 0 if f.startswith("portada_") else 1)
    if not vids:
        return ""
    v = vids[0]; poster = v[:-4] + ".jpg"
    tiene_poster = os.path.exists(os.path.join(d, poster))
    if tiene_poster:
        PRECARGA = '<link rel="preload" as="image" href="img/video/%s" />' % poster.replace(" ", "%20")
    movil = v[:-4] + "_m.mp4"
    dm = (' data-src-m="img/video/%s"' % movil.replace(" ", "%20")) if os.path.exists(os.path.join(d, movil)) else ""
    return ('<video class="hero-video" id="heroVideo" muted loop playsinline preload="auto" aria-hidden="true" data-src="img/video/%s"%s%s></video>'
            '<script>(function(){var v=document.getElementById("heroVideo");if(!v)return;var c=navigator.connection||{};'
            'if(matchMedia("(prefers-reduced-motion: reduce)").matches||c.saveData||/(^|-)2g$/.test(c.effectiveType||"")){v.remove();return}'
            'var m=innerWidth<=900||(c.downlink&&c.downlink<3);v.src=(m&&v.getAttribute("data-src-m"))||v.getAttribute("data-src");v.load()})()</script>'
            % (v.replace(" ", "%20"), dm, (' poster="img/video/%s"' % poster.replace(" ", "%20")) if tiene_poster else ""))

def hero():
    return ('<header class="hero" id="top" data-nav="light">'
            '<div class="hero-bg"></div><div class="hero-glow"></div>%s'
            '<p class="hs-eyebrow">%s</p><h1 class="hs-main-title">%s</h1><p class="hs-subtitle">%s</p>'
            '<div class="hero-cta"><a class="btn btn-dark" href="#origen">%s</a><button class="btn btn-pp" type="button" data-pp>%s</button></div>'
            '</header>'
            % (video_portada(), T.t("portada", "eyebrow"), T.t("portada", "titulo"), T.t("portada", "subtitulo"), T.t("portada", "boton"), T.t("portada", "boton2")))

def kfpair(id_, campo):
    partes = [x.strip() for x in T.raw(id_, campo).split("|", 1)]
    if len(partes) != 2:
        raise TextosError('En "## %s", el campo "%s:" debe ser "cifra | explicación".' % (id_, campo))
    return fmt(partes[0]), fmt(partes[1])

def promesa():
    t1, t2 = kfpair("promesa-2", "tarjeta1"), kfpair("promesa-2", "tarjeta2")
    foto = carousel("promesa-1", etiqueta="Foto")
    return ('<section class="s-promesa" id="promesa" data-nav="light" data-fit '
            'style="background-image:url(img/mapa/historia-final.webp)">'
            '<div class="pm-scrim"></div><div class="pm-fade"></div>'
            '<div class="pm-grid fit-in"><div class="pm-text rv">'
            '<p class="pm-kicker">%s</p>'
            '<div class="pm-92-row"><div class="pm-92 cnt">92</div><div><h2 class="pm-h">%s</h2><p class="pm-h-sub">%s</p></div></div>'
            '<p class="pm-kicker pm-k2">%s</p>'
            '<div class="nums"><div class="n rv" style="--i:0"><b class="cnt">%s</b><span>%s</span></div><div class="n rv" style="--i:1"><b class="cnt">%s</b><span>%s</span></div></div>'
            '<p class="pm-puente">%s<span>↓</span></p><p class="pm-fuentes">%s</p>'
            '</div><div class="pm-photo">%s</div></div></section>'
            % (T.t("promesa-1", "etiqueta"), T.t("promesa-1", "titulo"), T.t("promesa-1", "titulo2"), T.t("promesa-2", "etiqueta"),
               t1[0], t1[1], t2[0], t2[1], T.t("promesa-2", "puente"), T.t("promesa-2", "fuentes"), foto))

AV_ICONOS = [
    '<path d="M12 3C16 9 19 12 19 15.5A7 7 0 0 1 5 15.5C5 12 8 9 12 3Z"/>',
    '<circle cx="11" cy="11" r="6"/><path d="M16 16l5 5"/>',
    '<path d="M3 8h11a4 4 0 0 1 4 4v8"/><path d="M3 13h6a4 4 0 0 1 4 4v3"/>',
    '<path d="M3 9q3-4 6 0t6 0t6 0M3 15q3-4 6 0t6 0t6 0"/>',
    '<circle cx="12" cy="12" r="2"/><path d="M7.5 7.5a6 6 0 0 0 0 9M16.5 7.5a6 6 0 0 1 0 9M4.5 4.5a10 10 0 0 0 0 15M19.5 4.5a10 10 0 0 1 0 15"/>',
    '<path d="M12 21v-6M12 15c-4 0-6-3-5-6 0-2 2-4 5-4s5 2 5 4c1 3-1 6-5 6z"/>',
    '<path d="M5 19C5 9 10 5 20 4c0 10-4 15-14 15zM5 19l8-8"/>',
]

def origen():
    fig, ley = donut.unica()
    ag = [x.strip() for x in T.raw("origen", "va_agri").split("|")]
    rio = [x.strip() for x in T.raw("origen", "va_rio").split("|")]
    if len(ag) != 4 or len(rio) != 4:
        raise TextosError('En "## origen", "va_agri:" y "va_rio:" deben ser "cifra | título | detalle | porcentaje".')
    ico_ag = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21v-9"/><path d="M12 12c0-4-3-6-7-6 0 4 3 6 7 6z"/><path d="M12 14c0-3 2.5-5 6-5 0 3-2.5 5-6 5z"/></svg>'
    ico_rio = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9q3-4 6 0t6 0t6 0M3 15q3-4 6 0t6 0t6 0"/></svg>'
    def seg(cls, v, ico):
        return ('<div class="va-seg %s" style="--w:%s%%"><span class="va-ico">%s</span><span class="va-t"><b>%s</b> %s</span></div>' % (cls, v[3], ico, v[3] + " %", fmt(v[1])))
    def card(cls, v, ico):
        return ('<div class="va-card %s"><span class="va-ico">%s</span><div><b class="cnt">%s</b><strong>%s</strong><span>%s</span></div></div>'
                % (cls, ico, fmt(v[0]), fmt(v[1]), fmt(v[2])))
    sol = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
    nube = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 15a4 4 0 0 1 .5-7.9A5.5 5.5 0 0 1 18 9a3.5 3.5 0 0 1-.5 7H7z"/><path d="M9 19l-1 2M13 19l-1 2M17 19l-1 2"/></svg>'
    return ('<section class="s-origen" id="origen" data-nav="light" data-fit><div class="fit-in">'
            '<div class="or-top rv"><span class="s-tag">%s</span><h2 class="s-title">%s</h2></div>'
            '<div class="or-tabs" role="tablist"><button class="or-tab on" type="button" data-tab="vi"><i>1</i>%s</button>'
            '<button class="or-tab" type="button" data-tab="va"><i>2</i>%s</button></div>'
            '<div class="or-pane on" data-pane="vi"><div class="vi-grid">'
            '<div class="or-map">%s%s</div>'
            '<div class="vi-panel"><p class="vi-t">%s</p>'
            '<div class="vi-sw" role="group"><button type="button" class="on" data-m="s">%s%s</button><button type="button" data-m="l">%s%s</button></div>'
            '<div class="vi-dn">%s</div>%s<p class="vi-pista">%s</p></div></div></div>'
            '<div class="or-pane" data-pane="va"><p class="or-baj">%s</p>'
            '<div class="va-bar">%s%s</div><div class="va-cards">%s%s</div><p class="or-nota">%s</p></div>'
            '<div class="or-pie"><p class="or-cierre">%s</p><a class="or-btn" href="historia.html"><span class="l">%s</span><span class="s">%s</span></a></div>'
            '</div></section>'
            % (T.t("origen", "etiqueta"), T.t("origen", "titulo"), T.t("origen", "tab1"), T.t("origen", "tab2"),
               rd("tools/fragmentos/origen_mapa.html"), rd("tools/fragmentos/origen_loc.html"), T.t("origen", "viene_titulo"),
               sol, T.t("origen", "secas"), nube, T.t("origen", "lluvias"), fig, ley, T.t("origen", "viene_pista"),
               T.t("origen", "va_titulo"), seg("ag", ag, ico_ag), seg("rio", rio, ico_rio),
               card("ag", ag, ico_ag), card("rio", rio, ico_rio), T.t("origen", "va_nota"),
               T.t("origen", "cierre"), T.t("origen", "boton"), T.t("origen", "boton_corto")))

def avance():
    hechos = ""
    for i in range(1, 8):
        n, txt = kfpair("avance", "hecho%d" % i)
        hechos += ('<div class="av-h rv" style="--i:%d"><span class="av-ico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
                   'stroke-linecap="round" stroke-linejoin="round">%s</svg></span><b class="cnt">%s</b><span class="av-t">%s</span></div>' % (i - 1, AV_ICONOS[i - 1], n, txt))
    return ('<section class="s-avance" id="avance" data-nav="light"><div class="av-in fit-in av-split">'
            '<div class="av-left rv"><span class="s-tag"><i class="av-live"></i>%s</span><h2 class="s-title">%s</h2>'
            '<a class="or-btn" href="#proyecto">%s</a></div>'
            '<div class="av-grid">%s</div></div></section>'
            % (T.t("avance", "etiqueta"), T.t("avance", "titulo"), T.t("avance", "siguiente"), hechos))

def diagnostico():
    cta = ('<div class="diag-cta"><span>%s</span><span class="dc-b"><a class="btn-pp" href="%s" target="_blank" rel="noopener">%s</a>'
           '<a class="btn-pp btn-pp2" href="%s" target="_blank" rel="noopener">%s</a></span></div>'
           % (T.t("diagnostico", "cta"), attr(enlace_pp("Sugerencias")), T.t("diagnostico", "cta_boton"),
              attr(url_denuncia()), T.t("diagnostico", "cta2_boton")))
    return ('<section class="s-diag" id="diagnostico" data-nav="light">'
            '<div class="diag-head"><span class="s-tag">%s</span><h2>%s</h2></div>%s<div class="diag-prog"><i></i></div>%s</section>'
            % (T.t("diagnostico", "etiqueta"), T.t("diagnostico", "titulo"), carousel("diagnostico", etiqueta="Fotos de diagnóstico"), cta))

LEMAS = {"limpio": ("img/calidad.jpg", "#f0938c"), "seguro": ("img/inundaciones.jpg", "#f78b62"),
         "vivo": ("img/restauracion.jpg", "#cdd36a"), "todos": ("img/plan.jpg", "#d9b45c")}

RAIL_COLORES = {"limpio": "#c07a72", "seguro": "#c9661f", "vivo": "#6f6b19", "todos": "#9a7421"}

def rail():
    """Guía fija a la izquierda: los cuatro lemas como puntos numerados sobre una línea (aparecen juntos, se abren y resaltan el actual)."""
    its = "".join('<a class="lr-i" href="#lema-%s" data-k="%s" data-t="%s" aria-label="%s" style="--c:%s;--t:%d%%"><i class="lr-dot">%d</i></a>'
                  % (k, k, attr(T.raw("lema-" + k, "titulo")), attr(T.raw("lema-" + k, "titulo")), RAIL_COLORES[k], n * 25, n + 1)
                  for n, k in enumerate(LEMAS))
    return '<nav class="lr" id="lemaRail" aria-label="Los cuatro lemas del proyecto"><span class="lr-line"><b id="lrFill"></b></span>%s</nav>' % its

def enlace_pp(clave):
    for e in T.lista("participa", "enlaces"):
        texto, url = [x.strip() for x in e.split("->", 1)]
        if texto.lower().startswith(clave.lower()):
            return url
    raise TextosError('En "## participa", falta el enlace "%s ->".' % clave)

def url_denuncia():
    enlaces = T.lista("participa", "enlaces")
    return enlaces[-1].split("->", 1)[1].strip()

def sol_card(k, num, extra=""):
    id_ = "lema-" + k
    items, i = "", 1
    while T.raw(id_, "cifra%d" % i, requerido=False):
        x, y = kfpair(id_, "cifra%d" % i)
        items += "<li><b>%s</b><span>%s</span></li>" % (x, y)
        i += 1
    return ('<div class="card sol-card"><div class="tag">%s</div><h3>%s</h3><p>%s</p><ul class="cifras">%s</ul>%s'
            '<a class="vermas" href="proyecto.html#lema-%s">%s</a></div>'
            % (T.t(id_, "etiqueta"), T.t(id_, "titulo"), T.t(id_, "texto"), items, extra, k, T.t("solucion", "boton")))

def solucion():
    """La solución: un solo mapa. Cada mensaje enciende todas sus capas a la vez; el detalle proyecto por proyecto está en proyecto.html."""
    rep_link = '<a class="rep-link" href="%s" target="_blank" rel="noopener">%s →</a>' % (attr(url_denuncia()), T.t("diagnostico", "rep_texto"))
    pasos_sol = [
        step(".55,.5,1.05", "col", sol_card("limpio", 1, rep_link), pins="atot colec cfe boya", tema="rosa", ban=ban(1, "calidad")),
        step(".5,.55,1.05", "int", sol_card("seguro", 2), ov="in-sanlorenzo in-chamizal in-trescult in-rosas tramo",
             pins="in-sanlorenzo in-chamizal in-trescult in-rosas", tema="naranja", ban=ban(2, "inundaciones")),
        step(".36,.24,1.3", "base", sol_card("vivo", 3), ov="rio", labels="anp parque", tema="verde", ban=ban(3, "ecosistemas")),
        step(".5,.4,1.0", "acc", sol_card("todos", 4), ov="bojay trescult rosas sanlorenzo chamizal",
             pins="bojay trescult rosas sanlorenzo chamizal", tema="verde", ban=ban(4, "espacio-publico")),
    ]
    return ('<section class="cap tema-rosa" id="solucion" data-tema="rosa" data-nav="light">'
            '<div class="cap-stage"><div class="canvas">%s</div><div class="wash"></div>'
            '<div class="banner dos" id="capBanner"><b class="bn"></b><span class="bt"><strong></strong><small></small></span><span class="bpaso" id="bPaso" aria-live="off"></span></div></div>'
            '<div class="cap-steps">%s</div></section>' % (canvas_unico, "".join(pasos_sol)))

def problema():
    """El problema: mapa a pantalla completa. Empieza en la vista de los estados, se acerca a la cuenca y, al bajar,
    van apareciendo cuadros de texto pequeños (uno por línea de tiempo). Al terminar: enlaces a la historia y al agua."""
    cajas = ('<article class="pb-step" data-i="0" data-k=""><div class="pb-caja pb-tit"><h2>%s</h2><p>%s</p>'
             '<span class="pb-baja">%s ↓</span></div></article>'
             % (T.t("problema", "titulo"), T.t("problema", "ubica"), T.t("problema", "baja")))
    for i in range(1, 5):
        a_, b_, c_ = [x.strip() for x in T.raw("problema", "linea%d" % i).split("|")]
        cajas += ('<article class="pb-step" data-i="%d" data-k="%s"><div class="pb-caja"><b>%s</b><p>%s</p></div></article>' % (i, c_, fmt(a_), fmt(b_)))
    cajas += ('<article class="pb-step" data-i="5" data-k=""><div class="pb-caja pb-fin"><p>%s</p>'
              '<a class="pb-b" href="historia.html">%s</a><a class="pb-b" href="agua.html">%s</a></div></article>'
              % (T.t("problema", "fin"), T.t("problema", "mas_historia"), T.t("problema", "mas_agua")))
    return ('<section class="s-prob" id="problema" data-nav="light"><div class="pb-stage">%s</div><div class="pb-steps">%s</div></section>'
            % (rd("tools/fragmentos/problema_mapa.html"), cajas))

def hilo():
    """Tres puntos fijos a la derecha: el problema, la solución y participa. Sin etiquetas visibles (solo al pasar el cursor)."""
    pts = [("problema", "#problema", T.t("hilo", "problema")), ("solucion", "#solucion", T.t("hilo", "solucion")),
           ("participa", "#participa", T.t("hilo", "participa"))]
    return ('<nav class="hilo" id="hilo" aria-label="Las tres partes: el problema, la solución y participa">%s</nav>'
            % "".join('<a class="hl-n" href="%s" data-s="%s" title="%s" aria-label="%s"><span>%s</span><i></i></a>' % (h, k, t, t, t) for k, h, t in pts))

def foto_de(carpeta, contiene=None):
    fp = fotos_de(carpeta)
    if contiene:
        for src, cap in fp:
            if contiene.lower() in cap.lower():
                return src, cap
    return fp[0] if fp else None

def franja():
    """Tira de fotos de obra entre secciones: la foto es contenido, con una sola línea de pie."""
    elegidas = [foto_de("calidad-3", "Cárcamo de bombeo"), foto_de("inundaciones-1", "Gaviones"),
                foto_de("ecosistemas-2", "Humedales flotantes instalados -"), foto_de("ecosistemas-1", "Saneamiento")]
    slides = "".join(slide(src, cap) for src, cap in [e for e in elegidas if e])
    if not slides:
        return ""
    return ('<section class="s-franja" id="franja" data-nav="light"><div class="fr-head"><span class="s-tag">%s</span><h2>%s</h2></div>'
            '<div class="burbuja franja" data-carousel aria-label="Fotos de obra"><div class="bu-track">%s</div><div class="bu-dots"></div>'
            '<button class="bu-btn bu-prev" type="button" aria-label="Anterior">‹</button>'
            '<button class="bu-btn bu-next" type="button" aria-label="Siguiente">›</button></div></section>'
            % (T.t("franja", "etiqueta"), T.t("franja", "titulo"), slides))

ACT_LOGO = ["semarnat.png", "conagua.png", "profepa.png", "conafor.png", "conanp.png", "hidalgo.svg", "cfe.png", "", ""]
ACT_CAT = [0, 0, 0, 0, 0, 1, 0, 1, 2]          # 0 federal · 1 estatal · 2 comunidades
ACT_COLOR = ["#025d6e", "#b05510", "#6f6b19"]

def actores_section():
    leyenda = [x.strip() for x in T.raw("actores", "leyenda").split("|")]
    datos = []
    for i in range(1, 10):
        partes = [x.strip() for x in T.raw("actores", "actor%d" % i).split("|")]
        if len(partes) != 3:
            raise TextosError('En "## actores", "actor%d:" debe ser "Nombre | qué hace | dato".' % i)
        acc = [x.strip() for x in T.raw("actores", "acc%d" % i).split("|")]
        datos.append((partes, acc))
    rel = [tuple(int(v) - 1 for v in x.strip().split("-")) for x in T.raw("actores", "relaciones").split("|")]
    def curva(x1, y1, x2, y2, k=.18):
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        dx, dy = x2 - x1, y2 - y1
        return "M%.1f,%.1f Q%.1f,%.1f %.1f,%.1f" % (x1, y1, mx - dy * k, my + dx * k, x2, y2)

    def red(m):
        """Misma red para escritorio (ancha) y celular (alta, con puntos sin texto; las acciones van en la tarjeta)."""
        if m:
            VB, CX, CY, RX, RY, R, LW, LH, SAT, SD = "0 0 420 780", 210.0, 372.0, 136.0, 292.0, 32, 50, 38, 50, 4.2
        else:
            VB, CX, CY, RX, RY, R, LW, LH, SAT, SD = "0 0 1000 690", 500.0, 330.0, 345.0, 232.0, 52, 76, 58, 108, 6.5
        pos = []
        for i in range(9):
            ang = math.radians(-90 + i * 40.0)
            pos.append((CX + RX * math.cos(ang), CY + RY * math.sin(ang), ang))
        svg = ['<svg class="an-svg %s" viewBox="%s" role="img" aria-label="Mapa de actores del proyecto del río Tula"%s>' % ("an-m" if m else "an-d", VB, ' aria-hidden="true"' if m else "")]
        for i, (x, y, ang) in enumerate(pos):
            svg.append('<path class="an-l an-r" data-a="%d" d="%s" style="--i:%d"/>' % (i, curva(CX, CY, x, y, .10), i))
        for k, (i, j) in enumerate(rel):
            svg.append('<path class="an-l an-rel" data-a="%d %d" d="%s" style="--i:%d;--c:%s"/>' % (i, j, curva(pos[i][0], pos[i][1], pos[j][0], pos[j][1], .22), k, ACT_COLOR[ACT_CAT[i]]))
        for i, ((partes, acc), (x, y, ang)) in enumerate(zip(datos, pos)):
            n = len(acc)
            for k, txt in enumerate(acc):
                giro = (-45 if math.cos(ang) > 0 else 45) if math.sin(ang) > 0.3 else 0
                a2 = ang + math.radians(giro + (k - (n - 1) / 2.0) * (40 if m else 34))
                sx, sy = x + SAT * math.cos(a2), y + (SAT if m else 100) * math.sin(a2)
                right = math.cos(a2) >= -0.15
                lab = "" if m else '<text x="%.1f" y="%.1f" text-anchor="%s">%s</text>' % (sx + (12 if right else -12), sy + 4, "start" if right else "end", txt)
                svg.append('<g class="an-s" data-a="%d" style="--i:%d;--c:%s"><path class="an-ls" d="M%.1f,%.1f L%.1f,%.1f"/><circle cx="%.1f" cy="%.1f" r="%s"/>%s</g>'
                           % (i, i, ACT_COLOR[ACT_CAT[i]], x + (R + 4) * math.cos(a2), y + (R + 4) * math.sin(a2), sx, sy, sx, sy, SD, lab))
        rc = 50 if m else 58
        svg.append('<g class="an-c"><circle r="%d" cx="%d" cy="%d" fill="#025d6e"/><circle r="%d" cx="%d" cy="%d" fill="none" stroke="#025d6e" stroke-opacity=".35"/>'
                   '<path d="M%d,%d q9,-11 18,0 t18,0 t18,0 M%d,%d q9,-11 18,0 t18,0 t18,0" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/>'
                   '<text x="%d" y="%d" text-anchor="middle">Río Tula</text></g>' % (rc, CX, CY, rc + 8, CX, CY, CX - 27, CY - 8, CX - 27, CY + 10, CX, CY + 36))
        fs = 11.5 if m else 12.5
        for i, ((partes, acc), (x, y, ang)) in enumerate(zip(datos, pos)):
            c = ACT_COLOR[ACT_CAT[i]]
            nombre = partes[0].replace("Centro Regional de Prevención Ambiental (UTTT)", "UTTT").replace("Comunidades y ejidos", "Comunidades")
            ancho = len(nombre) * (6.9 if m else 7.4) + 18
            by = y + R + 10
            logo = ACT_LOGO[i]
            if logo:
                img = '<image href="img/logos/%s" x="%.1f" y="%.1f" width="%d" height="%d" preserveAspectRatio="xMidYMid meet"/>' % (logo, x - LW / 2, y - LH / 2, LW, LH)
            elif i == 7:
                img = '<text class="an-tx" x="%.1f" y="%.1f" text-anchor="middle"%s>UTTT</text>' % (x, y + (5 if m else 6), ' style="font-size:15px"' if m else "")
            else:
                s = .62 if m else 1
                img = ('<g fill="%s" transform="translate(%.1f %.1f) scale(%s)"><circle cx="-18" cy="-8" r="7"/><circle cx="0" cy="-14" r="7"/><circle cx="18" cy="-8" r="7"/>'
                       '<path d="M-26,14 q8,-16 16,0z M-8,20 q8,-16 16,0z M10,14 q8,-16 16,0z"/></g>' % (c, x, y, s))
            svg.append('<g class="an-n%s" tabindex="%s" role="button" data-i="%d" style="--i:%d;--c:%s"%s>'
                       '<circle class="an-h" cx="%.1f" cy="%.1f" r="%d"/><circle class="an-o" cx="%.1f" cy="%.1f" r="%d"/>%s'
                       '<g class="an-b"><rect x="%.1f" y="%.1f" width="%.1f" height="%d" rx="2"/><text x="%.1f" y="%.1f" text-anchor="middle" style="font-size:%spx">%s</text></g></g>'
                       % (" on" if i == 0 else "", "-1" if m else "0", i, i, c, ' aria-label="%s"' % attr(nombre) if m else "", x, y, R + 18, x, y, R, img,
                          x - ancho / 2, by, ancho, 22 if m else 24, x, by + (15 if m else 16), fs, attr(nombre)))
        svg.append("</svg>")
        return "".join(svg)
    svg = [red(False), red(True)]
    leyenda_html = "".join('<span><i style="background:%s"></i>%s</span>' % (ACT_COLOR[k], leyenda[k]) for k in range(3))
    detalle = ''.join('<div class="ad-i" data-i="%d"><span class="ad-cat">%s</span><h3>%s</h3><p>%s</p><ul class="ad-ac">%s</ul><b>%s</b></div>'
                      % (i, attr(leyenda[ACT_CAT[i]]), fmt(p[0]), fmt(p[1]), "".join("<li>%s</li>" % fmt(x) for x in ac), fmt(p[2])) for i, (p, ac) in enumerate(datos))
    movil = "".join('<button class="am-m%s" type="button" data-i="%d" style="--c:%s">%s<span>%s</span></button>'
                    % (" on" if i == 0 else "", i, ACT_COLOR[ACT_CAT[i]],
                       ('<img src="img/logos/%s" alt="">' % ACT_LOGO[i]) if ACT_LOGO[i] else ('<i>UTTT</i>' if i == 7 else '<i>•••</i>'),
                       attr(datos[i][0][0].replace("Centro Regional de Prevención Ambiental (UTTT)", "Centro Regional UTTT"))) for i in range(9))
    return ('<section class="s-actores" id="actores" data-nav="light"><div class="ac-in">'
            '<div class="ac-head"><span class="s-tag">%s</span><h1>%s</h1><p>%s</p></div>'
            '<div class="an" id="an">%s</div>'
            '<div class="an-det" id="anDet">%s</div><div class="am-ley">%s<small>%s</small></div></div></section>'
            % (T.t("actores", "etiqueta"), T.t("actores", "titulo"), T.t("actores", "texto"), "".join(svg), detalle, leyenda_html, T.t("actores", "pista")))

def pp_panel():
    """Panel de participación: disponible desde cualquier página (botón del menú, botón de la portada y cierre de cada página)."""
    li = ""
    for e in T.lista("participa", "enlaces"):
        texto, url = [x.strip() for x in e.split("->", 1)]
        li += '<a class="pp-l" href="%s" target="_blank" rel="noopener"><span>%s</span><i>→</i></a>' % (attr(url), fmt(texto))
    return ('<div class="pp" id="ppPanel" role="dialog" aria-label="%s"><div class="pp-box"><button class="pp-x" type="button" aria-label="Cerrar">×</button>'
            '<h2>%s</h2><p>%s</p><div class="pp-ls">%s</div></div></div>'
            % (T.t("participa", "panel_titulo"), T.t("participa", "panel_titulo"), T.t("participa", "panel_texto"), li))

def nav_links(pagina):
    if pagina == "index":
        return '<a class="nav-btn nav-link" href="#profundiza">%s</a>' % T.t("sitio", "boton_saber")
    return '<a class="nav-btn nav-link" href="index.html">%s</a>' % T.t("sitio", "boton_inicio")

def saber_cards(actual=None):
    """Las cuatro páginas de detalle en orden de lectura; la actual se marca y la siguiente se destaca."""
    claves = [k for k, _ in SABER]
    sig = claves[(claves.index(actual) + 1) % len(claves)] if actual in claves else None
    out = ""
    for n, (k, h) in enumerate(SABER, 1):
        key = "indice-" + k
        if k == actual:
            out += ('<div class="sn-c on"><span class="sn-n">%d</span><b>%s</b><small>%s</small></div>'
                    % (n, T.t(key, "titulo"), T.t("profundiza", "estas_aqui")))
        else:
            out += ('<a class="sn-c%s" href="%s"><span class="sn-n">%d</span><b>%s</b><small>%s</small>%s</a>'
                    % (" next" if k == sig else "", h, n, T.t(key, "titulo"), T.t(key, "descripcion"),
                       ('<i>%s →</i>' % T.t("profundiza", "siguiente")) if k == sig else ""))
    return out

def profundiza():
    return ('<section class="s-prof" id="profundiza" data-nav="light"><div class="sp-in"><span class="s-tag">%s</span><h2>%s</h2><p>%s</p>'
            '<div class="sn-row">%s</div></div></section>'
            % (T.t("profundiza", "etiqueta"), T.t("profundiza", "titulo"), T.t("profundiza", "texto"), saber_cards()))

def fuentes():
    items = "".join("<li>%s</li>" % fmt(x) for x in T.lista("fuentes", "items"))
    return ('<section class="s-fuentes" id="fuentes" data-nav="light"><div class="fu-in"><h2>%s</h2><ul>%s</ul><p class="fu-nota">%s</p>'
            '<a class="fu-datos" href="datos.html">%s →</a></div></section>'
            % (T.t("fuentes", "titulo"), items, T.t("fuentes", "nota"), T.t("datos", "enlace_fuentes")))

def datos_section():
    """Página datos.html: los archivos agrupados por frente. Sin archivos, solo el aviso de que vienen en camino."""
    grupos = ""
    for eje in EJES_DATOS:
        filas = [d for d in DATOS if d[0] == eje]
        if not filas:
            continue
        titulo = T.t("datos", "general") if eje == "general" else fmt(T.raw(eje, "banner").split("|", 1)[1].strip())
        lis = ""
        for _, nombre, desc, formato, href in filas:
            externo = re.match(r"^https?://", href)
            destino = attr(href) if externo else urllib.parse.quote(href, safe="/")
            extra = ' target="_blank" rel="noopener"' if externo else " download"
            lis += ('<li><div><b>%s</b><small>%s</small></div><span class="dt-f">%s</span><a href="%s"%s>%s</a></li>'
                    % (fmt(nombre), fmt(desc), attr(formato), destino, extra, T.t("datos", "boton")))
        grupos += '<div class="dt-g" id="datos-%s"><h2>%s</h2><ul>%s</ul></div>' % (eje, titulo, lis)
    if not grupos:
        grupos = '<p class="dt-pend">%s</p>' % T.t("datos", "pendiente")
    return ('<section class="s-datos" id="datos" data-nav="light"><div class="sp-in"><span class="s-tag">%s</span><h1>%s</h1><p class="dt-intro">%s</p>'
            '%s<p class="dt-aviso">%s</p></div></section>'
            % (T.t("datos", "etiqueta"), T.t("datos", "titulo"), T.t("datos", "texto"), grupos, T.t("datos", "aviso")))

def pie():
    return '<footer>%s<br>%s</footer>' % (T.t("sitio", "pie1"), T.t("sitio", "pie2"))

PLANTILLA = '''<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>%(titulo)s</title>
  <meta name="description" content="%(descripcion)s" />
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans:wght@300;400;500;600;700;800;900&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="css/temas.css?v=48" />
  <link rel="stylesheet" href="css/historia.css?v=48" />
  <link rel="stylesheet" href="css/capitulos.css?v=48" />
  <link rel="stylesheet" href="css/sistema.css?v=48" />
%(precarga)s
  <script>(function(){var h=document.documentElement;h.classList.add('js');try{var s=localStorage;if(s.getItem('rt-noche')==='1')h.dataset.theme='dark';if(s.getItem('rt-cvd')==='1')h.dataset.cvd='1'}catch(e){}})()</script>
</head>
<body>
%(filtros)s
<div id="progress"></div>

<nav id="main-nav">
  <a class="nav-logo" href="%(logo_href)s">%(logo)s <span>%(logo_sub)s</span></a>
  <div class="nav-right">
    %(nav_links)s
    <button class="nav-btn nav-pp" id="ppBtn" type="button" data-pp>%(pp_boton)s</button>
    <div class="a11y">
      <button class="nav-btn a11y-btn" id="a11yBtn" type="button" aria-haspopup="true" aria-expanded="false" aria-controls="a11yMenu" aria-label="%(acc_titulo)s" title="%(acc_titulo)s">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 3v18" /><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/></svg>
      </button>
      <div class="a11y-menu" id="a11yMenu" role="group" aria-label="%(acc_titulo)s">
        <p class="a11y-t">%(acc_titulo)s</p>
        <label class="a11y-sw"><input type="checkbox" id="swNoche"><span class="sw"></span><span>%(acc_noche)s</span></label>
        <label class="a11y-sw"><input type="checkbox" id="swCvd"><span class="sw"></span><span>%(acc_cvd)s</span></label>
      </div>
    </div>
    <button class="nav-btn" id="idxBtn" type="button">%(boton_indice)s</button>
  </div>
</nav>

<div class="idx-panel" id="idxPanel" role="dialog" aria-label="%(titulo_indice)s">
  <button class="idx-close" id="idxClose" type="button" aria-label="Cerrar">×</button>
  <div class="idx-box"><p class="idx-k">%(titulo_indice)s</p><ol class="idx-cols">%(idx_list)s</ol></div>
</div>

<div class="lightbox" id="lightbox"><button class="lightbox-close" type="button" aria-label="Cerrar">×</button><button class="lightbox-nav lightbox-prev" type="button" aria-label="Anterior">‹</button><img id="lightboxImg" alt=""><button class="lightbox-nav lightbox-next" type="button" aria-label="Siguiente">›</button><div class="lightbox-cap" id="lightboxCap"></div></div>

%(pp_panel)s

%(contenido)s

<script data-goatcounter="https://riotula.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
<script src="js/sitio.js?v=48"></script>
</body>
</html>
'''

def comun(**extra):
    d = dict(
        titulo=attr(T.raw("sitio", "titulo")), descripcion=attr(T.raw("sitio", "descripcion")),
        logo=T.t("sitio", "logo"), logo_sub=T.t("sitio", "logo_sub"), boton_indice=T.t("sitio", "boton_indice"),
        titulo_indice=T.t("sitio", "titulo_indice"), filtros=FILTROS, precarga=PRECARGA,

        pp_boton=T.t("participa", "boton"), pp_panel=pp_panel(),
        acc_titulo=T.t("sitio", "boton_acc"), acc_noche=T.t("sitio", "modo_noche"), acc_cvd=T.t("sitio", "modo_daltonismo"))
    d.update(extra)
    return d

def fin_pagina(volver_texto, pagina=None):
    ruta = ""
    if pagina:
        ruta = ('<div class="sn-fin"><p class="sn-k">%s</p><div class="sn-row">%s</div></div>' % (T.t("profundiza", "sigue"), saber_cards(pagina)))
    return ('<section class="hs-fin" data-nav="light">%s<button class="btn btn-dark" type="button" data-pp>%s</button>'
            '<a class="hs-volver" href="index.html">%s</a></section>' % (ruta, T.t("participa", "boton"), volver_texto))

def construir():
    contenido = "\n\n".join([hilo(), hero(), problema(), diagnostico(), promesa(), solucion(), franja(), participa(), profundiza(), fuentes(), pie()])
    return PLANTILLA % comun(logo_href="#top", idx_list=idx_list, contenido=contenido, nav_links=nav_links("index"))

def construir_proyecto():
    contenido = avance() + rail() + proyecto_cap + resumen() + fin_pagina(T.t("historia-intro", "volver"), "proyecto") + fuentes() + pie()
    return PLANTILLA % comun(titulo=attr("Los proyectos · " + T.raw("sitio", "titulo")), logo_href="index.html",
                             idx_list=idx_list_otro, contenido=contenido, nav_links=nav_links("proyecto"))

def construir_agua():
    contenido = origen() + fin_pagina(T.t("actores", "volver"), "agua") + pie()
    return PLANTILLA % comun(titulo=attr("El agua del río · " + T.raw("sitio", "titulo")), logo_href="index.html",
                             idx_list=idx_list_otro, contenido=contenido, nav_links=nav_links("agua"))

def construir_actores():
    contenido = actores_section() + fin_pagina(T.t("actores", "volver"), "actores") + pie()
    return PLANTILLA % comun(titulo=attr("Actores · " + T.raw("sitio", "titulo")), logo_href="index.html",
                             idx_list=idx_list_otro, contenido=contenido, nav_links=nav_links("actores"))

def construir_historia():
    contenido = historia_section() + fin_pagina(T.t("historia-intro", "volver"), "historia") + pie()
    return PLANTILLA % comun(titulo=attr("Historia del río Tula · " + T.raw("sitio", "titulo")), logo_href="index.html",
                             idx_list=idx_list_otro, contenido=contenido, nav_links=nav_links("historia"))

def construir_datos():
    contenido = datos_section() + fin_pagina(T.t("datos", "volver")) + pie()
    return PLANTILLA % comun(titulo=attr("Datos abiertos · " + T.raw("sitio", "titulo")), logo_href="index.html",
                             idx_list=idx_list_otro, contenido=contenido, nav_links=nav_links("datos"))

try:
    page = construir()
    page_historia = construir_historia()
    page_proyecto = construir_proyecto()
    page_actores = construir_actores()
    page_agua = construir_agua()
    page_datos = construir_datos()
except TextosError as e:
    sys.exit("\nERROR EN LOS TEXTOS: %s\n(index.html no se modificó.)\n" % e)

open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8").write(page)
open(os.path.join(ROOT, "historia.html"), "w", encoding="utf-8").write(page_historia)
open(os.path.join(ROOT, "proyecto.html"), "w", encoding="utf-8").write(page_proyecto)
open(os.path.join(ROOT, "actores.html"), "w", encoding="utf-8").write(page_actores)
open(os.path.join(ROOT, "agua.html"), "w", encoding="utf-8").write(page_agua)
open(os.path.join(ROOT, "datos.html"), "w", encoding="utf-8").write(page_datos)

# ─── LEEME de fotos ────────────────────────────────────────────────────────
rows = "\n".join("| `img/fotos/%s/1_<pie de foto>.jpg` |" % s for s in SECCIONES_FOTOS)
leeme = """# Fotos

Una carpeta por sección. Dentro, un archivo por foto: `<orden>_<pie de foto>.jpg`
(el pie de foto es el nombre del archivo; se muestra tal cual en el sitio).

Ejemplo: `img/fotos/inundaciones-1/1_Obra de estabilización con gaviones en El Chamizal - agosto 2026.jpg`

Formatos admitidos: jpg, jpeg, png, webp. Si una carpeta no existe o está vacía,
se muestra un marcador con la ruta esperada.

## Carpetas esperadas

%s

Este archivo se genera automáticamente; no editar a mano.
""" % rows
os.makedirs(FOTOS_DIR, exist_ok=True)
open(os.path.join(FOTOS_DIR, "LEEME.md"), "w", encoding="utf-8").write(leeme)
print("index.html:", len(page) // 1024, "KB ·", len(SECCIONES_FOTOS), "secciones con carrusel")

