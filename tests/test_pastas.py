import os

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from app import config
from app import janela as modulo_janela
from app.janela import Janela
from app.skills import Contexto, Registro
from app.tools import ErroDeFerramenta, ForaDaPasta, arquivos


@pytest.fixture
def sistema(monkeypatch, tmp_path):
    """tmp_path fica dentro do AppData real: troca as pastas protegidas por uma de teste."""
    pasta = tmp_path / "sistema" / "dados"
    pasta.mkdir(parents=True)
    monkeypatch.setattr(arquivos, "_protegidas", lambda: [pasta.resolve()])
    return pasta


@pytest.fixture
def extra(tmp_path, sistema):
    pasta = tmp_path / "projetos"
    pasta.mkdir()
    ajustes = config.padrao()
    ajustes.pastas_extras = (str(pasta),)
    config.salvar(ajustes)
    return pasta


@pytest.fixture
def app_qt():
    return QApplication.instance() or QApplication([])


def test_pasta_liberada_aceita_caminho_completo(extra):
    arquivos.criar(str(extra / "nota.txt"), "olá")

    assert arquivos.ler(str(extra / "nota.txt")) == "olá"
    assert "nota.txt" in arquivos.listar(str(extra))
    assert str(extra.resolve()) in arquivos.listar()


def test_fora_das_pastas_continua_recusado(extra, tmp_path):
    (tmp_path / "segredo.txt").write_text("x")
    for caminho in (tmp_path / "segredo.txt", extra / ".." / "segredo.txt"):
        with pytest.raises(ErroDeFerramenta):
            arquivos.ler(str(caminho))
    with pytest.raises(ForaDaPasta):
        arquivos.ler(str(tmp_path / "segredo.txt"))


@pytest.mark.parametrize(
    "caminho",
    [r"\\servidor\pasta\a.txt", r"\\?\C:\a.txt", r"\\.\PhysicalDrive0", r"C:a.txt", r"\a.txt"],
)
def test_rede_dispositivo_e_caminho_pela_metade(extra, caminho):
    with pytest.raises(ErroDeFerramenta):
        arquivos.resolver(caminho)


def test_ocultos_da_pasta_liberada_ficam_de_fora(extra):
    (extra / ".env").write_text("CHAVE=1")
    (extra / ".git").mkdir()
    for caminho in (extra / ".env", extra / ".git" / "config"):
        with pytest.raises(ErroDeFerramenta, match="ocultos"):
            arquivos.ler(str(caminho))
    assert ".env" not in arquivos.listar(str(extra))


def test_o_que_nao_pode_ser_liberado(sistema, tmp_path, monkeypatch):
    casa = tmp_path / "usuarios" / "ana"
    (casa / ".ssh").mkdir(parents=True)
    monkeypatch.setattr(arquivos.Path, "home", classmethod(lambda cls: casa))

    recusadas = (
        casa,
        casa.parent,
        casa / ".ssh",
        sistema,
        sistema.parent,
        tmp_path / "não existe",
        casa.anchor,
        r"\\servidor\pasta",
        "relativa",
    )
    for pasta in recusadas:
        assert arquivos.problema_na_pasta(str(pasta)), pasta
    (casa / "Projetos").mkdir()
    assert arquivos.problema_na_pasta(str(casa / "Projetos")) is None


def test_config_editado_a_mao_nao_libera_pasta_proibida(sistema):
    ajustes = config.padrao()
    ajustes.pastas_extras = (str(sistema), "C:\\", r"\\servidor\pasta", "relativa")
    config.salvar(ajustes)

    assert config.carregar().pastas_extras == (str(sistema), "C:\\")
    assert arquivos.extras() == []


def test_recusa_de_pasta_marca_o_contexto(extra, tmp_path):
    contexto = Contexto()
    Registro().executar("ler_arquivo", {"caminho": "../x.txt"}, contexto)
    assert not contexto.sem_permissao

    Registro().executar("ler_arquivo", {"caminho": str(tmp_path / "x.txt")}, contexto)
    assert contexto.sem_permissao


def test_cartao_libera_so_o_que_o_usuario_escolher(app_qt, sistema, tmp_path, monkeypatch):
    escolhida = tmp_path / "fotos"
    escolhida.mkdir()
    pedida = []

    def dialogo(_pai, _titulo, inicio):
        pedida.append(inicio)
        return str(escolhida)

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", dialogo)
    janela = Janela()
    janela.contexto.sem_permissao = True
    janela._ao_usar_ferramenta("ler_arquivo", {"caminho": "D:\\alvo\\x.txt"})
    janela._ao_terminar_ferramenta(False, "Caminho não permitido.")
    assert not janela.cartao_de_permissao.isHidden()

    janela.cartao_de_permissao.botao.click()

    assert "alvo" not in pedida[0]
    assert config.carregar().pastas_extras == (str(escolhida.resolve()),)
    assert janela.cartao_de_permissao.isHidden()
    janela.close()


def test_cartao_explica_a_recusa(app_qt, sistema, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(sistema))
    janela = Janela()
    janela.liberar_pasta()
    assert "sistema" in janela.cartao_de_permissao.texto.text().lower()
    assert config.carregar().pastas_extras == ()
    janela.close()


def test_ajustes_adicionam_e_removem(app_qt, extra, tmp_path):
    outra = tmp_path / "outra"
    outra.mkdir()
    dialogo = modulo_janela.Configuracoes(config.carregar())

    dialogo.seguranca.pastas.adicionar(str(tmp_path / "sistema"))
    assert not dialogo.seguranca.pastas.recusa.isHidden()
    dialogo.seguranca.pastas.adicionar(str(outra))
    dialogo.seguranca.pastas.adicionar(str(outra))
    assert (
        len(dialogo.seguranca.pastas.liberadas()) == 2
        and dialogo.seguranca.pastas.recusa.isHidden()
    )

    dialogo.seguranca.pastas.lista.setCurrentRow(0)
    dialogo.seguranca.pastas.remover()
    assert dialogo.salvar()
    assert config.carregar().pastas_extras == (str(outra.resolve()),)


def test_pastas_protegidas_de_verdade(tmp_path):
    """Sem trocar _protegidas: o config.json e os logs nunca podem ser liberados."""
    dados = tmp_path / "local" / "Orion"
    dados.mkdir(parents=True)
    casa = arquivos.Path.home()
    for pasta in (os.environ["WINDIR"], casa, casa / "AppData" / "Roaming", dados):
        assert arquivos.problema_na_pasta(str(pasta)), pasta
