from core import config


def test_usa_configuracao_de_exemplo():
    assert config.USANDO_EXEMPLO
    assert config.SIGLA == "IEX"
    assert config.ENTIDADES_PERMITIDAS == ["1001", "1002"]
    assert config.ORIGENS == {"catalogo_exemplo.contabilidade": "contabil"}


def test_exemplo_nao_tem_dados_reais():
    texto = config.ARQUIVO.read_text(encoding="utf-8").lower()
    for proibido in ("faama", "adventista", "aasi", "5124", "zz_silver"):
        assert proibido not in texto
