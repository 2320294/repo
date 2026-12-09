"""Gerador mínimo de QR Code (Modelo 2) em Python puro, sem dependências.

Usado para colocar no PDF do projeto o link que abre a visualização 3D.
Suporta modo byte (UTF-8), nível de correção de erro M (padrão) ou L, versões
1 a 10 (até 213 bytes em M / 271 bytes em L), com escolha automática da
versão e da máscara. A saída é uma matriz de booleanos (True = módulo escuro).
"""

# (dados totais, EC por bloco, blocos [(quantidade, dados por bloco), ...])
_TABELA = {
    "L": {
        1: (19, 7, [(1, 19)]), 2: (34, 10, [(1, 34)]), 3: (55, 15, [(1, 55)]),
        4: (80, 20, [(1, 80)]), 5: (108, 26, [(1, 108)]), 6: (136, 18, [(2, 68)]),
        7: (156, 20, [(2, 78)]), 8: (194, 24, [(2, 97)]), 9: (232, 30, [(2, 116)]),
        10: (274, 18, [(2, 68), (2, 69)]),
    },
    "M": {
        1: (16, 10, [(1, 16)]), 2: (28, 16, [(1, 28)]), 3: (44, 26, [(1, 44)]),
        4: (64, 18, [(2, 32)]), 5: (86, 24, [(2, 43)]), 6: (108, 16, [(4, 27)]),
        7: (124, 18, [(4, 31)]), 8: (154, 22, [(2, 38), (2, 39)]),
        9: (182, 22, [(3, 36), (2, 37)]), 10: (216, 26, [(4, 43), (1, 44)]),
    },
}
_BITS_NIVEL = {"L": 1, "M": 0}
_ALINHAMENTO = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
    7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}


def _gf_mult(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_divisor(grau):
    r = [0] * (grau - 1) + [1]
    raiz = 1
    for _ in range(grau):
        for j in range(grau):
            r[j] = _gf_mult(r[j], raiz)
            if j + 1 < grau:
                r[j] ^= r[j + 1]
        raiz = _gf_mult(raiz, 0x02)
    return r


def _rs_resto(dados, divisor):
    r = [0] * len(divisor)
    for b in dados:
        f = b ^ r.pop(0)
        r.append(0)
        for i, coef in enumerate(divisor):
            r[i] ^= _gf_mult(coef, f)
    return r


def _bch(valor, bits_total, gerador, bits_dados):
    resto = valor << (bits_total - bits_dados)
    for i in range(bits_dados - 1, -1, -1):
        if (resto >> (i + bits_total - bits_dados)) & 1:
            resto ^= gerador << i
    return (valor << (bits_total - bits_dados)) | (resto & ((1 << (bits_total - bits_dados)) - 1))


def _tamanho(versao):
    return 17 + 4 * versao


def _capacidade_bytes(versao, nivel):
    dados = _TABELA[nivel][versao][0]
    return dados - 2 - (1 if versao >= 10 else 0)  # modo(4) + contador(8/16) + terminador


def _codewords_dados(payload, versao, nivel):
    total = _TABELA[nivel][versao][0]
    bits = [0, 1, 0, 0]                                    # modo byte
    n = len(payload)
    for i in range((8 if versao < 10 else 16) - 1, -1, -1):
        bits.append((n >> i) & 1)
    for byte in payload:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)
    capacidade_bits = total * 8
    bits += [0] * min(4, capacidade_bits - len(bits))
    while len(bits) % 8:
        bits.append(0)
    cw = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = [0xEC, 0x11]
    k = 0
    while len(cw) < total:
        cw.append(pad[k % 2])
        k += 1
    return cw


def _intercalar(cw_dados, versao, nivel):
    _, ec_bloco, grupos = _TABELA[nivel][versao]
    blocos = []
    pos = 0
    for qtd, tam in grupos:
        for _ in range(qtd):
            blocos.append(cw_dados[pos:pos + tam])
            pos += tam
    divisor = _rs_divisor(ec_bloco)
    ecs = [_rs_resto(b, divisor) for b in blocos]
    saida = []
    for i in range(max(len(b) for b in blocos)):
        for b in blocos:
            if i < len(b):
                saida.append(b[i])
    for i in range(ec_bloco):
        for e in ecs:
            saida.append(e[i])
    return saida


class _Matriz:
    def __init__(self, versao):
        self.n = _tamanho(versao)
        self.versao = versao
        self.m = [[False] * self.n for _ in range(self.n)]
        self.func = [[False] * self.n for _ in range(self.n)]

    def _set(self, x, y, escuro, funcao=True):
        self.m[y][x] = escuro
        if funcao:
            self.func[y][x] = True

    def _localizador(self, cx, cy):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < self.n and 0 <= y < self.n:
                    d = max(abs(dx), abs(dy))
                    self._set(x, y, d not in (2, 4))

    def _alinhamento(self, cx, cy):
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                self._set(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)

    def padroes_funcao(self):
        n = self.n
        for i in range(n):
            self._set(6, i, i % 2 == 0)
            self._set(i, 6, i % 2 == 0)
        self._localizador(3, 3)
        self._localizador(n - 4, 3)
        self._localizador(3, n - 4)
        centros = _ALINHAMENTO[self.versao]
        for i, cy in enumerate(centros):
            for j, cx in enumerate(centros):
                if (i == 0 and j == 0) or (i == 0 and j == len(centros) - 1) or (i == len(centros) - 1 and j == 0):
                    continue
                self._alinhamento(cx, cy)
        self.formato(0, "M", reservar=True)
        if self.versao >= 7:
            self._versao_info()

    def _versao_info(self):
        bits = _bch(self.versao, 18, 0x1F25, 6)
        for i in range(18):
            b = (bits >> i) & 1 == 1
            a, c = self.n - 11 + i % 3, i // 3
            self._set(a, c, b)
            self._set(c, a, b)

    def formato(self, mascara, nivel, reservar=False):
        n = self.n
        dados = (_BITS_NIVEL[nivel] << 3) | mascara
        bits = _bch(dados, 15, 0x537, 5) ^ 0x5412
        if reservar:
            bits = 0

        def bit(i):
            return (bits >> i) & 1 == 1
        for i in range(0, 6):
            self._set(8, i, bit(i))
        self._set(8, 7, bit(6))
        self._set(8, 8, bit(7))
        self._set(7, 8, bit(8))
        for i in range(9, 15):
            self._set(14 - i, 8, bit(i))
        for i in range(0, 8):
            self._set(n - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self._set(8, n - 15 + i, bit(i))
        self._set(8, n - 8, True)   # módulo escuro fixo

    def desenhar_dados(self, codewords):
        n = self.n
        bits = []
        for cw in codewords:
            for i in range(7, -1, -1):
                bits.append((cw >> i) & 1 == 1)
        i = 0
        for direita in range(n - 1, 0, -2):
            if direita <= 6:
                direita -= 1
            for vert in range(n):
                for j in range(2):
                    x = direita - j
                    cima = ((direita + 1) & 2) == 0
                    y = (n - 1 - vert) if cima else vert
                    if not self.func[y][x] and i < len(bits):
                        self.m[y][x] = bits[i]
                        i += 1

    def aplicar_mascara(self, mascara):
        n = self.n
        for y in range(n):
            for x in range(n):
                if self.func[y][x]:
                    continue
                if mascara == 0:
                    inv = (x + y) % 2 == 0
                elif mascara == 1:
                    inv = y % 2 == 0
                elif mascara == 2:
                    inv = x % 3 == 0
                elif mascara == 3:
                    inv = (x + y) % 3 == 0
                elif mascara == 4:
                    inv = (x // 3 + y // 2) % 2 == 0
                elif mascara == 5:
                    inv = x * y % 2 + x * y % 3 == 0
                elif mascara == 6:
                    inv = (x * y % 2 + x * y % 3) % 2 == 0
                else:
                    inv = ((x + y) % 2 + x * y % 3) % 2 == 0
                if inv:
                    self.m[y][x] = not self.m[y][x]

    def penalidade(self):
        n, m = self.n, self.m
        total = 0
        for linhas in (m, [list(c) for c in zip(*m)]):
            for linha in linhas:
                seq = 1
                for i in range(1, n):
                    if linha[i] == linha[i - 1]:
                        seq += 1
                        if seq == 5:
                            total += 3
                        elif seq > 5:
                            total += 1
                    else:
                        seq = 1
                texto = "".join("1" if v else "0" for v in linha)
                total += 40 * (texto.count("10111010000") + texto.count("00001011101"))
        for y in range(n - 1):
            for x in range(n - 1):
                if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                    total += 3
        escuros = sum(1 for linha in m for v in linha if v)
        pct = escuros * 100 / (n * n)
        total += int(abs(pct - 50) // 5) * 10
        return total


def gerar_matriz_qr(texto, nivel="M", mascara_forcada=None):
    """Matriz (lista de listas de bool) do QR Code que codifica `texto` (UTF-8)."""
    payload = str(texto).encode("utf-8")
    for versao in range(1, 11):
        if len(payload) <= _capacidade_bytes(versao, nivel):
            break
    else:
        raise ValueError(f"Texto longo demais para este QR Code ({len(payload)} bytes).")
    cw = _intercalar(_codewords_dados(payload, versao, nivel), versao, nivel)
    base = _Matriz(versao)
    base.padroes_funcao()
    base.desenhar_dados(cw)
    melhor, melhor_pen = None, None
    for mascara in (range(8) if mascara_forcada is None else [mascara_forcada]):
        cand = _Matriz(versao)
        cand.func = [linha[:] for linha in base.func]
        cand.m = [linha[:] for linha in base.m]
        cand.aplicar_mascara(mascara)
        cand.formato(mascara, nivel)
        pen = cand.penalidade()
        if melhor_pen is None or pen < melhor_pen:
            melhor, melhor_pen = cand, pen
    return [linha[:] for linha in melhor.m]
