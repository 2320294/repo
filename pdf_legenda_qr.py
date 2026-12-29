"""Legenda de símbolos e QR Code da Prancha 1 do PDF do projeto.

- Legenda de símbolos: mostra só os símbolos que aparecem na planta deste
  projeto (detectados no DXF); desenhada com primitivas do Matplotlib.
- QR Code: aponta para o link que abre o projeto na Visualização 3D.

Somente apresentação: o DXF não é alterado.
"""

import math
import textwrap

PAGINA_LARGURA_IN = 16.535433
PAGINA_ALTURA_IN = 11.692913
AREA_TRIANGULO_CHEIO_M2 = 0.5 * 0.15 * 0.15          # triângulo da tomada (15 x 15 cm)
LIMITE_CHEIO_MEIO_M2 = 0.75 * AREA_TRIANGULO_CHEIO_M2


def _area_pontos(pts):
    if len(pts) < 3:
        return 0.0
    a = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def detectar_simbolos(msp, regiao_planta=None):
    """Quais símbolos aparecem na planta: dicionário de bandeiras.

    Usa só a geometria/camadas do DXF (triângulos de tomada, sólidos, círculos de
    interruptor, camadas de luz e roteamento). Em caso de falha, assume o conjunto
    padrão para a legenda nunca ficar vazia.
    """
    padrao = {"luz": True, "interruptor": True, "tug": True, "tug_molhado": False,
              "tue": True, "qdc": True, "eletroduto": True, "trecho": True}
    try:
        x0, y0, x1, y1 = regiao_planta if regiao_planta else (-1e18, -1e18, 1e18, 1e18)

        def dentro(pt):
            return x0 <= pt[0] <= x1 and y0 <= pt[1] <= y1

        achou = {k: False for k in padrao}
        triangulos = cheios = meios = 0
        for ent in msp:
            layer = str(getattr(ent.dxf, "layer", "") or "").upper()
            if not layer.startswith("PROJ_ELETRICA"):
                continue
            kind = ent.dxftype()
            if layer == "PROJ_ELETRICA_LUZ":
                achou["luz"] = True
            elif layer == "PROJ_ELETRICA_INTERRUPTOR" and kind == "CIRCLE":
                achou["interruptor"] = True
            elif layer == "PROJ_ELETRICA_ROTEAMENTO":
                achou["eletroduto"] = True
            elif layer == "PROJ_ELETRICA_ROTEAMENTO_TEXTO":
                achou["trecho"] = True
            if layer.startswith(("PROJ_ELETRICA_QDC", "PROJ_ELETRICA_UNIFILAR", "PROJ_ELETRICA_DIMENS")):
                continue
            try:
                if kind == "LWPOLYLINE":
                    pts = [(float(p[0]), float(p[1])) for p in ent.get_points("xy")]
                    if len(pts) > 1 and pts[0] == pts[-1]:
                        pts = pts[:-1]
                    if len(pts) == 3 and dentro(pts[0]) and _area_pontos(pts) < 0.03:
                        triangulos += 1
                elif kind == "SOLID":
                    v = [ent.dxf.vtx0, ent.dxf.vtx1, ent.dxf.vtx2]
                    pts = [(float(p.x), float(p.y)) for p in v]
                    if dentro(pts[0]) and _area_pontos(pts) < 0.03:
                        if _area_pontos(pts) >= LIMITE_CHEIO_MEIO_M2:
                            cheios += 1
                        else:
                            meios += 1
            except Exception:
                continue
        if not any(achou.values()) and triangulos == 0:
            return padrao
        resultado = dict(padrao)
        for k in ("luz", "interruptor", "eletroduto", "trecho"):
            resultado[k] = achou[k]
        resultado["tue"] = cheios > 0
        resultado["tug_molhado"] = meios > 0
        resultado["tug"] = (triangulos - cheios - meios) > 0
        resultado["qdc"] = True     # todo projeto tem QDC
        return resultado
    except Exception:
        return padrao


# ----------------------------------------------------------------------------
# Símbolos (unidade do desenho = mm da folha; k = fator de escala do símbolo)
# ----------------------------------------------------------------------------
def _sym_luz(ax, cx, cy, k=1.0):
    from matplotlib.patches import Circle
    r = 5.0 * k
    ax.add_patch(Circle((cx, cy), r, fill=False, lw=0.7, ec="black"))
    ax.plot([cx - r, cx + r], [cy, cy], color="black", lw=0.6)
    ax.plot([cx, cx], [cy, cy - r], color="black", lw=0.6)
    ax.text(cx, cy + 2.4 * k, "100W", fontsize=4.4 * k, ha="center", va="center")
    ax.text(cx - 2.5 * k, cy - 2.6 * k, "a", fontsize=4.6 * k, ha="center", va="center")
    ax.text(cx + 2.6 * k, cy - 2.6 * k, "-1-", fontsize=4.0 * k, ha="center", va="center")


def _sym_interruptor(ax, cx, cy, k=1.0):
    from matplotlib.patches import Circle
    ax.add_patch(Circle((cx - 1.5 * k, cy), 1.4 * k, fill=False, lw=0.7, ec="black"))
    ax.plot([cx - 0.5 * k, cx + 3.2 * k], [cy + 1.0 * k, cy + 3.6 * k], color="black", lw=0.6)
    ax.text(cx + 1.6 * k, cy - 2.4 * k, "a", fontsize=5.0 * k, ha="center", va="center")


def _triangulo(ax, cx, cy, k=1.0, preenchido=False, metade=False):
    from matplotlib.patches import Polygon
    pts = [(cx - 3.6 * k, cy + 3.3 * k), (cx - 3.6 * k, cy - 3.3 * k), (cx + 3.6 * k, cy)]
    ax.add_patch(Polygon(pts, closed=True, fill=False, lw=0.7, ec="black"))
    if preenchido:
        ax.add_patch(Polygon(pts, closed=True, fill=True, fc="black", ec="black", lw=0.7))
    elif metade:
        ax.add_patch(Polygon([(cx - 3.6 * k, cy + 3.3 * k), (cx - 3.6 * k, cy), (cx + 3.6 * k, cy)],
                             closed=True, fill=True, fc="black", ec="black", lw=0.7))
    ax.plot([cx - 5.6 * k, cx - 3.6 * k], [cy, cy], color="black", lw=0.9)      # traço embutido na parede


def _sym_tug(ax, cx, cy, k=1.0):
    _triangulo(ax, cx, cy, k)
    ax.text(cx + 4.4 * k, cy + 3.4 * k, "-4-", fontsize=4.2 * k, ha="left", va="center")


def _sym_tug_molhado(ax, cx, cy, k=1.0):
    _triangulo(ax, cx, cy, k, metade=True)
    ax.text(cx + 4.4 * k, cy + 3.4 * k, "-4-", fontsize=4.2 * k, ha="left", va="center")


def _sym_tue(ax, cx, cy, k=1.0):
    _triangulo(ax, cx, cy, k, preenchido=True)
    ax.text(cx + 4.4 * k, cy + 3.4 * k, "-6-", fontsize=4.2 * k, ha="left", va="center")
    ax.text(cx - 0.4 * k, cy - 5.0 * k, "1200W", fontsize=3.6 * k, ha="center", va="center")


def _sym_qdc(ax, cx, cy, k=1.0):
    from matplotlib.patches import Rectangle
    ax.add_patch(Rectangle((cx - 5.5 * k, cy - 1.7 * k), 11.0 * k, 3.4 * k, fill=True, fc="black",
                           ec="black", lw=0.5))


def _sym_eletroduto(ax, cx, cy, k=1.0):
    xs, ys = [], []
    for i in range(21):
        t = i / 20.0
        x = (1 - t) ** 2 * (cx - 6.5 * k) + 2 * (1 - t) * t * cx + t ** 2 * (cx + 6.5 * k)
        y = (1 - t) ** 2 * (cy - 2.5 * k) + 2 * (1 - t) * t * (cy + 4.5 * k) + t ** 2 * (cy - 2.5 * k)
        xs.append(x)
        ys.append(y)
    ax.plot(xs, ys, color="black", lw=0.8)


def _sym_trecho(ax, cx, cy, k=1.0):
    from matplotlib.patches import Circle
    ax.add_patch(Circle((cx, cy), 2.6 * k, fill=False, lw=0.7, ec="black"))
    ax.text(cx, cy, "7", fontsize=5.0 * k, ha="center", va="center")


# (chave, função de desenho, rótulo curto)
_ITENS = (
    ("luz", _sym_luz, "Ponto de iluminação"),
    ("interruptor", _sym_interruptor, "Interruptor"),
    ("tug", _sym_tug, "Tomada de uso geral (TUG)"),
    ("tug_molhado", _sym_tug_molhado, "Tomada em ambiente molhado"),
    ("tue", _sym_tue, "Tomada de uso específico (TUE)"),
    ("qdc", _sym_qdc, "Quadro de distribuição (QDC)"),
    ("eletroduto", _sym_eletroduto, "Eletroduto"),
    ("trecho", _sym_trecho, "Nº do trecho (legenda de fiação)"),
)
_NOTA = "Letra: comando  |  -n-: circuito  |  W: potência"


def desenhar_legenda_simbolos(fig, rect, flags):
    """Desenha a LEGENDA DE SÍMBOLOS em `rect` (fração da figura), em 2 colunas.

    Pensada para a coluna lateral, logo acima da legenda de fiação e com a mesma
    largura. Devolve os rótulos dos itens usados.
    """
    ax = fig.add_axes(rect)
    ax.set_axis_off()
    largura_mm = rect[2] * PAGINA_LARGURA_IN * 25.4
    altura_mm = rect[3] * PAGINA_ALTURA_IN * 25.4
    ax.set_xlim(0, largura_mm)
    ax.set_ylim(0, altura_mm)
    ax.set_aspect("equal", adjustable="box")
    from matplotlib.patches import Rectangle
    ax.add_patch(Rectangle((0, 0), largura_mm, altura_mm, fill=False, lw=0.7, ec="black"))
    ax.text(largura_mm / 2.0, altura_mm - 3.3, "LEGENDA DE SÍMBOLOS", fontsize=6.8,
            fontweight="bold", ha="center", va="center")
    ax.plot([0, largura_mm], [altura_mm - 6.4, altura_mm - 6.4], color="black", lw=0.5)
    itens = [(f, r) for chave, f, r in _ITENS if flags.get(chave)]
    if not itens:
        return []
    colunas = 2
    linhas = int(math.ceil(len(itens) / float(colunas)))
    area_topo = altura_mm - 7.0
    area_base = 5.2                       # reserva a linha da nota
    alt_linha = (area_topo - area_base) / max(linhas, 1)
    larg_col = largura_mm / colunas
    k = 0.8
    quebra = max(13, int((larg_col - 16.3) / 1.02))
    for i, (desenho, rotulo) in enumerate(itens):
        col, lin = i % colunas, i // colunas
        x0 = col * larg_col
        yc = area_topo - alt_linha * (lin + 0.5)
        desenho(ax, x0 + 7.6, yc, k)
        ax.text(x0 + 15.2, yc, "\n".join(textwrap.wrap(rotulo, quebra)), fontsize=5.5,
                ha="left", va="center", linespacing=1.1)
    ax.plot([0, largura_mm], [area_base, area_base], color="black", lw=0.5)
    ax.text(largura_mm / 2.0, area_base / 2.0, _NOTA, fontsize=4.8, ha="center", va="center")
    return [r for _, r in itens]


def desenhar_qr(fig, url, lado_in=1.25, direita=0.955, base=0.075,
                legenda=("Visualização 3D do projeto", "Escaneie o QR Code")):
    """Desenha o QR Code de `url` no canto inferior direito; devolve a matriz usada."""
    import numpy as np
    from qr_simples import gerar_matriz_qr
    matriz = gerar_matriz_qr(url, "M")
    n = len(matriz)
    borda = 2        # zona silenciosa extra além do fundo branco da folha
    arr = np.ones((n + 2 * borda, n + 2 * borda))
    for y in range(n):
        for x in range(n):
            if matriz[y][x]:
                arr[y + borda, x + borda] = 0.0
    w = lado_in / PAGINA_LARGURA_IN
    h = lado_in / PAGINA_ALTURA_IN
    ax = fig.add_axes([direita - w, base, w, h])
    ax.imshow(arr, cmap="gray", vmin=0.0, vmax=1.0, interpolation="nearest", aspect="equal")
    ax.set_axis_off()
    cx = direita - w / 2.0
    fig.text(cx, base - 0.008, legenda[0], fontsize=6.4, ha="center", va="top", fontweight="bold")
    fig.text(cx, base - 0.0225, legenda[1], fontsize=6.0, ha="center", va="top")
    return matriz
