"""Regressão do braço que atravessava o pescoço da Bia/Bira no HyperFrames."""
import itertools
from pathlib import Path
from xml.etree import ElementTree as ET

from hyperframes.compor import BRACO_D_POSES, apresentador_svg


def test_poses_e_transicoes_nao_cruzam_o_pescoco():
    # Amostra todas as combinações, inclusive retorno ao repouso.
    # Ease sine.inOut só interpola entre 0 e 1, sem extrapolação.
    for a, b in itertools.product(BRACO_D_POSES.values(), repeat=2):
        for i in range(101):
            t = i / 100
            ex, ey, hx, hy, fx, fy = (x + (y - x) * t for x, y in zip(a, b))
            assert 381 <= ex <= 414 and ey >= 474
            assert hx >= ex and hy >= 414
            assert fx >= hx and fy >= 382
            # A mão e o dedo não invadem a cabeça; as extremidades
            # permanecem no lado externo do ombro.
            assert hx - 28 >= 371 and fx - 11 >= 388
    ex, ey, hx, hy, fx, fy = BRACO_D_POSES["repouso"]
    assert 428 < ey < hy and (hx, hy) == (fx, fy)


def test_svg_de_bia_e_bira_tem_repouso_articulado():
    ns = {"s": "http://www.w3.org/2000/svg"}
    for nome in ("bia", "bira"):
        svg = ET.fromstring(apresentador_svg(nome))
        arm = svg.find(".//s:g[@id='ap-bracoD']", ns)
        paths = arm.findall("s:path", ns)
        assert len(paths) == 2
        assert all(p.attrib["d"] == "M353 428 L381 484 L399 546" for p in paths)
        hand = arm.find("s:circle[@id='ap-maoD']", ns)
        assert (hand.attrib["cx"], hand.attrib["cy"]) == ("399", "546")
        assert arm.find("s:g[@id='ap-dedo']", ns).attrib["opacity"] == "0"


def test_compositor_nao_roda_braco_direito_e_retorna_ao_repouso():
    src = (Path(__file__).resolve().parents[1] / "hyperframes/compor.py").read_text()
    assert 'tl.to("#ap-bracoD"' not in src
    assert 'rotation: -128' not in src
    assert 'tl.to("#ap-dedo", {{ rotation' not in src
    assert 'posarBracoD("alto"' in src
    assert src.count('posarBracoD("repouso"') == 2
    assert 'ease:"sine.inOut"' in src
