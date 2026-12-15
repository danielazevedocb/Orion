"""Voz ao vivo, fatia 8a: escuta, VAD, STT e estado. Microfone, VAD e modelo são falsos."""

import time

import numpy as np
import pytest

from app.voice import ditado, pcm, stt, vad
from app.voice.captura import Dispositivo
from app.voice.ditado import Ditado
from app.voice.stt import ErroDeVoz

MIC = Dispositivo("Microfone", 1, 16_000, 1)


def esperar(condicao, segundos=5.0):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.01)
    return False


def pcm_de(segundos, amplitude, taxa=16_000, canais=1):
    amostras = np.full(int(segundos * taxa) * canais, int(amplitude * 32767), dtype=np.int16)
    return amostras.tobytes()


class MicFalso:
    """Guarda o callback e deixa o teste empurrar áudio, como o PortAudio faria."""

    def __init__(self, dispositivo=MIC, erro_ao_abrir=None):
        self.dispositivo, self.erro_ao_abrir = dispositivo, erro_ao_abrir
        self.receber = None
        self.fechado = 0

    def dispositivos(self):
        return None, self.dispositivo

    def abrir(self, dispositivo, ao_receber):
        if self.erro_ao_abrir:
            raise self.erro_ao_abrir
        self.receber = ao_receber
        return lambda: setattr(self, "fechado", self.fechado + 1)

    def enviar(self, dados):
        self.receber(dados, len(dados) // 2)


class VadFalso:
    """Fala onde o bloco tem energia."""

    def reiniciar(self):
        pass

    def probabilidade(self, bloco):
        return 0.9 if float(np.abs(bloco).max()) > 0.1 else 0.02


class Segmento:
    def __init__(self, texto):
        self.start, self.end, self.text = 0.0, 1.0, texto


class ModeloFalso:
    def __init__(self, texto=" abre o bloco de notas ", erro=None):
        self.texto, self.erro, self.audios = texto, erro, []

    def transcribe(self, audio, **opcoes):
        self.audios.append(len(audio))
        if self.erro:
            raise self.erro
        info = type("I", (), {"duration": max(len(audio) / 16_000, 0.1)})
        return iter([Segmento(self.texto)] if self.texto and len(audio) > 16_000 else []), info


def montar(modelo=None, mic=None, **opcoes):
    modelo = modelo or ModeloFalso()
    mic = mic or MicFalso()
    d = Ditado(
        backend=mic,
        transcritor=lambda: stt.Transcritor(lambda disp, calc, pasta: modelo, modelo=stt.VOZ),
        detector=VadFalso,
        modelo_presente=lambda: True,
        silencio_s=0.3,
        **opcoes,
    )
    return d, mic, modelo


def ligado(**opcoes):
    d, mic, modelo = montar(**opcoes)
    d.ligar()
    assert esperar(lambda: d.estado().fase == "pronta")
    return d, mic, modelo


# --- VAD de verdade ---


def test_silero_em_streaming_separa_silencio_de_ruido_alto():
    detector = vad.SileroVad()
    silencio = [detector.probabilidade(np.zeros(vad.BLOCO, np.float32)) for _ in range(20)]
    assert max(silencio) < 0.35

    with pytest.raises(ValueError, match="512"):
        detector.probabilidade(np.zeros(100, np.float32))


# --- reamostragem ao vivo ---


def test_reamostrador_ao_vivo_entrega_mono_16k():
    r = pcm.Reamostrador(48_000, 2)
    sai = []
    for _ in range(10):  # blocos de 100 ms, estéreo
        bloco = np.full(4800 * 2, 8000, dtype=np.int16)
        sai += r.alimentar(bloco)
    sai += r.esvaziar()

    total = sum(len(p) for p in sai)
    assert total == pytest.approx(16_000, abs=400)


# --- ligar e desligar ---


def test_sem_modelo_nao_liga_e_diz_onde_baixar():
    d = Ditado(modelo_presente=lambda: False)

    with pytest.raises(ErroDeVoz, match="AJUSTES"):
        d.ligar()
    assert d.estado().fase == "desligada"


def test_liga_carrega_aquece_e_desligar_libera():
    d, _, modelo = ligado()

    assert d.estado().dispositivo == "GPU"
    assert modelo.audios == [16_000]  # a conta de aquecimento
    d.desligar()
    assert d.estado().fase == "desligada"


def test_falha_ao_carregar_volta_a_desligada_com_o_erro():
    d = Ditado(
        transcritor=lambda: stt.Transcritor(
            lambda *a: (_ for _ in ()).throw(RuntimeError("sem memória")), modelo=stt.VOZ
        ),
        modelo_presente=lambda: True,
    )
    d.ligar()

    assert esperar(lambda: d.estado().resultado == "erro")
    assert d.estado().fase == "desligada" and "carregar" in d.estado().mensagem


def test_ouvir_sem_ligar_recusa():
    d, _, _ = montar()

    with pytest.raises(ErroDeVoz, match="não está pronta"):
        d.ouvir()


# --- escuta ---


def test_frase_termina_no_silencio_e_vira_texto():
    d, mic, modelo = ligado()
    d.ouvir()
    assert d.estado().fase == "ouvindo"

    mic.enviar(pcm_de(1.5, 0.5))  # fala
    mic.enviar(pcm_de(0.6, 0.0))  # pausa maior que o silêncio de fim

    assert esperar(lambda: d.estado().resultado == "texto")
    estado = d.estado()
    assert estado.texto == "abre o bloco de notas" and estado.fase == "pronta"
    assert mic.fechado == 1  # o microfone fecha ao terminar
    assert modelo.audios[-1] > 16_000


def test_pausa_curta_no_meio_nao_encerra_a_frase():
    d, mic, modelo = ligado()
    d.ouvir()

    mic.enviar(pcm_de(1.0, 0.5))
    mic.enviar(pcm_de(0.1, 0.0))  # menor que 0,3 s
    mic.enviar(pcm_de(1.0, 0.5))
    assert d.estado().fase == "ouvindo"
    mic.enviar(pcm_de(0.5, 0.0))

    assert esperar(lambda: d.estado().resultado == "texto")
    assert modelo.audios[-1] >= 2 * 16_000


def test_terminar_a_mao_transcreve_o_que_foi_captado():
    d, mic, _ = ligado()
    d.ouvir()
    mic.enviar(pcm_de(1.5, 0.5))

    d.terminar()

    assert esperar(lambda: d.estado().resultado == "texto")


def test_so_silencio_desiste_sem_chamar_o_modelo(monkeypatch):
    monkeypatch.setattr(ditado, "SEM_FALA_S", 1.0)
    d, mic, modelo = ligado()
    chamadas = len(modelo.audios)
    d.ouvir()

    mic.enviar(pcm_de(1.2, 0.0))

    assert esperar(lambda: d.estado().resultado == "erro")
    assert "Não ouvi" in d.estado().mensagem and len(modelo.audios) == chamadas


def test_fala_longa_para_no_teto(monkeypatch):
    monkeypatch.setattr(ditado, "FALA_MAXIMA_S", 2.0)
    d, mic, _ = ligado()
    d.ouvir()

    mic.enviar(pcm_de(2.5, 0.5))  # sem pausa nenhuma

    assert esperar(lambda: d.estado().resultado == "texto")


def test_microfone_mudo_expira(monkeypatch):
    monkeypatch.setattr(ditado, "SEM_AUDIO_S", 0.2)
    d, _, _ = ligado()
    d.ouvir()

    assert esperar(lambda: d.estado().resultado == "erro")
    assert "não enviou áudio" in d.estado().mensagem


def test_cancelar_descarta_e_fecha_o_microfone():
    d, mic, modelo = ligado()
    chamadas = len(modelo.audios)
    d.ouvir()
    mic.enviar(pcm_de(1.0, 0.5))

    d.cancelar()

    assert esperar(lambda: d.estado().fase == "pronta" and mic.fechado == 1)
    assert d.estado().resultado == "" and len(modelo.audios) == chamadas


def test_fala_sem_texto_vira_erro_claro():
    d, mic, _ = montar(modelo=ModeloFalso(texto=""))
    d.ligar()
    assert esperar(lambda: d.estado().fase == "pronta")
    d.ouvir()
    mic.enviar(pcm_de(1.5, 0.5))
    mic.enviar(pcm_de(0.6, 0.0))

    assert esperar(lambda: d.estado().resultado == "erro")
    assert "Não entendi" in d.estado().mensagem


def test_falha_do_modelo_ao_transcrever_nao_derruba_a_voz():
    d, mic, modelo = montar(modelo=ModeloFalso())
    d.ligar()
    assert esperar(lambda: d.estado().fase == "pronta")
    modelo.erro = ValueError("quebrou")
    d.ouvir()
    mic.enviar(pcm_de(1.5, 0.5))
    mic.enviar(pcm_de(0.6, 0.0))

    assert esperar(lambda: d.estado().resultado == "erro")
    assert d.estado().fase == "pronta" and "Falha" in d.estado().mensagem


def test_sem_microfone_nao_abre_nada_e_nao_deixa_a_voz_presa():
    d, _, _ = ligado(mic=MicFalso(dispositivo=None))

    with pytest.raises(ErroDeVoz, match="microfone"):
        d.ouvir()
    assert d.estado().fase == "pronta"


def test_falha_ao_abrir_o_microfone():
    d, _, _ = ligado(mic=MicFalso(erro_ao_abrir=OSError("ocupado")))

    with pytest.raises(ErroDeVoz, match="abrir"):
        d.ouvir()
    assert d.estado().fase == "pronta"


def test_backend_real_indisponivel_vira_erro_de_voz():
    # O conftest troca o backend real por um que falha: nenhum teste abre o áudio de verdade.
    d = Ditado(
        transcritor=lambda: stt.Transcritor(lambda *a: ModeloFalso(), modelo=stt.VOZ),
        detector=VadFalso,
        modelo_presente=lambda: True,
    )
    d.ligar()
    assert esperar(lambda: d.estado().fase == "pronta")

    with pytest.raises(ErroDeVoz):
        d.ouvir()
    assert d.estado().fase == "pronta"


def test_reconhecer_limpa_o_resultado():
    d, mic, _ = ligado()
    d.ouvir()
    mic.enviar(pcm_de(1.5, 0.5))
    d.terminar()
    assert esperar(lambda: d.estado().resultado == "texto")

    d.reconhecer()

    assert d.estado().resultado == "" and d.estado().texto == ""


def test_desligar_durante_a_escuta_fecha_o_microfone_e_libera():
    d, mic, _ = ligado()
    d.ouvir()
    mic.enviar(pcm_de(0.5, 0.5))

    d.desligar()

    assert mic.fechado == 1 and d.estado().fase == "desligada"


# --- janela ---


@pytest.fixture
def janela(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from app import config
    from app.janela import Janela

    QApplication.instance() or QApplication([])
    config.salvar(config.padrao())
    j = Janela()
    d, mic, _ = montar()
    j.ditado = d
    j.mic = mic
    yield j
    j.close()


def test_botao_liga_e_desliga_a_voz(janela):
    assert janela.botao_microfone.text() == "VOZ" and janela.botao_microfone.isEnabled()

    janela.alternar_voz()
    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    janela._atualizar_voz()
    assert janela.botao_microfone.text() == "VOZ LIGADA"

    janela.alternar_voz()
    assert janela.ditado.estado().fase == "desligada"
    assert janela.botao_microfone.text() == "VOZ"


def test_f9_escuta_e_o_texto_vai_para_a_entrada_sem_enviar(janela):
    janela.alternar_voz()
    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    janela.entrada.setPlainText("por favor")
    enviadas = len(janela.historico.mensagens)

    janela.falar()
    assert janela.ditado.estado().fase == "ouvindo"
    janela._atualizar_voz()
    assert janela.botao_microfone.text() == "OUVINDO"
    janela.mic.enviar(pcm_de(1.5, 0.5))
    janela.falar()  # F9 de novo termina a fala
    assert esperar(lambda: janela.ditado.estado().resultado == "texto")
    janela._atualizar_voz()

    assert janela.entrada.toPlainText() == "por favor abre o bloco de notas"
    assert len(janela.historico.mensagens) == enviadas  # nada foi enviado ao modelo
    assert janela.ditado.estado().resultado == ""  # reconhecido uma vez só


def test_f9_com_a_voz_desligada_liga_sem_abrir_o_microfone(janela):
    janela.falar()

    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    assert janela.mic.receber is None  # a escuta só começa na F9 seguinte


def test_avisos_iguais_no_mesmo_minuto_aparecem_uma_vez(janela):
    for _ in range(3):
        janela.notificacoes.adicionar("aviso", "Pare a gravação antes de usar a voz.")
    janela.notificacoes.adicionar("aviso", "Outra coisa.")

    assert janela.notificacoes.lista.count() == 2


def test_gravando_a_reuniao_a_voz_nao_escuta(janela, monkeypatch):
    janela.alternar_voz()
    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    monkeypatch.setattr(type(janela.gravador), "ativa", property(lambda self: True))

    janela.falar()

    assert janela.ditado.estado().fase == "pronta" and janela.mic.receber is None


def test_transcrevendo_a_reuniao_a_voz_nao_liga(janela):
    janela.processador._mudar(fase="transcrevendo")

    janela.alternar_voz()

    assert janela.ditado.estado().fase == "desligada"


def test_gravacao_que_comeca_cancela_a_escuta(janela, monkeypatch):
    janela.alternar_voz()
    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    janela.falar()
    janela.mic.enviar(pcm_de(0.5, 0.5))
    monkeypatch.setattr(type(janela.gravador), "ativa", property(lambda self: True))

    janela._atualizar_voz()

    assert esperar(lambda: janela.ditado.estado().fase == "pronta" and janela.mic.fechado == 1)


def test_esc_cancela_a_escuta_antes_de_qualquer_outra_coisa(janela):
    janela.alternar_voz()
    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    janela.falar()

    janela.cancelar_ou_fechar()

    assert esperar(lambda: janela.ditado.estado().fase == "pronta" and janela.mic.fechado == 1)


def test_fechar_a_janela_solta_o_microfone_e_o_modelo(janela):
    janela.alternar_voz()
    assert esperar(lambda: janela.ditado.estado().fase == "pronta")
    janela.falar()

    janela.close()

    assert janela.mic.fechado == 1 and janela.ditado.estado().fase == "desligada"


def test_a_voz_nao_e_uma_ferramenta_do_modelo():
    from app.skills import Registro

    nomes = " ".join(Registro().acoes)
    assert "ouvir" not in nomes and "microfone" not in nomes and "voz" not in nomes


# --- modelo e ajustes ---


def test_voz_e_reuniao_sao_modelos_separados_no_cache():
    assert not stt.voz_baixada() and not stt.modelo_baixado()
    pasta = stt.pasta_dos_modelos() / f"models--{stt.VOZ.repositorio}" / "snapshots" / "abc"
    pasta.mkdir(parents=True)
    (pasta / "model.bin").write_bytes(b"x")

    assert stt.voz_baixada() and not stt.modelo_baixado()


def test_ajustes_baixam_o_modelo_da_voz_sem_mexer_no_das_reunioes(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from app import config
    from app.configuracoes import Configuracoes

    QApplication.instance() or QApplication([])
    baixados = []
    monkeypatch.setattr(stt, "baixar_voz", lambda: baixados.append("voz"))
    monkeypatch.setattr(stt, "baixar_modelo", lambda: baixados.append("reuniao"))
    monkeypatch.setattr(stt, "voz_baixada", lambda: bool(baixados))
    dialogo = Configuracoes(config.padrao())
    assert not dialogo.seguranca.botao_voz.isHidden()

    dialogo.seguranca._baixar_voz()
    assert dialogo.seguranca.baixando()
    dialogo.seguranca.baixa_voz.wait()
    QApplication.processEvents()

    assert baixados == ["voz"] and dialogo.seguranca.botao_voz.isHidden()
    assert "baixado e pronto" in dialogo.seguranca.estado_da_voz.text()
