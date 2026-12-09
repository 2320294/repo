"""Link que abre o projeto direto na Visualização 3D (usado no QR Code do PDF)."""

import os
from urllib.parse import quote

# Endereço público do app (pode ser trocado em st.secrets["app"]["url"] ou na
# variável de ambiente AUTOELETRICA_URL, sem alterar o código).
URL_APP_PADRAO = "https://2320294.streamlit.app"


def url_base_app():
    base = ""
    try:
        import streamlit as st
        base = str((st.secrets.get("app", {}) or {}).get("url", "") or "")
    except Exception:
        base = ""
    base = base or os.environ.get("AUTOELETRICA_URL", "") or URL_APP_PADRAO
    return base.rstrip("/")


def montar_url_3d(projeto_id, base=None):
    """URL que abre o projeto `projeto_id` na Etapa 8 (Visualização 3D)."""
    if projeto_id is None or str(projeto_id).strip() == "":
        return None
    return f"{(base or url_base_app()).rstrip('/')}/?p={quote(str(projeto_id), safe='')}&v=3d"


def ler_alvo_3d(query_params):
    """(projeto_id, visao) pedidos na URL; None se a URL não pede um projeto."""
    try:
        pid = query_params.get("p")
        visao = query_params.get("v")
    except Exception:
        return None
    if isinstance(pid, (list, tuple)):
        pid = pid[0] if pid else None
    if isinstance(visao, (list, tuple)):
        visao = visao[0] if visao else None
    if not pid:
        return None
    return str(pid), str(visao or "3d")
