import pytest
from keyring.errors import KeyringError
from PySide6.QtWidgets import QApplication

from app import config, configuracoes, segredos
from app.assistente import MODELO_PESADO_DA_NVIDIA, Assistente, primeira_execucao
from app.janela import Janela

CHAVE = "nvapi-abcdefghij1234567890"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def aberto(app):
    dialogo = Assistente(config.padrao())
    yield dialogo
    dialogo.reject()


def ate_o_fim(dialogo):
    for _ in range(dialogo.paginas.count()):
        dialogo.avancar()


def test_so_aparece_sem_config_json():
    assert primeira_execucao()
    config.salvar(config.padrao())
    assert not primeira_execucao()


def test_concluir_grava_a_chave_nos_dois_perfis(aberto):
    aberto.chave.setText(CHAVE)
    ate_o_fim(aberto)

    salvo = config.carregar()
    assert aberto.concluiu
    assert [segredos.obter_chave(p)[0] for p in salvo.perfis.values()] == [CHAVE, CHAVE]
    assert salvo.perfis["pesado"].modelo == MODELO_PESADO_DA_NVIDIA
    assert salvo.perfis["rapido"].modelo == config.MODELO_RAPIDO
    assert CHAVE not in config.caminho().read_text(encoding="utf-8")


def test_fechar_no_meio_nao_grava_nada(aberto, cofre):
    aberto.chave.setText(CHAVE)
    aberto.avancar()
    aberto.avancar()
    aberto.reject()
    assert cofre.senhas == {}
    assert primeira_execucao()


def test_pular_grava_os_padroes_e_nenhuma_chave(aberto, cofre):
    aberto.chave.setText(CHAVE)
    aberto.pular()
    assert not aberto.concluiu
    assert cofre.senhas == {}
    assert config.carregar() == config.padrao()


def test_trocar_de_provedor_descarta_a_chave_digitada(aberto):
    aberto.chave.setText(CHAVE)
    aberto.provedor.setCurrentIndex(1)
    assert aberto.chave.text() == ""
    assert not aberto.modelo_de_teste.isHidden()


def test_url_editada_para_outro_host_descarta_a_chave(aberto):
    aberto.provedor.setCurrentIndex(2)
    aberto.url.setText("https://um.test/v1")
    aberto.chave.setText(CHAVE)
    aberto.url.setText("https://outro.test/v1")
    assert aberto.chave.text() == ""


def test_provedor_local_exige_modelo_nos_dois_perfis(aberto):
    aberto.provedor.setCurrentIndex(1)
    aberto.avancar()
    aberto.avancar()
    aberto.avancar()  # sem modelo, não sai dos perfis
    assert aberto.paginas.currentIndex() == 2

    aberto.avancar()
    aberto.paginas.setCurrentIndex(1)
    aberto.modelo_de_teste.setText("llama")
    aberto.avancar()
    assert [c.currentText() for c in aberto.modelos.values()] == ["llama", "llama"]


def test_url_invalida_nao_avanca(aberto):
    aberto.avancar()
    aberto.provedor.setCurrentIndex(2)
    aberto.avancar()
    assert aberto.paginas.currentIndex() == 1
    assert aberto.estado.text().startswith("✖")


def test_falha_no_cofre_mantem_o_assistente(aberto, monkeypatch):
    def falhar(*_):
        raise KeyringError("sem cofre")

    monkeypatch.setattr(segredos, "salvar_chave", falhar)
    aberto.chave.setText(CHAVE)
    ate_o_fim(aberto)
    assert not aberto.concluiu
    assert primeira_execucao()


def test_fechar_durante_o_teste_espera_a_thread(aberto, monkeypatch):
    testados = []
    monkeypatch.setattr(configuracoes, "testar_conexao", lambda *a: testados.append(a))
    aberto.chave.setText(CHAVE)
    aberto.testar()
    aberto.reject()
    assert aberto.teste.isFinished()
    assert testados[0][1] == CHAVE


def test_saudacao_nao_vai_para_o_modelo(app):
    janela = Janela()
    janela.saudar()
    mensagem = janela.historico.mensagens[-1]
    assert not mensagem["enviar"]
    for exemplo in ("abrir calculadora", "listar arquivos", "pesquisar"):
        assert exemplo in mensagem["content"]
    janela.close()
