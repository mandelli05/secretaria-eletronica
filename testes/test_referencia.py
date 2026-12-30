"""O arquivo que o teste em JavaScript usa tem que ser o que o Python responde hoje."""
import gerar_referencia

from conftest import RAIZ


def test_a_referencia_do_javascript_esta_em_dia():
    gravada = (RAIZ / "testes" / "referencia.json").read_text("utf-8")
    em_dia = gravada == gerar_referencia.em_texto(gerar_referencia.gerar())   # sem comparar no assert: o arquivo é grande
    assert em_dia, "rode: python testes/gerar_referencia.py"
