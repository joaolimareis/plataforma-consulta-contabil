from core.filtros import Filtro


def test_filtros_somam_sql_parametros_e_resumo():
    a = Filtro(" AND f.x = :x", {"x": 1}, ["X é 1"])
    b = Filtro(" AND f.y = ANY(:y)", {"y": [2, 3]}, ["Y em 2, 3"])
    c = a + b
    assert c.sql == " AND f.x = :x AND f.y = ANY(:y)"
    assert c.params == {"x": 1, "y": [2, 3]}
    assert c.resumo == ["X é 1", "Y em 2, 3"]
