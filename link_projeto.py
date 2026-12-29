"""Link público de leitura da Visualização 3D (usado no QR Code do PDF).

O link abre a 3D do projeto SEM login, para quem recebe o PDF (ex.: o eletricista na
obra). Ele leva o id do projeto e uma assinatura (HMAC) calculada no servidor: sem a
assinatura correta o link não abre, então não dá para "adivinhar" a 3D de outro
projeto trocando o id. A página pública é somente leitura e mostra apenas a 3D.
"""

import hashlib
import hmac
import os
from urllib.parse import quote

# Endereço público do app (pode ser trocado em st.secrets["app"]["url"] ou na
# variável de ambiente AUTOELETRICA_URL, sem alterar o código).
URL_APP_PADRAO = "https://2320294.streamlit.app"
TAMANHO_ASSINATURA = 20          # caracteres hexadecimais (80 bits)


def url_base_app():
    base = ""
    try:
        import streamlit as st
        base = str((st.secrets.get("app", {}) or {}).get("url", "") or "")
    except Exception:
        base = ""
    base = base or os.environ.get("AUTOELETRICA_URL", "") or URL_APP_PADRAO
    return base.rstrip("/")


def _segredo_links():
    """Segredo do servidor usado para assinar os links.

    Usa st.secrets["app"]["segredo_links"], se existir; senão deriva da chave do
    Supabase (que só o servidor conhece).
    """
    try:
        import streamlit as st
        segredo = str((st.secrets.get("app", {}) or {}).get("segredo_links", "") or "")
        if segredo:
            return segredo.encode("utf-8")
        chave = str((st.secrets.get("supabase", {}) or {}).get("key", "") or "")
        if chave:
            return ("autoeletrica-link-3d|" + chave).encode("utf-8")
    except Exception:
        pass
    chave = os.environ.get("AUTOELETRICA_SEGREDO_LINKS", "") or os.environ.get("SUPABASE_KEY", "")
    return ("autoeletrica-link-3d|" + chave).encode("utf-8")


def assinar_projeto(projeto_id, segredo=None):
    """Assinatura do link público do projeto `projeto_id`."""
    chave = segredo if segredo is not None else _segredo_links()
    if isinstance(chave, str):
        chave = chave.encode("utf-8")
    msg = f"3d|{projeto_id}".encode("utf-8")
    return hmac.new(chave, msg, hashlib.sha256).hexdigest()[:TAMANHO_ASSINATURA]


def assinatura_valida(projeto_id, assinatura, segredo=None):
    if projeto_id is None or not assinatura:
        return False
    return hmac.compare_digest(assinar_projeto(projeto_id, segredo), str(assinatura).strip().lower())


def montar_url_3d(projeto_id, base=None, segredo=None):
    """URL pública (sem login) da Visualização 3D do projeto `projeto_id`."""
    if projeto_id is None or str(projeto_id).strip() == "":
        return None
    raiz = (base or url_base_app()).rstrip("/")
    return (f"{raiz}/?p={quote(str(projeto_id), safe='')}"
            f"&s={assinar_projeto(projeto_id, segredo)}&v=3d")


def _um_valor(valor):
    if isinstance(valor, (list, tuple)):
        valor = valor[0] if valor else None
    return None if valor is None else str(valor)


def ler_alvo_publico(query_params):
    """(projeto_id, assinatura) se a URL é um link público assinado; senão None."""
    try:
        pid = _um_valor(query_params.get("p"))
        sig = _um_valor(query_params.get("s"))
    except Exception:
        return None
    if pid and sig:
        return pid, sig
    return None


def ler_alvo_3d(query_params):
    """(projeto_id, visao) pedidos na URL SEM assinatura (exige login); None se não há pedido."""
    try:
        pid = _um_valor(query_params.get("p"))
        sig = _um_valor(query_params.get("s"))
        visao = _um_valor(query_params.get("v"))
    except Exception:
        return None
    if not pid or sig:
        return None
    return pid, str(visao or "3d")
