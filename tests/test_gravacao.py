"""Gravação de reuniões (v2, fase 7a): captura em duas faixas, cartão de aviso e selo."""

import json
import time
from datetime import datetime

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from app import config, dados
from app.configuracoes import Configuracoes
from app.confirmacao import Confirmacao
from app.janela import Janela
from app.permissoes import Modo, Nivel, Opcao, Pergunta
from app.skills import Contexto, Registro, negar
from app.voice import captura
from app.voice.captura import Dispositivo, ErroDeGravacao, Gravador

app = QApplication.instance() or QApplication([])

CAIXAS = Dispositivo("Caixas de som", 1, 48_000, 2)
MICROFONE = Dispositivo("Microfone USB", 2, 16_000, 1)


class Relogio:
    def __init__(self):
        self.agora = 100.0

    def __call__(self):
        return self.agora


class AudioFalso:
    """Entrega blocos quando o teste manda, com o relógio que o teste controla."""

    def __init__(self, sistema=CAIXAS, microfone=MICROFONE, relogio=None):
        self.sistema, self.microfone, self.relogio = sistema, microfone, relogio
        self.receptores: dict[str, object] = {}
        self.fechados: list[str] = []
        self.falha_ao_abrir = ""

    def dispositivos(self):
        return self.sistema, self.microfone

    def abrir(self, dispositivo, ao_receber):
        if dispositivo.nome == self.falha_ao_abrir:
            raise ErroDeGravacao(f"Não consegui abrir {dispositivo.nome}.")
        self.receptores[dispositivo.nome] = ao_receber
        return lambda: self.fechados.append(dispositivo.nome)

    def entregar(self, dispositivo, segundos, valor=1000):
        """Um bloco com `segundos` de áudio, entregue no instante atual do relógio."""
        quadros = int(segundos * dispositivo.taxa)
        dados = (valor.to_bytes(2, "little", signed=True) * dispositivo.canais) * quadros
        self.receptores[dispositivo.nome](dados, quadros)


@pytest.fixture
def montagem():
    relogio = Relogio()
    audio = AudioFalso(relogio=relogio)
    gravador = Gravador(audio, relogio, lambda: datetime(2026, 12, 15, 9, 30, 0))
    return gravador, audio, relogio


def tamanho(gravacao, faixa):
    return (gravacao.pasta / f"{faixa}.pcm").stat().st_size


def segundos(gravacao, faixa, dispositivo):
    return tamanho(gravacao, faixa) / dispositivo.bytes_por_segundo


def test_grava_duas_faixas_com_o_formato_de_cada_dispositivo(montagem):
    gravador, audio, relogio = montagem
    gravador.iniciar("Planejamento", True, 180)

    relogio.agora += 2
    audio.entregar(CAIXAS, 2)
    audio.entregar(MICROFONE, 2)
    gravacao = gravador.parar()

    assert gravacao.motivo == "usuario" and gravacao.duracao == pytest.approx(2)
    assert segundos(gravacao, "sistema", CAIXAS) == pytest.approx(2)
    assert segundos(gravacao, "microfone", MICROFONE) == pytest.approx(2)
    meta = json.loads((gravacao.pasta / "meta.json").read_text(encoding="utf-8"))
    assert meta["titulo"] == "Planejamento" and meta["confidencial"] is True
    assert meta["faixas"]["sistema"]["taxa"] == 48_000
    assert meta["faixas"]["microfone"]["canais"] == 1
    assert meta["parada_por"] == "usuario"
    assert audio.fechados == ["Caixas de som", "Microfone USB"]


def test_silencio_do_loopback_vira_zeros_e_as_faixas_ficam_alinhadas(montagem):
    gravador, audio, relogio = montagem
    gravador.iniciar("", True, 180)

    relogio.agora += 1
    audio.entregar(CAIXAS, 1)
    audio.entregar(MICROFONE, 1)
    for _ in range(9):  # nada toca: o loopback não entrega blocos; o microfone continua
        relogio.agora += 1
        audio.entregar(MICROFONE, 1)
    relogio.agora += 1
    audio.entregar(CAIXAS, 1)  # volta a tocar
    audio.entregar(MICROFONE, 1)
    gravacao = gravador.parar()

    assert segundos(gravacao, "sistema", CAIXAS) == pytest.approx(11)
    assert segundos(gravacao, "microfone", MICROFONE) == pytest.approx(11)
    sistema = (gravacao.pasta / "sistema.pcm").read_bytes()
    por_segundo = CAIXAS.bytes_por_segundo
    assert sistema[2 * por_segundo : 3 * por_segundo] == bytes(por_segundo)  # o buraco
    assert sistema[10 * por_segundo :][:4] != bytes(4)  # o som que voltou


def test_faixa_que_para_antes_do_fim_e_completada_com_silencio(montagem):
    gravador, audio, relogio = montagem
    gravador.iniciar("", True, 180)
    relogio.agora += 5
    audio.entregar(CAIXAS, 5)
    relogio.agora += 3

    gravacao = gravador.parar()

    assert gravacao.duracao == pytest.approx(8)
    assert segundos(gravacao, "sistema", CAIXAS) == pytest.approx(8)


def test_jitter_pequeno_do_relogio_nao_insere_silencio(montagem):
    gravador, audio, relogio = montagem
    gravador.iniciar("", True, 180)
    for i in range(10):
        relogio.agora = 100.0 + (i + 1) + (0.2 if i % 2 else 0.0)  # chega até 0,2 s tarde
        audio.entregar(CAIXAS, 1.0)
    relogio.agora = 110.0
    gravacao = gravador.parar()

    amostras = (gravacao.pasta / "sistema.pcm").read_bytes()
    assert segundos(gravacao, "sistema", CAIXAS) == pytest.approx(10)
    assert set(amostras[::2]) <= {232, 3}  # 1000 em 16 bits: nenhum zero no meio


def test_relogio_que_atrasa_de_verdade_mantem_a_faixa_no_tempo_real(montagem):
    gravador, audio, relogio = montagem
    gravador.iniciar("", True, 180)
    for _ in range(10):
        relogio.agora += 1.2  # cada bloco de 1 s chega 1,2 s depois do anterior
        audio.entregar(CAIXAS, 1.0)
    gravacao = gravador.parar()

    # Pausas entram para a faixa continuar alinhada à outra; o total é o do relógio.
    assert segundos(gravacao, "sistema", CAIXAS) == pytest.approx(12.0, abs=0.05)


def test_so_o_microfone_quando_nao_ha_saida(montagem):
    gravador, audio, relogio = montagem
    audio.sistema = None

    gravador.iniciar("", True, 180)
    relogio.agora += 1
    audio.entregar(MICROFONE, 1)
    gravacao = gravador.parar()

    assert gravacao.faixas == ("microfone",)
    assert not (gravacao.pasta / "sistema.pcm").exists()


def test_sem_nenhum_dispositivo_nao_grava(montagem):
    gravador, audio, _ = montagem
    audio.sistema = audio.microfone = None

    with pytest.raises(ErroDeGravacao, match="Não encontrei"):
        gravador.iniciar("", True, 180)
    assert not gravador.ativa


def test_so_uma_gravacao_por_vez_e_parar_sem_gravar_nao_faz_nada(montagem):
    gravador, _, _ = montagem
    assert gravador.parar() is None

    gravador.iniciar("", True, 180)

    with pytest.raises(ErroDeGravacao, match="Já há"):
        gravador.iniciar("", True, 180)
    gravador.parar()
    assert gravador.parar() is None


def test_falha_ao_abrir_o_microfone_fecha_o_resto_e_nao_deixa_pasta(montagem):
    gravador, audio, _ = montagem
    audio.falha_ao_abrir = "Microfone USB"

    with pytest.raises(ErroDeGravacao, match="Microfone"):
        gravador.iniciar("", True, 180)

    assert audio.fechados == ["Caixas de som"]
    assert not gravador.ativa and not list(captura.pasta().glob("*"))


def test_pouco_espaco_em_disco_recusa_antes_de_gravar(montagem, monkeypatch):
    gravador, _, _ = montagem
    monkeypatch.setattr(captura.shutil, "disk_usage", lambda _: type("U", (), {"free": 1024**2})())

    with pytest.raises(ErroDeGravacao, match="Pouco espaço"):
        gravador.iniciar("", True, 180)
    assert not list(captura.pasta().glob("*"))


def esperar(condicao, segundos=5.0):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.02)
    return False


def test_para_sozinha_na_duracao_maxima_e_guarda_o_audio(montagem):
    gravador, audio, relogio = montagem
    gravador.iniciar("", True, 10)
    relogio.agora += 5
    audio.entregar(CAIXAS, 5)

    relogio.agora += 600  # passou dos 10 minutos

    assert esperar(lambda: not gravador.ativa)
    estado = gravador.estado()
    assert estado.parada_sozinha == "limite" and gravador.ultima.motivo == "limite"
    assert (gravador.ultima.pasta / "meta.json").exists()
    gravador.reconhecer()
    assert gravador.estado().parada_sozinha == ""


def test_parar_pelo_usuario_nao_gera_aviso(montagem):
    gravador, _, _ = montagem
    gravador.iniciar("", True, 180)

    gravador.parar()

    assert gravador.estado().parada_sozinha == ""


def test_queda_do_programa_deixa_o_audio_legivel(montagem):
    gravador, audio, relogio = montagem
    gravador.iniciar("", True, 180)
    relogio.agora += 1
    audio.entregar(CAIXAS, 1)
    gravador.parar()  # sem cabeçalho a fechar: o PCM cru já é o áudio

    pasta = next(captura.pasta().glob("*"))
    assert (pasta / "sistema.pcm").stat().st_size == CAIXAS.bytes_por_segundo


# --- ação, cartão e modos ---


def com_gravador(montagem):
    gravador, audio, relogio = montagem
    contexto = Contexto()
    contexto.gravador = gravador
    return Registro(), contexto, gravador, audio, relogio


def test_gravar_pede_clique_em_todos_os_modos_e_nunca_e_lembrado(montagem):
    for modo in Modo:
        registro, contexto, gravador, *_ = com_gravador(montagem)
        contexto.modo = modo
        perguntas = []

        registro.executar(
            "iniciar_gravacao",
            {},
            contexto,
            lambda p, guardadas=perguntas: guardadas.append(p) or (True, True, True),
        )

        (pergunta,) = perguntas
        assert pergunta.nivel is Nivel.IRREVERSIVEL and not pergunta.pode_lembrar
        assert "iniciar_gravacao" not in contexto.lembradas
        assert gravador.parar() is not None


def test_cartao_traz_aviso_de_lgpd_dispositivos_e_a_opcao_confidencial(montagem):
    registro, contexto, gravador, *_ = com_gravador(montagem)
    perguntas = []

    registro.executar(
        "iniciar_gravacao", {}, contexto, lambda p: perguntas.append(p) or (False, False)
    )

    (pergunta,) = perguntas
    assert "LGPD" in pergunta.detalhe and "Caixas de som" in pergunta.detalhe
    assert "Microfone USB" in pergunta.detalhe and "180 min" in pergunta.detalhe
    assert pergunta.opcao.padrao is True and "Confidencial" in pergunta.opcao.texto
    assert not gravador.ativa


def test_sem_clique_nao_grava(montagem):
    registro, contexto, gravador, *_ = com_gravador(montagem)

    ok, _ = registro.executar("iniciar_gravacao", {}, contexto, negar)

    assert not ok and not gravador.ativa


def test_opcao_confidencial_desmarcada_vai_para_a_gravacao(montagem):
    registro, contexto, gravador, *_ = com_gravador(montagem)

    registro.executar(
        "iniciar_gravacao", {"titulo": "Semanal"}, contexto, lambda p: (True, False, False)
    )
    gravacao = gravador.parar()

    assert gravacao.confidencial is False and gravacao.titulo == "Semanal"


def test_confidencial_e_o_padrao_quando_a_resposta_nao_traz_a_opcao(montagem):
    registro, contexto, gravador, *_ = com_gravador(montagem)

    registro.executar("iniciar_gravacao", {}, contexto, lambda p: (True, False))

    assert gravador.parar().confidencial is True


def test_parar_nao_pede_confirmacao_e_nao_mostra_o_caminho(montagem):
    registro, contexto, gravador, audio, relogio = com_gravador(montagem)
    registro.executar("iniciar_gravacao", {}, contexto, lambda p: (True, False, True))
    relogio.agora += 65

    ok, mensagem = registro.executar("parar_gravacao", {}, contexto, negar)

    assert ok and "00:01:05" in mensagem and "2026-12-15_093000" in mensagem
    assert "AppData" not in mensagem and "Users" not in mensagem
    assert not registro.executar("parar_gravacao", {}, contexto, negar)[0]


def test_nao_inicia_duas_vezes_nem_chega_a_perguntar(montagem):
    registro, contexto, gravador, *_ = com_gravador(montagem)
    registro.executar("iniciar_gravacao", {}, contexto, lambda p: (True, False, True))
    perguntas = []

    ok, mensagem = registro.executar(
        "iniciar_gravacao", {}, contexto, lambda p: perguntas.append(p) or (True, False, True)
    )

    assert not ok and "Já há" in mensagem and not perguntas
    gravador.parar()


def test_sem_gravador_na_sessao_a_acao_falha_com_mensagem():
    ok, mensagem = Registro().executar("iniciar_gravacao", {}, Contexto(), lambda p: (True, False))

    assert not ok and "não está disponível" in mensagem


@pytest.mark.parametrize(
    ("texto", "acao"),
    [
        ("começa a gravar a reunião", "iniciar_gravacao"),
        ("gravar reunião", "iniciar_gravacao"),
        ("inicia a gravação", "iniciar_gravacao"),
        ("para a gravação", "parar_gravacao"),
        ("para e resume", "parar_gravacao"),
        ("encerrar gravação da reunião", "parar_gravacao"),
    ],
)
def test_comandos_diretos(texto, acao):
    assert Registro().interpretar(texto) == (acao, {})


def test_cartao_mostra_a_caixa_e_devolve_a_escolha(qtbot=None):
    pergunta = Pergunta(
        "Gravar", "x", Nivel.IRREVERSIVEL, Modo.MINIMO, False, Opcao("Confidencial", True)
    )
    cartao = Confirmacao(pergunta)

    assert not cartao.caixa_opcao.isHidden() and cartao.opcao_marcada
    cartao.caixa_opcao.setChecked(False)
    assert not cartao.opcao_marcada

    sem_opcao = Confirmacao(Pergunta("Criar", "x", Nivel.ALTERA, Modo.MINIMO, False))
    assert sem_opcao.caixa_opcao.isHidden()


# --- janela ---


def janela_com(montagem):
    janela = Janela()
    gravador, audio, relogio = montagem
    janela.gravador = gravador
    janela.contexto.gravador = gravador
    return janela, gravador, audio, relogio


def test_selo_aparece_com_o_cronometro_e_some_ao_parar(montagem):
    janela, gravador, audio, relogio = janela_com(montagem)
    assert janela.selo_gravacao.isHidden() and not janela.cabeca.gravando

    gravador.iniciar("", True, 180)
    relogio.agora += 754
    janela.resize(1280, 720)
    janela._atualizar_gravacao()

    assert not janela.selo_gravacao.isHidden() and janela.cabeca.gravando
    assert janela.selo_gravacao.text() == "● GRAVANDO 00:12:34"
    assert janela.botao_microfone.isHidden()  # cede o lugar no cabeçalho

    janela.resize(1000, 640)  # estreita: só o ponto e o tempo, para nada ser cortado
    janela._atualizar_gravacao()
    assert janela.selo_gravacao.text() == "● 00:12:34"

    janela.selo_gravacao.click()

    assert janela.selo_gravacao.isHidden() and not janela.cabeca.gravando
    assert not janela.botao_microfone.isHidden() and not gravador.ativa
    janela.close()


def test_parada_automatica_vira_aviso_uma_so_vez(montagem):
    janela, gravador, audio, relogio = janela_com(montagem)
    gravador.iniciar("", True, 10)
    janela._atualizar_gravacao()
    relogio.agora += 601
    assert esperar(lambda: not gravador.ativa)

    janela._atualizar_gravacao()
    janela._atualizar_gravacao()

    textos = [
        janela.notificacoes.lista.item(i).text() for i in range(janela.notificacoes.lista.count())
    ]
    assert sum("duração máxima" in t for t in textos) == 1
    assert janela.selo_gravacao.isHidden()
    janela.close()


def test_fechar_a_janela_gravando_guarda_o_audio(montagem):
    janela, gravador, audio, relogio = janela_com(montagem)
    gravador.iniciar("", True, 180)
    relogio.agora += 3
    audio.entregar(CAIXAS, 3)

    janela.close()

    assert not gravador.ativa
    assert segundos(gravador.ultima, "sistema", CAIXAS) == pytest.approx(3)


def test_selo_fica_oculto_se_a_janela_nao_grava():
    janela = Janela()

    janela._atualizar_gravacao()

    assert janela.selo_gravacao.isHidden() and not janela.gravador.ativa
    janela.close()


# --- configuração e dados ---


def test_duracao_maxima_vai_e_volta_na_exportacao(tmp_path):
    atual = config.padrao()
    assert atual.reuniao_duracao_maxima_min == 180
    atual.reuniao_duracao_maxima_min = 90
    destino = tmp_path / "c.json"
    dados.exportar(atual, destino)

    novo, _ = dados.ler_exportacao(destino)

    assert novo.reuniao_duracao_maxima_min == 90


@pytest.mark.parametrize("valor", [0, 5, 481, "60", True, None])
def test_duracao_invalida_volta_ao_padrao(valor):
    dados_brutos = config.para_dados(config.padrao()) | {"reuniao_duracao_maxima_min": valor}

    assert config.de_dados(dados_brutos).reuniao_duracao_maxima_min == 180


def test_apagar_tudo_leva_o_audio_das_reunioes():
    pasta = captura.pasta() / "2026-12-15_093000"
    pasta.mkdir(parents=True)
    (pasta / "sistema.pcm").write_bytes(b"\0" * 10)

    falhas = dados.apagar_tudo(config.padrao())

    assert "áudio das reuniões" not in falhas and not captura.pasta().exists()


def test_inicio_no_meta_e_a_hora_de_comecar_nao_a_de_parar(montagem):
    gravador, audio, relogio = montagem
    horas = iter(
        [
            datetime(2026, 12, 15, 9, 30),
            datetime(2026, 12, 15, 9, 30),
            datetime(2026, 12, 15, 10, 15),
            datetime(2026, 12, 15, 10, 15),
        ]
    )
    gravador._agora = lambda: next(horas)

    gravador.iniciar("", True, 180)
    gravacao = gravador.parar()

    meta = json.loads((gravacao.pasta / "meta.json").read_text(encoding="utf-8"))
    assert meta["inicio"] == "2026-12-15T09:30:00"


def test_falha_inesperada_na_escrita_encerra_com_motivo_erro(montagem, monkeypatch):
    gravador, audio, relogio = montagem
    gravador.iniciar("", True, 180)

    def quebrar(*_):
        raise ValueError("defeito")

    monkeypatch.setattr(gravador, "_gravar", quebrar)
    relogio.agora += 1
    audio.entregar(CAIXAS, 1)

    assert esperar(lambda: not gravador.ativa)
    assert gravador.estado().parada_sozinha == "erro" and gravador.ultima.motivo == "erro"
    assert audio.fechados == ["Caixas de som", "Microfone USB"]
    assert gravador.parar() is None


def test_falha_na_escrita_limpa_o_selo_com_um_aviso_so(montagem, monkeypatch):
    janela, gravador, audio, relogio = janela_com(montagem)
    gravador.iniciar("", True, 180)
    janela._atualizar_gravacao()
    monkeypatch.setattr(gravador, "_gravar", lambda *_: 1 / 0)
    relogio.agora += 1
    audio.entregar(CAIXAS, 1)
    assert esperar(lambda: not gravador.ativa)

    janela._atualizar_gravacao()
    janela._atualizar_gravacao()

    lista = janela.notificacoes.lista
    textos = [lista.item(i).text() for i in range(lista.count())]
    assert sum("erro de áudio" in t for t in textos) == 1
    assert janela.selo_gravacao.isHidden() and not janela.cabeca.gravando
    janela.close()


def test_apagar_tudo_com_gravacao_em_curso_para_antes_de_apagar(montagem, monkeypatch):
    janela, gravador, audio, relogio = janela_com(montagem)
    gravador.iniciar("", True, 180)
    relogio.agora += 2
    audio.entregar(CAIXAS, 2)
    pasta = gravador.estado().pasta
    monkeypatch.setattr(QMessageBox, "information", lambda *_: None)
    dialogo = Configuracoes(janela.config, janela)

    dialogo.apagar_tudo()

    assert not gravador.ativa and not pasta.exists() and not captura.pasta().exists()
    janela.close()
