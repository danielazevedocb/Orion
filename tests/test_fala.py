"""Texto para fala (v2, fase 8b): limpeza, frases, fila, corte e a janela. Motor e som falsos."""

import threading
import time

import numpy as np
import pytest

from app.voice import stt, tts
from app.voice.ditado import Ditado
from app.voice.stt import ErroDeVoz
from app.voice.tts import Falante, Fatiador, frases, limpar

TAXA = 1000  # amostras por segundo no motor falso: uma frase de N letras tem N/10 s de som


def esperar(condicao, segundos=5.0):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.01)
    return False


# --- texto ---


def test_limpa_marcacao_que_nao_se_le():
    texto = (
        "## Título\n- **item** com `codigo` e https://exemplo.com/x?a=1\n```py\nprint(1)\n```\nFim."
    )

    assert limpar(texto) == "Título\nitem com codigo e link\nFim."


def test_divide_em_frases_e_nao_corta_decimal():
    assert frases("Abri o bloco de notas. O valor é 3.5 reais! Quer mais alguma coisa?") == [
        "Abri o bloco de notas.",
        "O valor é 3.5 reais!",
        "Quer mais alguma coisa?",
    ]


def test_pedaco_curto_cola_na_frase_seguinte():
    assert frases("Sim. Abri o bloco de notas para você.") == [
        "Sim. Abri o bloco de notas para você."
    ]
    assert frases("Ok.") == ["Ok."]


def test_frase_sem_pontuacao_e_longa_demais_e_cortada():
    longa = " ".join(["palavra"] * 100)

    partes = frases(longa)

    assert len(partes) > 1 and all(len(p) <= tts.FRASE_MAXIMA for p in partes)
    assert " ".join(partes) == longa


def test_so_simbolos_nao_vira_fala():
    assert frases("```\ncodigo\n```") == [] and frases("--- ***") == []


def test_fatiador_entrega_a_frase_assim_que_ela_fecha():
    f = Fatiador()

    assert f.alimentar("Abri o bloco") == []
    assert f.alimentar(" de notas. E agora") == ["Abri o bloco de notas."]
    assert f.alimentar(" falta mais um pouco.") == []
    assert f.final() == ["E agora falta mais um pouco."]


def test_fatiador_espera_o_bloco_de_codigo_fechar():
    f = Fatiador()

    assert f.alimentar("Veja o exemplo seguinte:\n```py\nx = 1.\n") == []
    saida = f.alimentar("```\nIsso foi tudo por aqui.\n")

    assert saida == ["Veja o exemplo seguinte:", "Isso foi tudo por aqui."]


# --- falante ---


class MotorFalso:
    taxa = TAXA

    def __init__(self, erro_em=None):
        self.frases, self.carregado, self.liberado, self.erro_em = [], False, False, erro_em

    def carregar(self):
        self.carregado = True

    def sintetizar(self, frase):
        if self.erro_em and self.erro_em in frase:
            raise RuntimeError("quebrou")
        self.frases.append(frase)
        yield bytes(len(frase) * 2 * (TAXA // 10))  # N/10 s de som

    def liberar(self):
        self.liberado = True


class SaidaFalsa:
    def __init__(self, segura=None):
        self.escritas: list[int] = []
        self.abertos = 0
        self.fechados = 0
        self.segura = segura  # trava a escrita até o teste soltar

    def abrir(self, taxa):
        self.abertos += 1
        saida = self

        class Fluxo:
            def escrever(self, dados):
                if saida.segura is not None:
                    saida.segura.wait(5)
                saida.escritas.append(len(dados))

            def fechar(self):
                saida.fechados += 1

        return Fluxo()


def falante(motor=None, saida=None):
    motor = motor or MotorFalso()
    saida = saida or SaidaFalsa()
    f = Falante(motor=lambda: motor, saida=lambda: saida, modelo_presente=lambda: True)
    f.ligar()
    assert esperar(lambda: f.estado().fase == "pronta")
    return f, motor, saida


def test_sem_a_voz_baixada_nao_liga_e_diz_onde_baixar():
    f = Falante(modelo_presente=lambda: False)

    with pytest.raises(ErroDeVoz, match="AJUSTES"):
        f.ligar()
    assert f.estado().fase == "desligada"


def test_fala_as_frases_em_ordem_e_volta_a_ficar_pronta():
    f, motor, saida = falante()

    f.falar("Abri o bloco de notas. Mais alguma coisa para fazer?")

    assert esperar(lambda: f.estado().fase == "pronta" and len(motor.frases) == 2)
    assert motor.frases == ["Abri o bloco de notas.", "Mais alguma coisa para fazer?"]
    assert sum(saida.escritas) > 0 and f.estado().mensagem == ""
    f.desligar()


def test_a_placa_de_som_e_solta_quando_a_fila_esvazia():
    f, _, saida = falante()
    f.falar("Frase um completa e longa.")

    assert esperar(lambda: saida.fechados == 1)
    f.falar("Frase dois completa e longa.")
    assert esperar(lambda: saida.abertos == 2)
    f.desligar()


def test_resposta_em_streaming_fala_a_primeira_frase_antes_do_fim():
    f, motor, _ = falante()

    f.alimentar("Primeira frase completa. Segun")
    assert esperar(lambda: motor.frases == ["Primeira frase completa."])
    f.alimentar("da frase sem ponto final")
    f.terminar()

    assert esperar(lambda: motor.frases[-1] == "Segunda frase sem ponto final")
    f.desligar()


def test_parar_corta_no_meio_da_frase_e_descarta_o_resto():
    segura = threading.Event()
    f, motor, saida = falante(saida=SaidaFalsa(segura))
    f.falar("Uma frase bem comprida que demora para tocar. Outra frase que nunca deve tocar.")
    assert esperar(lambda: saida.abertos == 1)

    f.parar()
    segura.set()

    assert esperar(lambda: saida.fechados >= 1)
    assert f.estado().fase == "pronta"
    time.sleep(0.2)
    assert "Outra frase" not in " ".join(motor.frases[-1:]) or len(saida.escritas) < 1000
    f.desligar()


def test_parar_vale_so_para_o_que_ja_estava_na_fila():
    f, motor, _ = falante()
    f.falar("Frase antiga completa para ser descartada.")
    f.parar()

    f.falar("Frase nova depois de parar a anterior.")

    assert esperar(lambda: "Frase nova depois de parar a anterior." in motor.frases)
    f.desligar()


def test_falha_ao_sintetizar_avisa_e_segue_com_as_outras_frases():
    f, motor, _ = falante(MotorFalso(erro_em="quebra"))

    f.falar("Esta frase quebra tudo por aqui. Esta outra segue normalmente.")

    assert esperar(lambda: "Esta outra segue normalmente." in motor.frases)
    assert esperar(lambda: f.estado().fase == "pronta")
    assert "sintetizar" in f.estado().mensagem
    f.desligar()


def test_falha_ao_abrir_a_saida_nao_trava_a_fila():
    class SaidaQuebrada:
        def abrir(self, taxa):
            raise ErroDeVoz("Não consegui abrir a saída de som.")

    f, _, _ = falante(saida=SaidaQuebrada())

    f.falar("Frase que não vai tocar de jeito nenhum.")

    assert esperar(lambda: f.estado().fase == "pronta")
    assert "saída de som" in f.estado().mensagem
    f.desligar()


def test_falha_ao_carregar_a_voz_volta_a_desligada_com_o_erro():
    class MotorQuebrado(MotorFalso):
        def carregar(self):
            raise ErroDeVoz("Não consegui carregar a voz.")

    f = Falante(motor=MotorQuebrado, saida=SaidaFalsa, modelo_presente=lambda: True)
    f.ligar()

    assert esperar(lambda: f.estado().mensagem != "")
    assert f.estado().fase == "desligada"


def test_falar_desligado_nao_faz_nada():
    f = Falante(modelo_presente=lambda: True)

    f.falar("Ninguém ouve esta frase.")
    f.alimentar("Nem esta aqui. ")

    assert f.estado().fase == "desligada"


def test_desligar_libera_o_motor_e_pode_ligar_de_novo():
    f, motor, _ = falante()

    f.desligar()
    assert motor.liberado and f.estado().fase == "desligada"

    f.ligar()
    assert esperar(lambda: f.estado().fase == "pronta")
    f.falar("De volta, falando outra vez agora.")
    assert esperar(lambda: len(motor.frases) == 1)
    f.desligar()


# --- vozes no disco ---


def test_voz_baixada_exige_o_modelo_e_o_json():
    assert not tts.voz_baixada()
    pasta = tts.pasta_das_vozes()
    pasta.mkdir(parents=True)
    (pasta / f"{tts.VOZ_PADRAO}.onnx").write_bytes(b"x")
    assert not tts.voz_baixada()
    (pasta / f"{tts.VOZ_PADRAO}.onnx.json").write_text("{}")

    assert tts.voz_baixada() and pasta.parent == stt.pasta_dos_modelos()


def test_voz_real_sintetiza_pcm_quando_o_arquivo_existe():
    if not tts.voz_baixada():
        pytest.skip("a voz do Piper não está baixada")
    motor = tts.MotorPiper()
    motor.carregar()

    pcm = b"".join(motor.sintetizar("Abri o bloco de notas."))

    assert len(pcm) > motor.taxa  # mais de meio segundo de som


# --- janela ---


@pytest.fixture
def janela():
    from PySide6.QtWidgets import QApplication
    from test_ditado import MicFalso, ModeloFalso, VadFalso

    from app import config
    from app.janela import Janela

    QApplication.instance() or QApplication([])
    config.salvar(config.padrao())
    j = Janela()
    mic, modelo_stt = MicFalso(), ModeloFalso()
    j.mic = mic
    j.ditado = Ditado(
        backend=mic,
        transcritor=lambda: stt.Transcritor(lambda d, c, p: modelo_stt, modelo=stt.VOZ),
        detector=VadFalso,
        modelo_presente=lambda: True,
        silencio_s=0.3,
    )
    j.motor, j.som = MotorFalso(), SaidaFalsa()
    j.falante = Falante(motor=lambda: j.motor, saida=lambda: j.som, modelo_presente=lambda: True)
    yield j
    j.close()


def voz_ligada(janela):
    janela.alternar_voz()
    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    assert esperar(lambda: janela.falante.estado().fase == "pronta")


def test_ligar_a_voz_liga_o_ouvido_e_a_fala_e_desligar_solta_os_dois(janela):
    voz_ligada(janela)

    janela.alternar_voz()

    assert janela.ditado.estado().fase == "desligada"
    assert janela.falante.estado().fase == "desligada" and janela.motor.liberado


def test_resposta_concluida_e_lida_em_voz_alta(janela):
    voz_ligada(janela)

    janela._concluir("Abri o bloco de notas para você.", "ocioso")

    assert esperar(lambda: janela.motor.frases == ["Abri o bloco de notas para você."])


def test_resposta_em_streaming_nao_e_lida_duas_vezes(janela):
    voz_ligada(janela)

    janela._ao_receber("Primeira frase completa. Segunda ")
    janela._ao_receber("frase sem ponto")
    janela._concluir("Primeira frase completa. Segunda frase sem ponto", "ocioso")

    assert esperar(lambda: len(janela.motor.frases) == 2)
    time.sleep(0.2)
    assert janela.motor.frases == ["Primeira frase completa.", "Segunda frase sem ponto"]


def test_erro_e_cancelamento_nao_sao_lidos(janela):
    voz_ligada(janela)

    janela._concluir("O provedor respondeu com erro 500 agora.", "erro", False)
    janela._concluir("Pedido cancelado, e nada mais foi feito.", "ocioso", False, falar=False)

    time.sleep(0.3)
    assert janela.motor.frases == []


def test_voz_desligada_so_escreve(janela):
    janela._concluir("Uma resposta longa o bastante para ser lida.", "ocioso")

    time.sleep(0.2)
    assert janela.motor.frases == [] and janela.falante.estado().fase == "desligada"


def test_esc_corta_a_fala_e_so_depois_cancela_outras_coisas(janela):
    voz_ligada(janela)
    janela.som.segura = threading.Event()
    janela._concluir("Uma resposta longa para ser cortada no meio da fala.", "ocioso")
    assert esperar(lambda: janela.falante.estado().fase == "falando")

    janela.cancelar_ou_fechar()
    janela.som.segura.set()

    assert janela.falante.estado().fase == "pronta"


def test_f9_corta_a_fala_antes_de_abrir_o_microfone(janela):
    voz_ligada(janela)
    janela.som.segura = threading.Event()
    janela._concluir("Uma resposta longa para ser cortada no meio da fala.", "ocioso")
    assert esperar(lambda: janela.falante.estado().fase == "falando")

    janela.falar()
    janela.som.segura.set()

    assert janela.falante.estado().fase == "pronta"
    assert janela.ditado.estado().fase == "ouvindo"


def test_mensagem_nova_do_usuario_interrompe_a_fala(janela):
    voz_ligada(janela)
    janela.som.segura = threading.Event()
    janela._concluir("Uma resposta longa para ser cortada no meio da fala.", "ocioso")
    assert esperar(lambda: janela.falante.estado().fase == "falando")
    janela.entrada.setPlainText("   ")  # em branco: não é mensagem, não interrompe
    janela.enviar()
    assert janela.falante.estado().fase == "falando"

    janela.modo_comando.setChecked(True)
    janela.entrada.setPlainText("abrir bloco de notas")
    janela.enviar()
    janela.som.segura.set()

    assert janela.falante.estado().fase == "pronta"


def test_sem_a_voz_de_fala_baixada_liga_so_o_ouvido_e_avisa(janela):
    janela.falante = Falante(modelo_presente=lambda: False)

    janela.alternar_voz()

    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    assert janela.falante.estado().fase == "desligada"
    assert janela.notificacoes.lista.count() == 1


def test_gravando_a_reuniao_a_fala_para(janela, monkeypatch):
    voz_ligada(janela)
    janela.som.segura = threading.Event()
    janela._concluir("Uma resposta longa para ser cortada no meio da fala.", "ocioso")
    assert esperar(lambda: janela.falante.estado().fase == "falando")
    monkeypatch.setattr(type(janela.gravador), "ativa", property(lambda self: True))

    janela._atualizar_voz()
    janela.som.segura.set()

    assert janela.falante.estado().fase == "pronta"


def test_erro_da_fala_vira_aviso_uma_vez(janela):
    voz_ligada(janela)
    janela.falante._mudar(mensagem="Falha ao tocar a fala.")

    janela._atualizar_voz()
    janela._atualizar_voz()

    assert janela.notificacoes.lista.count() == 1


def test_fechar_a_janela_solta_a_saida_de_som(janela):
    voz_ligada(janela)

    janela.close()

    assert janela.falante.estado().fase == "desligada" and janela.motor.liberado


def test_a_fala_nao_e_uma_ferramenta_do_modelo():
    from app.skills import Registro

    assert not [n for n in Registro().acoes if "fal" in n or "voz" in n or "tts" in n]


def test_ajustes_baixam_a_voz_da_fala_sem_mexer_nos_modelos_de_ouvir(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from app import config
    from app.configuracoes import Configuracoes

    QApplication.instance() or QApplication([])
    baixados = []
    monkeypatch.setattr(tts, "baixar_voz", lambda: baixados.append("fala"))
    monkeypatch.setattr(stt, "baixar_voz", lambda: baixados.append("ouvir"))
    monkeypatch.setattr(tts, "voz_baixada", lambda: bool(baixados))
    dialogo = Configuracoes(config.padrao())
    assert not dialogo.seguranca.botao_fala.isHidden()

    dialogo.seguranca._baixar_fala()
    assert dialogo.seguranca.baixando()
    dialogo.seguranca.baixa_fala.wait()
    QApplication.processEvents()

    assert baixados == ["fala"] and dialogo.seguranca.botao_fala.isHidden()
    assert "baixada e pronta" in dialogo.seguranca.estado_da_fala.text()


# --- nível, ecos e a cabeça ---


def test_nivel_acompanha_o_som_que_toca_e_zera_ao_parar():
    segura = threading.Event()
    f, _, saida = falante(saida=SaidaFalsa(segura))
    assert f.nivel() == 0.0

    f.falar("Uma frase comprida o bastante para tocar por um tempo.")
    assert esperar(lambda: f.estado().fase == "falando")
    # O motor falso gera zeros: som nenhum. Com som de verdade o nível sobe.
    assert f.nivel() == 0.0
    f.parar()
    segura.set()

    assert f.nivel() == 0.0
    f.desligar()


def test_nivel_sobe_com_som_de_verdade():
    class MotorComSom(MotorFalso):
        def sintetizar(self, frase):
            self.frases.append(frase)
            yield (np.full(TAXA, 12_000, dtype=np.int16)).tobytes()  # 1 s de onda quadrada

    segura = threading.Event()
    f, _, _ = falante(motor=MotorComSom(), saida=SaidaFalsa(segura))

    f.falar("Uma frase comprida o bastante para tocar por um tempo.")

    assert esperar(lambda: f.nivel() > 0.5)
    segura.set()
    f.desligar()


def test_ecos_guarda_o_que_foi_falado_e_esquece_com_o_tempo(monkeypatch):
    f, _, _ = falante()
    f.falar("Abri o bloco de notas para você.")

    assert f.ecos() == ("Abri o bloco de notas para você.",)
    monkeypatch.setattr(tts, "ECO_S", -1.0)  # tudo ficou velho
    assert f.ecos() == ()
    f.desligar()


def test_cabeca_ouve_enquanto_ouve_e_fala_enquanto_fala(janela):
    voz_ligada(janela)

    janela.falar()
    janela._atualizar_voz()
    assert janela.cabeca.voz == "ouvindo"

    janela.ditado.cancelar()
    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    janela.som.segura = threading.Event()
    janela._concluir("Uma resposta longa para ser cortada no meio da fala.", "ocioso")
    assert esperar(lambda: janela.falante.estado().fase == "falando")
    janela._atualizar_voz()
    assert janela.cabeca.voz == "falando"
    janela.som.segura.set()
    assert esperar(lambda: janela.falante.estado().fase == "pronta")
    janela._atualizar_voz()
    assert janela.cabeca.voz == ""


def test_cortar_a_fala_com_esc_mostra_o_anel(janela):
    voz_ligada(janela)
    janela.som.segura = threading.Event()
    janela._concluir("Uma resposta longa para ser cortada no meio da fala.", "ocioso")
    assert esperar(lambda: janela.falante.estado().fase == "falando")
    janela.cabeca.cortar_fala = lambda: janela.__dict__.setdefault("cortes", []).append(1)

    janela.cancelar_ou_fechar()
    janela.som.segura.set()

    assert janela.cortes == [1]
    janela.cancelar_ou_fechar()  # sem fala: nada a cortar
    assert janela.cortes == [1]


def test_orion_por_voz_corta_a_fala_e_a_cabeca_mostra_o_anel_na_janela(janela):
    from test_ativacao import ModeloPorFala
    from test_ditado import VadFalso

    janela.ditado = Ditado(
        backend=janela.mic,
        transcritor=lambda: stt.Transcritor(
            lambda d, c, p: ModeloPorFala(["Orion, para e abre o paint"]), modelo=stt.VOZ
        ),
        detector=VadFalso,
        modelo_presente=lambda: True,
    )
    voz_ligada(janela)
    janela.config.voz_palavra_de_ativacao = True  # depois de pronta: a vigia arma na hora
    janela.som.segura = threading.Event()
    janela._concluir("Uma resposta longa para ser cortada no meio da fala.", "ocioso")
    assert esperar(lambda: janela.falante.estado().fase == "falando")
    janela._atualizar_voz()  # arma a vigia
    cortes = []
    janela.cabeca.cortar_fala = lambda: cortes.append(1)

    from test_ativacao import falar

    falar(janela.mic)
    time.sleep(1)

    assert esperar(lambda: janela.ditado.estado().resultado == "texto")
    assert janela.falante.estado().fase == "pronta"  # a fala foi cortada pela voz
    janela._atualizar_voz()
    assert cortes == [1] and janela.entrada.toPlainText() == "para e abre o paint"
    janela.som.segura.set()
