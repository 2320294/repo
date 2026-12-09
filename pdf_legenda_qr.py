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
# Símbolos (unidade do desenho = mm da folha)
# ----------------------------------------------------------------------------
def _sym_luz(ax, cx, cy):
    from matplotlib.patches import Circle
    ax.add_patch(Circle((cx, cy), 5.0, fill=False, lw=0.7, ec="black"))
    ax.plot([cx - 5, cx + 5], [cy, cy], color="black", lw=0.6)
    ax.plot([cx, cx], [cy, cy - 5], color="black", lw=0.6)
    ax.text(cx, cy + 2.4, "100W", fontsize=4.4, ha="center", va="center")
    ax.text(cx - 2.5, cy - 2.6, "a", fontsize=4.6, ha="center", va="center")
    ax.text(cx + 2.6, cy - 2.6, "-1-", fontsize=4.0, ha="center", va="center")


def _sym_interruptor(ax, cx, cy):
    from matplotlib.patches import Circle
    ax.add_patch(Circle((cx - 1.5, cy), 1.4, fill=False, lw=0.7, ec="black"))
    ax.plot([cx - 0.5, cx + 3.2], [cy + 1.0, cy + 3.6], color="black", lw=0.6)
    ax.text(cx + 1.6, cy - 2.4, "a", fontsize=5.0, ha="center", va="center")


def _triangulo(ax, cx, cy, preenchido=False, metade=False):
    from matplotlib.patches import Polygon
    pts = [(cx - 3.6, cy + 3.3), (cx - 3.6, cy - 3.3), (cx + 3.6, cy)]
    ax.add_patch(Polygon(pts, closed=True, fill=False, lw=0.7, ec="black"))
    if preenchido:
        ax.add_patch(Polygon(pts, closed=True, fill=True, fc="black", ec="black", lw=0.7))
    elif metade:
        ax.add_patch(Polygon([(cx - 3.6, cy + 3.3), (cx - 3.6, cy), (cx + 3.6, cy)], closed=True,
                             fill=True, fc="black", ec="black", lw=0.7))
    ax.plot([cx - 5.6, cx - 3.6], [cy, cy], color="black", lw=0.9)      # traço embutido na parede


def _sym_tug(ax, cx, cy):
    _triangulo(ax, cx, cy)
    ax.text(cx + 4.6, cy + 3.4, "-4-", fontsize=4.2, ha="left", va="center")


def _sym_tug_molhado(ax, cx, cy):
    _triangulo(ax, cx, cy, metade=True)
    ax.text(cx + 4.6, cy + 3.4, "-4-", fontsize=4.2, ha="left", va="center")


def _sym_tue(ax, cx, cy):
    _triangulo(ax, cx, cy, preenchido=True)
    ax.text(cx + 4.6, cy + 3.4, "-6-", fontsize=4.2, ha="left", va="center")
    ax.text(cx + 4.6, cy - 3.0, "1200W", fontsize=3.8, ha="left", va="center")


def _sym_qdc(ax, cx, cy):
    from matplotlib.patches import Rectangle
    ax.add_patch(Rectangle((cx - 5.5, cy - 1.7), 11.0, 3.4, fill=True, fc="black", ec="black", lw=0.5))


def _sym_eletroduto(ax, cx, cy):
    xs, ys = [], []
    for i in range(21):
        t = i / 20.0
        x = (1 - t) ** 2 * (cx - 6.5) + 2 * (1 - t) * t * cx + t ** 2 * (cx + 6.5)
        y = (1 - t) ** 2 * (cy - 2.5) + 2 * (1 - t) * t * (cy + 4.5) + t ** 2 * (cy - 2.5)
        xs.append(x)
        ys.append(y)
    ax.plot(xs, ys, color="black", lw=0.8)


def _sym_trecho(ax, cx, cy):
    from matplotlib.patches import Circle
    ax.add_patch(Circle((cx, cy), 2.6, fill=False, lw=0.7, ec="black"))
    ax.text(cx, cy, "7", fontsize=5.0, ha="center", va="center")


_ITENS = (
    ("luz", _sym_luz, "Ponto de iluminação (potência, comando e circuito)"),
    ("interruptor", _sym_interruptor, "Interruptor (a, b, c… = comando)"),
    ("tug", _sym_tug, "Tomada de uso geral – TUG (-n- = circuito)"),
    ("tug_molhado", _sym_tug_molhado, "Tomada em ambiente molhado"),
    ("tue", _sym_tue, "Tomada de uso específico – TUE (potência indicada)"),
    ("qdc", _sym_qdc, "Quadro de distribuição (QDC)"),
    ("eletroduto", _sym_eletroduto, "Eletroduto (percurso dos condutores)"),
    ("trecho", _sym_trecho, "Nº do trecho (ver legenda de fiação)"),
)


def desenhar_legenda_simbolos(fig, rect, flags):
    """Desenha a LEGENDA DE SÍMBOLOS em `rect` (fração da figura); devolve os itens usados."""
    ax = fig.add_axes(rect)
    ax.set_axis_off()
    largura_mm = rect[2] * PAGINA_LARGURA_IN * 25.4
    altura_mm = rect[3] * PAGINA_ALTURA_IN * 25.4
    ax.set_xlim(0, largura_mm)
    ax.set_ylim(0, altura_mm)
    ax.set_aspect("equal", adjustable="box")
    from matplotlib.patches import Rectangle
    ax.add_patch(Rectangle((0, 0), largura_mm, altura_mm, fill=False, lw=0.7, ec="black"))
    ax.text(3.0, altura_mm - 3.4, "LEGENDA DE SÍMBOLOS", fontsize=7.2, fontweight="bold",
            ha="left", va="center")
    itens = [(f, r) for chave, f, r in _ITENS if flags.get(chave)]
    if not itens:
        return []
    colunas = 4 if len(itens) <= 8 else 5
    linhas = int(math.ceil(len(itens) / float(colunas)))
    area_topo = altura_mm - 7.0
    alt_linha = area_topo / max(linhas, 2)
    larg_col = (largura_mm - 4.0) / colunas
    quebra = max(24, int(larg_col / 1.55) - 13)
    for i, (desenho, rotulo) in enumerate(itens):
        col, lin = i % colunas, i // colunas
        x0 = 3.0 + col * larg_col
        yc = area_topo - alt_linha * (lin + 0.5)
        desenho(ax, x0 + 8.0, yc)
        ax.text(x0 + 19.0, yc, "\n".join(textwrap.wrap(rotulo, quebra)), fontsize=6.3,
                ha="left", va="center", linespacing=1.15)
    return [r for _, r in itens]


def desenhar_qr(fig, url, lado_in=1.15, direita=0.955, base=0.0925,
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
    fig.text(cx, base - 0.010, legenda[0], fontsize=6.4, ha="center", va="top", fontweight="bold")
    fig.text(cx, base - 0.0245, legenda[1], fontsize=6.0, ha="center", va="top")
    return matriz
