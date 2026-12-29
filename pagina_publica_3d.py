"""Página pública (sem login) da Visualização 3D, aberta pelo QR Code do PDF.

Somente leitura. Mostra apenas a 3D do projeto, com os dados salvos na ÚLTIMA
geração do CAD (a cada geração a 3D é atualizada e o mesmo link passa a mostrar
a versão nova). O acesso exige a assinatura do link (link_projeto), conferida
no servidor.
"""

import streamlit as st

from link_projeto import assinatura_valida
from database import carregar_modelo_3d_publico
from visualizacao_3d import ler_snapshot, renderizar_visualizacao_3d
from tema_sistema import aplicar_tema_sistema

_CSS_PUBLICO = """
<style>
[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="collapsedControl"] { display: none !important; }
[data-testid="stMain"] .block-container { padding-top: 1.2rem; max-width: 1200px; }
</style>
"""


def _mensagem(texto):
    st.markdown(_CSS_PUBLICO, unsafe_allow_html=True)
    st.warning(texto)


def renderizar_pagina_publica_3d(projeto_id, assinatura):
    aplicar_tema_sistema()
    st.markdown(_CSS_PUBLICO, unsafe_allow_html=True)

    if not assinatura_valida(projeto_id, assinatura):
        _mensagem("Link inválido ou alterado. Use o QR Code do PDF original do projeto.")
        return

    try:
        nome, b64 = carregar_modelo_3d_publico(projeto_id)
    except Exception:
        _mensagem("Não foi possível carregar o projeto agora. Tente novamente em instantes.")
        return

    modelo = ler_snapshot(b64) if b64 else None
    if not nome or modelo is None:
        _mensagem("Este projeto ainda não tem visualização 3D disponível. "
                  "Peça ao responsável o PDF atualizado do projeto.")
        return

    st.markdown(f"### Projeto elétrico — {nome}")
    st.caption("Visualização 3D somente leitura. Mostra a última versão gerada do projeto "
               "(atualizada automaticamente a cada nova geração).")
    renderizar_visualizacao_3d(snapshot=modelo, altura=620)
