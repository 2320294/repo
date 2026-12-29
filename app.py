import streamlit as st
import streamlit.components.v1 as components

from config import (
    configurar_pagina,
    obter_supabase,
)

from auth import (
    inicializar_estado_sessao,
    renderizar_pagina_login,
    fazer_logout,
    sincronizar_login_google,
)

from projetos import renderizar_gerenciador_projetos, _ativar_projeto_selecionado
from link_projeto import ler_alvo_3d, ler_alvo_publico
from database import projeto_por_id
from painel import renderizar_painel_principal
from tema_login import aplicar_fundo_login
from tema_sistema import (
    aplicar_tema_sistema,
    renderizar_cartao_usuario,
    titulo_secao,
    reservar_container_navegacao,
    container_rodape_sair,
    renderizar_botao_recolher,
    renderizar_botao_obras_recolhido,
    renderizar_botao_tema,
    menu_recolhido,
    container_obras,
    container_admin,
)
from versao import VERSAO_SISTEMA
from admin_normativos import usuario_e_admin, renderizar_admin_normativos


# ============================================================
# CONFIGURAÇÃO INICIAL
# ============================================================

configurar_pagina()

# 13.6.377 — link PÚBLICO da 3D (QR Code do PDF): abre sem login, somente leitura.
_alvo_publico = ler_alvo_publico(st.query_params)
if _alvo_publico:
    from pagina_publica_3d import renderizar_pagina_publica_3d
    renderizar_pagina_publica_3d(*_alvo_publico)
    st.stop()

# 13.6.376 — link do QR Code do PDF (?p=<id do projeto>&v=3d): guardado já na entrada,
# antes do login, para abrir o projeto na Visualização 3D logo depois de entrar.
_alvo_qr = ler_alvo_3d(st.query_params)
if _alvo_qr and st.session_state.get("_alvo_qr_ultimo") != _alvo_qr:
    st.session_state["_alvo_qr_pendente"] = _alvo_qr
    st.session_state["_alvo_qr_ultimo"] = _alvo_qr

inicializar_estado_sessao()
sincronizar_login_google()


# ============================================================
# TESTA CONEXÃO COM SUPABASE
# ============================================================

try:
    obter_supabase()
except Exception as e:
    st.error(f":material/error: Não foi possível conectar ao Supabase: {e}")
    st.stop()


# ============================================================
# TELA DE LOGIN
# ============================================================

if not st.session_state.logged_in:
    aplicar_fundo_login()
    renderizar_pagina_login()
    st.stop()


# ============================================================
# SISTEMA APÓS LOGIN
# ============================================================

# Projeto pedido pelo QR Code: seleciona e abre a Etapa 8 (Visualização 3D).
_alvo_pendente = st.session_state.pop("_alvo_qr_pendente", None)
if _alvo_pendente:
    _id_qr, _visao_qr = _alvo_pendente
    try:
        _projeto_qr = projeto_por_id(st.session_state.user_email, _id_qr)
    except Exception:
        _projeto_qr = None
    if _projeto_qr:
        _nome_qr = _projeto_qr.get("nome_projeto")
        st.session_state["selectbox_projeto_ativo"] = _nome_qr
        _ativar_projeto_selecionado()
        if _visao_qr == "3d":
            st.session_state[f"fase8_16_{_nome_qr}_etapa_ativa"] = "🧊 Visualização 3D"
    else:
        st.session_state["_aviso_qr"] = (
            "O projeto do QR Code não foi encontrado nesta conta. "
            "Entre com a conta que gerou o projeto."
        )
    try:
        st.query_params.clear()
    except Exception:
        pass

aplicar_tema_sistema()

if st.session_state.get("_aviso_qr"):
    st.warning(st.session_state.pop("_aviso_qr"))

with st.sidebar:
    renderizar_cartao_usuario(
        st.session_state.user_name,
        st.session_state.user_email,
        VERSAO_SISTEMA,
    )
    renderizar_botao_recolher()

    # Navegação por etapas: o painel principal preenche este espaço.
    reservar_container_navegacao()

    # Com o menu recolhido, o Gerenciador de Obras fica oculto por CSS
    # (continua sendo renderizado) e um ícone de pasta reabre o menu.
    renderizar_botao_obras_recolhido()
    with container_obras():
        titulo_secao("Obras")
        renderizar_gerenciador_projetos()

    if usuario_e_admin(st.session_state.user_email):
        with container_admin():
            titulo_secao("Administração")
            st.session_state["admin_normativos_aberto"] = st.toggle(
                ":material/settings: Administração",
                value=bool(st.session_state.get("admin_normativos_aberto", False)),
                help="Cadastro e liberação de perfis normativos.",
            )

    titulo_secao("Conta")
    renderizar_botao_tema()
    with container_rodape_sair():
        if st.button(
            "Sair / Logout",
            icon=":material/logout:",
            help="Sair / Logout" if menu_recolhido() else None,
            use_container_width=True,
        ):
            fazer_logout()
            st.rerun()

# Rev.84 — quando o usuário troca o projeto no dropdown, o Streamlit
# rerenderiza a página, mas o navegador pode manter a posição vertical.
# Executamos o scroll depois da barra lateral já ter processado a troca.
if st.session_state.pop("rev84_scroll_topo_projeto", False):
    components.html(
        """
        <script>
        (function () {
            const doc = window.parent.document;

            const candidatos = [
                doc.querySelector('[data-testid="stMain"]'),
                doc.querySelector('[data-testid="stAppViewContainer"]'),
                doc.querySelector('section.main'),
                doc.scrollingElement,
                doc.documentElement,
                doc.body
            ];

            candidatos.forEach((el) => {
                if (!el) return;
                try {
                    el.scrollTo({top: 0, left: 0, behavior: 'instant'});
                } catch (e) {
                    try { el.scrollTop = 0; } catch (_) {}
                }
            });

            try {
                window.parent.scrollTo({top: 0, left: 0, behavior: 'instant'});
            } catch (e) {
                window.parent.scrollTo(0, 0);
            }
        })();
        </script>
        """,
        height=0,
        width=0,
    )

if usuario_e_admin(st.session_state.user_email) and st.session_state.get("admin_normativos_aberto", False):
    renderizar_admin_normativos(st.session_state.user_email)
else:
    renderizar_painel_principal()
