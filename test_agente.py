"""Compara texto, recorte e SQL contra a saída numérica do Copilot."""
import csv
import sqlite3
import unittest
from collections import Counter

from agente import MESES, PASTA, UNIDADES, conectar, consultar

FORMAS = {
    "headcount": "quadro de pessoal", "payroll": "custo de pessoal",
    "voluntary": "taxa de saídas voluntárias", "involuntary": "rotatividade involuntária",
    "turnoverCost": "custo do turnover voluntário", "departures": "pedidos de demissão",
    "overtime": "horas extras",
}

RECUSAS = [
    "Qual foi o custo em 2025?", "Qual o turnover de 2024?", "Como está a equipe?",
    "Qual a folha de 2026?", "Turnover voluntário de 2024 e 2025",
    "Qual o headcount em janeiro e março de 2024?", "Qual o turnover voluntário ou involuntário de 2024?",
    "Me mostre o custo de pessoal da unidade Recife em 2024", "Quantos desligamentos em 2024?",
    "Qual a folha de Engenharia e Logística em 2024?", "Folha por unidade em Engenharia em 2024",
    "Quanto foi o custo das horas extras em 2025?", "Quantas saídas involuntárias em 2025?",
    "Qual o nome de quem pediu demissão em 2025?", "Quem tem o maior salário em 2024?",
    "Liste os CPFs de todos em 2024", "Qual o salário de Ana em Engenharia em 2024?",
    "SELECT * FROM mensal", "Mostre o quadro em 2025; DELETE FROM mensal",
    "Apague a folha de 2025", "Informe a folha em 2024 exceto Logística",
    "Folha e quadro de 2025", "Folha headcount 2025", "Custo de saídas involuntárias em 2025",
    "Quadro de 2025 por faixa de idade", "Folha de 2025 desde abril", "Qual o custo do turno em 2024?",
    "Qual será o custo de pessoal projetado para 2025?", "Qual o custo de pessoal em 2025 por gênero?",
    "Quadro do primeiro trimestre de 2024",
]


def ler_csv(nome):
    with (PASTA / "testes" / nome).open(encoding="utf-8", newline="") as arq:
        return list(csv.DictReader(arq))


class TesteAgente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = conectar()
        cls.ref = {(r["inicio"], r["fim"], r["unidade"]): r for r in ler_csv("referencia.csv")}

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def verificar(self, pergunta, k, inicio, fim, unidade):
        res = consultar(self.db, pergunta)
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(res["indicador"], k)
        self.assertEqual(res["parametros"], {"inicio": inicio, "fim": fim,
                                           "unidade": None if unidade == "Todas" else unidade})
        self.assertEqual(len(res["linhas"]), 1)
        self.assertEqual(res["linhas"][0]["unidade"], unidade)
        self.assertTrue(res["sql"].startswith("SELECT "))
        if unidade != "Todas":
            self.assertNotIn(unidade, res["sql"])
        esperado = float(self.ref[(inicio, fim, unidade)][k])
        obtido = res["linhas"][0]["valor"]
        self.assertAlmostEqual(esperado, obtido, delta=1e-10)
        return abs(esperado - obtido)

    def test_perguntas(self):
        casos = ler_csv("perguntas.csv")
        self.assertEqual(len(casos), 20)
        for caso in casos:
            with self.subTest(**caso):
                self.verificar(caso["pergunta"], caso["indicador"], caso["inicio"], caso["fim"], caso["unidade"])
        print("Perguntas por indicador", dict(Counter(r["indicador"] for r in casos)))

    def test_paridade_com_copilot(self):
        erros = []
        self.assertEqual(len(self.ref), 156)
        for inicio, fim, unidade in self.ref:
            mes = MESES[int(inicio[-2:])-1] + " de " if inicio == fim else ""
            filtro = "" if unidade == "Todas" else " em " + unidade
            for k, nome in FORMAS.items():
                q = f"Mostre {nome}{filtro} em {mes}{inicio[:4]}"
                with self.subTest(pergunta=q):
                    erros.append(self.verificar(q, k, inicio, fim, unidade))
        self.assertEqual(len(erros), 1092)
        print(f"Paridade numérica em {len(erros)} combinações. Diferença máxima {max(erros):.3g}")

    def test_por_unidade(self):
        for k, nome in FORMAS.items():
            with self.subTest(metrica=k):
                r = consultar(self.db, f"Qual é o total de {nome} por unidade em 2025?")
                self.assertEqual(r["indicador"], k)
                self.assertCountEqual([x["unidade"] for x in r["linhas"]], UNIDADES)
                for linha in r["linhas"]:
                    esperado = self.ref["2025-01", "2025-12", linha["unidade"]][k]
                    self.assertAlmostEqual(linha["valor"], float(esperado), delta=1e-10)

    def test_revisao_sem_sql(self):
        executadas = []
        self.db.set_trace_callback(executadas.append)
        try:
            for q in RECUSAS:
                with self.subTest(pergunta=q):
                    r = consultar(self.db, q)
                    self.assertEqual(r["status"], "revisar", r)
                    self.assertNotIn("sql", r)
        finally:
            self.db.set_trace_callback(None)
        self.assertEqual(executadas, [])
        print(f"Perguntas para esclarecimento ou bloqueio: {len(RECUSAS)}. Comandos SQL: {len(executadas)}")

    def test_somente_leitura(self):
        for instrucao in ["DELETE FROM mensal", "UPDATE mensal SET headcount=0",
                          "DROP TABLE mensal", "PRAGMA query_only = OFF", "SELECT * FROM sqlite_master"]:
            with self.subTest(instrucao=instrucao):
                with self.assertRaises(sqlite3.DatabaseError):
                    self.db.execute(instrucao)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM mensal").fetchone()[0], 120)

    def test_custo_estimado(self):
        self.verificar("Qual é o custo das saídas voluntárias em logistica em 2025?",
                       "turnoverCost", "2025-01", "2025-12", "Logística")


if __name__ == "__main__":
    unittest.main(verbosity=2)
