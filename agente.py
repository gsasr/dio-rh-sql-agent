"""Perguntas em português sobre a Lume Circuitos. Python 3.10 ou superior."""
import csv
import json
import math
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from contextlib import closing
from pathlib import Path

PASTA = Path(__file__).resolve().parent
MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
UNIDADES = ("Montagem", "Logística", "Engenharia", "Corporativo", "Serviços")
IGNORAR = set("""a o as os em de da do das dos no na nos nas foi foram e ha houve era eram
qual quais quanto quantas quantos informe mostre traga quero saber ver me diga tivemos
no ano mes empresa toda geral total consolidado acumulado periodo para um uma por favor
temos nossa nosso nossas nossos registrado registrada unidade unidades ate ao""".split())

# Exemplos rotulados. Um vizinho mais próximo no espaço TF-IDF.
EXEMPLOS = {
    "headcount": ["empregados", "quadro", "quadro de pessoal", "quadro final", "headcount", "efetivo",
                  "quantas pessoas ativas", "colaboradores ativos", "funcionários no fechamento",
                  "tamanho da equipe", "pessoas no fim", "quadro no encerramento"],
    "payroll": ["folha", "folha de pagamento", "valor da folha", "gasto com a folha",
                "custo de pessoal", "gasto com pessoal", "despesa com pessoal", "gastos com a folha"],
    "voluntary": ["turnover voluntário", "rotatividade voluntária", "taxa de saídas voluntárias",
                  "taxa de desligamentos voluntários", "índice de rotatividade voluntária"],
    "involuntary": ["turnover involuntário", "rotatividade involuntária", "taxa de saídas involuntárias",
                    "taxa de desligamentos involuntários", "índice de rotatividade involuntária"],
    "turnoverCost": ["custo de pedidos de demissão", "custo de saídas voluntárias", "custo estimado dos desligamentos voluntários",
                     "custo do turnover voluntário", "custo da rotatividade voluntária",
                     "impacto financeiro das saídas voluntárias", "quanto custaram as saídas voluntárias"],
    "departures": ["saídas voluntárias", "desligamentos voluntários", "pedidos de demissão",
                   "pessoas que pediram demissão", "número de saídas voluntárias", "demissões a pedido"],
    "overtime": ["horas extras", "horas extraordinárias", "volume de horas extras",
                 "quantidade de horas extras", "horas adicionais"],
}
TAXA = "200.0 * COUNT(DISTINCT month) * SUM({campo}) / NULLIF(SUM(opening + headcount),0)"
# Somente expressões controladas pelo programa chegam à consulta.
METRICAS = {
    "headcount": ("Quadro no fechamento", "pessoas", "SUM(CASE WHEN month = :fim THEN headcount ELSE 0 END)"),
    "payroll": ("Custo de pessoal", "R$", "SUM(payroll)"),
    "voluntary": ("Turnover voluntário", "%", TAXA.format(campo="voluntary")),
    "involuntary": ("Turnover involuntário", "%", TAXA.format(campo="involuntary")),
    "turnoverCost": ("Custo estimado das saídas voluntárias (3 salários)", "R$", "3 * SUM(exitSalary)"),
    "departures": ("Saídas voluntárias", "pessoas", "SUM(voluntary)"),
    "overtime": ("Horas extras", "h", "SUM(overtime)"),
}


class Revisar(ValueError):
    """A pergunta exige esclarecimento antes de consultar a base."""


def normalizar(s):
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


def termos(s):
    return set(normalizar(s).split()) - IGNORAR


class Classificador:
    def __init__(self, rotulos):
        docs = [(k, termos(s)) for k, exemplos in rotulos.items() for s in exemplos]
        freq = Counter(t for _, doc in docs for t in doc)
        self.idf = {t: 1 + math.log((len(docs) + 1) / (n + 1)) for t, n in freq.items()}
        self.vizinhos = [(k, self.vetor(doc)) for k, doc in docs]

    def vetor(self, palavras):
        pesos = {t: self.idf[t] for t in sorted(palavras)}
        norma = math.sqrt(sum(x*x for x in pesos.values()))
        return {t: v / norma for t, v in pesos.items()}

    def prever(self, palavras):
        if not palavras or palavras - self.idf.keys():
            raise Revisar("Detalhe um indicador e use apenas ano, mês ou unidade disponíveis.")
        q = self.vetor(palavras)
        notas = {}
        for k, d in self.vizinhos:
            cos = sum(v * d.get(t, 0) for t, v in q.items())
            notas[k] = max(notas.get(k, 0), cos)
        (classe, nota), (_, segunda) = sorted(notas.items(), key=lambda p: -p[1])[:2]
        if nota < 0.68 or nota - segunda < 0.055:
            raise Revisar("Indicador pouco claro. Informe uma única medida, por exemplo custo de pessoal.")
        return classe, round(nota, 4)


MODELO = Classificador(EXEMPLOS)


def interpretar(pergunta):
    s = normalizar(re.sub(r"\bé\b", " ", pergunta, flags=re.I))
    if len(pergunta) > 240 or re.search(r"[^a-z0-9 ?,!.]|\b(select|delete|drop|update|pragma|insert|alter|union|apague|altere|exclua)\b", s):
        raise Revisar("Use uma pergunta curta em português. Comandos não são aceitos.")
    tokens = re.findall(r"[a-z]+|\d+", s)
    if set(tokens) & {"cpf", "nome", "nomes", "salario", "salarios", "matricula", "quem", "individual", "email"}:
        raise Revisar("Somente indicadores agregados. Dados individuais ficam fora do escopo.")
    anos = [t for t in tokens if t.isdigit()]
    if len(anos) != 1 or anos[0] not in {"2024", "2025"}:
        raise Revisar("Indique um único ano disponível, 2024 ou 2025.")
    ano = anos[0]
    meses = [t for t in tokens if t in MESES]
    if len(meses) > 1 or set(tokens) & {"ate", "desde", "antes", "apos", "entre", "exceto", "sem", "menos"}:
        raise Revisar("Use um ano completo ou um único mês por extenso e ano.")
    inicio, fim = ano + "-01", ano + "-12"
    if meses:
        inicio = fim = f"{ano}-{MESES.index(meses[0])+1:02d}"
    unidades = [u for u in UNIDADES if normalizar(u) in tokens]
    agrupar = bool(re.search(r"\b(por unidade|por unidades|cada unidade)\b", s))
    if len(unidades) > 1 or (agrupar and unidades):
        raise Revisar("Escolha uma unidade ou peça o detalhamento por unidade.")
    unidade = unidades[0] if unidades else None
    if "unidade" in tokens and not (unidade or agrupar):
        raise Revisar("Indique qual unidade ou use 'por unidade'.")
    p = set(tokens) - IGNORAR - {ano, "cada", *meses, *(normalizar(u) for u in unidades)}
    voluntaria = bool(p & {"voluntario", "voluntaria", "voluntarios", "voluntarias"})
    involuntaria = bool(p & {"involuntario", "involuntaria", "involuntarios", "involuntarias"})
    if p & {"turnover", "rotatividade", "desligamentos", "saidas"} and voluntaria == involuntaria:
        raise Revisar("Especifique se a rotatividade é voluntária ou involuntária.")
    if p and p <= {"custo", "gasto", "gastos", "despesa", "pessoal", "valor", "total"} and ("pessoal" not in p or len(p) < 2):
        raise Revisar("Você quer o custo de pessoal ou o custo estimado das saídas voluntárias?")
    if "e" in tokens or "ou" in tokens:
        raise Revisar("Pergunte sobre um indicador e um recorte por vez.")
    temas = (
        {"horas", "extras", "extraordinarias"},
        {"folha", "pagamento"},
        {"headcount", "quadro", "efetivo", "equipe", "ativos", "ativas"},
        {"turnover", "rotatividade", "demissao", "demissoes", "saidas", "desligamentos"},
    )
    if sum(bool(p & tema) for tema in temas) > 1:
        raise Revisar("Informe somente um indicador por vez.")
    classe, nota = MODELO.prever(p)
    if classe == "payroll" and not (p & {"folha", "pessoal"}):
        raise Revisar("Para consultar a folha, especifique custo de pessoal.")
    if classe == "turnoverCost" and not (voluntaria or "demissao" in p):
        raise Revisar("Indique se o custo desejado é o das saídas voluntárias.")
    if involuntaria and classe != "involuntary":
        raise Revisar("Para saídas involuntárias, solicite a taxa de rotatividade.")
    if classe == "involuntary" and not p & {"turnover", "rotatividade", "taxa", "indice"}:
        raise Revisar("Posso calcular a taxa de rotatividade involuntária. É esse o indicador?")
    if p & {"custo", "gasto", "gastos", "despesa", "custaram", "financeiro"} and classe not in {"payroll", "turnoverCost"}:
        raise Revisar("Posso estimar o custo das saídas voluntárias ou somar a folha.")
    if "taxa" in p and classe not in {"voluntary", "involuntary"}:
        raise Revisar("Especifique qual taxa de rotatividade deseja consultar.")
    return classe, nota, inicio, fim, unidade, agrupar


def conectar():
    with (PASTA / "dados/lume.csv").open(encoding="utf-8", newline="") as arquivo:
        linhas = [(mes, un, *map(int, nums)) for mes, un, *nums in list(csv.reader(arquivo))[1:]]
    grade = {(f"{ano}-{m:02d}", u) for ano in (2024, 2025) for m in range(1, 13) for u in UNIDADES}
    if len(linhas) != len(grade) or {(r[0], r[1]) for r in linhas} != grade:
        raise ValueError("Painel incompleto ou duplicado.")
    for _, _, op, hc, vol, folha, sal, adm, inv, horas in linhas:
        if min(op, hc) < 15 or min(vol, folha, sal, adm, inv, horas) < 0 or hc != op + adm - vol - inv:
            raise ValueError("Revise a conciliação do quadro e o tamanho mínimo das unidades.")
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE TABLE mensal(month TEXT, unit TEXT, opening INTEGER, headcount INTEGER,
        voluntary INTEGER, payroll INTEGER, exitSalary INTEGER, hires INTEGER, involuntary INTEGER,
        overtime INTEGER, PRIMARY KEY(month, unit))""")
    db.executemany("INSERT INTO mensal VALUES(?,?,?,?,?,?,?,?,?,?)", linhas)
    db.commit()
    db.execute("PRAGMA query_only = ON")
    permitidas = {"sum", "count", "nullif"}
    def autorizar(acao, tabela, funcao, *_):
        if (acao == sqlite3.SQLITE_SELECT or
                (acao == sqlite3.SQLITE_READ and tabela == "mensal") or
                (acao == sqlite3.SQLITE_FUNCTION and funcao in permitidas)):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    db.set_authorizer(autorizar)
    return db


def consultar(db, pergunta):
    try:
        k, similaridade, inicio, fim, unidade, detalhar = interpretar(pergunta)
    except Revisar as erro:
        return {"status": "revisar", "mensagem": str(erro)}
    titulo, medida, expr = METRICAS[k]
    grupo = "unit" if detalhar else "CASE WHEN :unidade IS NULL THEN 'Todas' ELSE :unidade END"
    sql = (f"SELECT {grupo} AS unidade, {expr} AS valor\n"
           "FROM mensal WHERE month BETWEEN :inicio AND :fim\n"
           "  AND (:unidade IS NULL OR unit = :unidade)")
    if detalhar:
        sql += "\nGROUP BY unit ORDER BY unit"
    params = {"inicio": inicio, "fim": fim, "unidade": unidade}
    linhas = [dict(zip(("unidade", "valor"), r)) for r in db.execute(sql, params)]
    return {"status": "ok", "indicador": k, "titulo": titulo, "medida": medida, "linhas": linhas,
            "similaridade": similaridade, "sql": sql, "parametros": params}


def formatar(valor, medida):
    if valor is None:
        return "indisponível"
    n = (f"{valor:,.2f}" if medida in {"%", "R$"} else f"{valor:,}").translate(str.maketrans(".,", ",."))
    return f"R$ {n}" if medida == "R$" else f"{n}%" if medida == "%" else f"{n} {medida}"


def mostrar(res):
    if res["status"] != "ok":
        print("Revisar pergunta —", res["mensagem"])
        return
    p = res["parametros"]
    print(f"{res['titulo']} | {p['inicio']} a {p['fim']} | Lume Circuitos • dados fictícios")
    for r in res["linhas"]:
        print(f"  {r['unidade']} — {formatar(r['valor'], res['medida'])}")
    print("\nSQL\n" + res["sql"])
    print("Parâmetros", json.dumps(p, ensure_ascii=False))
    print("Similaridade com o exemplo de referência", res["similaridade"])


if __name__ == "__main__":
    with closing(conectar()) as banco:
        if len(sys.argv) > 1:
            mostrar(consultar(banco, " ".join(sys.argv[1:])))
        else:
            print("Lume Circuitos | Exemplo: Qual foi o turnover voluntário por unidade em 2025?")
            print("Deixe a pergunta vazia para sair.")
            while True:
                try:
                    pergunta = input("\nPergunta > ").strip()
                except (EOFError, KeyboardInterrupt):
                    break
                if not pergunta:
                    break
                mostrar(consultar(banco, pergunta))
