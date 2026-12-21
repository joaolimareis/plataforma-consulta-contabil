import math

from core import ui


def test_numero_no_padrao_brasileiro():
    assert ui.numero(1234567.891) == "1.234.567,89"
    assert ui.numero(-0.5) == "-0,50"
    assert ui.numero(12.34, 1) == "12,3"


def test_numero_sem_menos_zero():
    assert ui.numero(-0.001) == "0,00"
    assert ui.numero(-1e-9, 1) == "0,0"


def test_valores_vazios():
    assert ui.numero(None) == "–"
    assert ui.numero(math.nan) == "–"
    assert ui.brl(10) == "R$ 10,00"
