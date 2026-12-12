import pynvml
import pytest
from PySide6.QtWidgets import QApplication

from app import metricas, tema
from app.metricas import Gpu, LeitorGpu, Metricas, Monitor
from app.paineis import PainelGpu, PainelSistema, cor_da_barra

GIB = 1024**3


@pytest.fixture
def app_qt():
    return QApplication.instance() or QApplication([])


def _metricas(cpu=41.94, gpu=None):
    return Metricas(cpu, 33.0, 5 * GIB, 16 * GIB, gpu)


@pytest.mark.parametrize(
    ("percentual", "cor"),
    [(0, tema.ACCENT), (80, tema.ACCENT), (80.1, tema.WARN), (95, tema.WARN), (95.1, tema.DANGER)],
)
def test_cor_da_barra(percentual, cor):
    assert cor_da_barra(percentual) == cor


def test_painel_sistema(app_qt):
    painel = PainelSistema(animar=False)

    painel.atualizar(_metricas())

    assert painel.cpu.valor.text() == "41,9%"
    assert painel.ram.valor.text() == "33,0%"
    assert painel.detalhe.text() == "5,0 GB de 16,0 GB"
    assert painel.cpu.barra.percentual == pytest.approx(41.94)


def test_sem_gpu(app_qt):
    painel = PainelGpu(animar=False)

    painel.atualizar(_metricas(gpu=None))

    assert not painel.ausente.isHidden()
    assert painel.uso.isHidden()


def test_campo_que_a_placa_nao_informa(app_qt):
    painel = PainelGpu(animar=False)

    painel.atualizar(_metricas(gpu=Gpu(uso=7, vram_usada=GIB, vram_total=8 * GIB)))

    assert painel.uso.valor.text() == "7,0%"
    assert painel.vram.valor.text() == "12,5%"
    assert painel.detalhe.text() == "1,0 de 8,0 GB · —"


def _erro(*_):
    raise pynvml.NVMLError(pynvml.NVML_ERROR_NOT_SUPPORTED)


def test_nvml_indisponivel(monkeypatch):
    monkeypatch.setattr(pynvml, "nvmlInit", _erro)

    leitor = LeitorGpu()

    assert leitor.ler() is None
    leitor.fechar()


def test_temperatura_nao_suportada_so_afeta_o_campo(monkeypatch):
    memoria = type("Memoria", (), {"used": GIB, "total": 8 * GIB})
    uso = type("Uso", (), {"gpu": 3})
    for nome, funcao in {
        "nvmlInit": lambda: None,
        "nvmlShutdown": lambda: None,
        "nvmlDeviceGetHandleByIndex": lambda _: object(),
        "nvmlDeviceGetUtilizationRates": lambda _: uso,
        "nvmlDeviceGetMemoryInfo": lambda _, version=None: memoria,
        "nvmlDeviceGetTemperature": _erro,
    }.items():
        monkeypatch.setattr(pynvml, nome, funcao)

    assert LeitorGpu().ler() == Gpu(3, GIB, 8 * GIB, None)


def test_driver_sem_memoria_v2_usa_a_v1(monkeypatch):
    memoria = type("Memoria", (), {"used": GIB, "total": 8 * GIB})

    def ler_memoria(_, version=None):
        if version is not None:
            _erro()
        return memoria

    monkeypatch.setattr(pynvml, "nvmlInit", lambda: None)
    monkeypatch.setattr(pynvml, "nvmlDeviceGetHandleByIndex", lambda _: object())
    monkeypatch.setattr(pynvml, "nvmlDeviceGetMemoryInfo", ler_memoria)
    for nome in ("nvmlDeviceGetUtilizationRates", "nvmlDeviceGetTemperature"):
        monkeypatch.setattr(pynvml, nome, _erro)

    assert LeitorGpu().ler() == Gpu(None, GIB, 8 * GIB, None)


def test_cpu_vem_do_psutil_desde_a_leitura_anterior(monkeypatch):
    leituras = iter([0.0, 21.0])
    monkeypatch.setattr(metricas.psutil, "cpu_percent", lambda _: next(leituras))
    monkeypatch.setattr(pynvml, "nvmlInit", _erro)

    assert Monitor().ler().cpu == 21.0
