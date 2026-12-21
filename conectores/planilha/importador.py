"""Importa planilhas para o modelo padrão com upsert (reimportar não duplica).

Roda com o papel copilot_conector: insere e atualiza, nunca apaga.
Cada linha é gravada num savepoint: uma linha inválida é rejeitada sem derrubar o resto.
"""

from __future__ import annotations

import json
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from conectores.planilha.conversao import FormatosConflitantes, detectar_formato, normalizar_nome, para_decimal
from conectores.planilha.leitura import EXTENSOES, ler
from conectores.planilha.modelo import ARQUIVOS_PADRAO, ENTIDADES, Entidade
from conectores.planilha.relatorio import Rejeicao, Relatorio, ResultadoArquivo

FUSO_PADRAO = "America/Sao_Paulo"


class Mapeamento:
    """Como as planilhas de um cliente se chamam e como nomeiam as colunas.

    Formato (tudo opcional), normalmente vindo de um JSON em clientes/<nome>/:
        {
          "arquivos": {"cadastro_de_produtos": "produtos"},
          "colunas": {"produtos": {"Descrição": "nome", "Cód.": "codigo"}}
        }
    Os nomes de docs/modelo-dados.md (e alguns apelidos) sempre são aceitos.
    """

    def __init__(self, config: dict | None = None):
        config = config or {}
        self.arquivos = dict(ARQUIVOS_PADRAO)
        for arquivo, entidade in config.get("arquivos", {}).items():
            self._checar_entidade(entidade)
            self.arquivos[normalizar_nome(arquivo)] = entidade
        self.colunas: dict[str, dict[str, str]] = {}
        for nome, entidade in ENTIDADES.items():
            mapa = {normalizar_nome(c): c for c in entidade.campos}
            mapa |= {normalizar_nome(a): c for a, c in entidade.apelidos.items()}
            for coluna, campo in config.get("colunas", {}).get(nome, {}).items():
                if campo not in entidade.campos:
                    raise ValueError(f"mapeamento: {nome} não tem o campo {campo!r}")
                mapa[normalizar_nome(coluna)] = campo
            self.colunas[nome] = mapa
        for nome in config.get("colunas", {}):
            self._checar_entidade(nome)

    @classmethod
    def de_arquivo(cls, caminho: Path) -> "Mapeamento":
        return cls(json.loads(Path(caminho).read_text(encoding="utf-8")))

    @staticmethod
    def _checar_entidade(nome: str) -> None:
        if nome not in ENTIDADES:
            raise ValueError(f"mapeamento: tipo de planilha desconhecido {nome!r}")

    def entidade_do_arquivo(self, caminho: Path) -> str | None:
        return self.arquivos.get(normalizar_nome(caminho.stem))


def importar(
    conn: psycopg.Connection,
    caminho: str | Path,
    mapeamento: Mapeamento | dict | None = None,
    fuso: str = FUSO_PADRAO,
) -> Relatorio:
    """Importa um arquivo ou todos os arquivos de uma pasta e faz commit por arquivo."""
    if not isinstance(mapeamento, Mapeamento):
        mapeamento = Mapeamento(mapeamento)
    caminho = Path(caminho)
    arquivos = sorted(p for p in caminho.iterdir() if p.is_file()) if caminho.is_dir() else [caminho]

    relatorio = Relatorio()
    por_entidade: dict[str, list[Path]] = {}
    for arquivo in arquivos:
        if arquivo.suffix.lower() not in EXTENSOES:
            if arquivo.suffix.lower() == ".xls":
                relatorio.avisos.append(f"{arquivo.name}: .xls não é suportado; salve como .xlsx ou .csv")
            continue
        entidade = mapeamento.entidade_do_arquivo(arquivo)
        if entidade is None:
            relatorio.avisos.append(f"{arquivo.name}: não sei que tipo de dado é; arquivo ignorado")
            continue
        por_entidade.setdefault(entidade, []).append(arquivo)

    # Datas sem fuso na planilha são interpretadas no fuso do cliente.
    conn.execute(sql.SQL("SET TIME ZONE {}").format(sql.Literal(fuso)))
    for nome, entidade in ENTIDADES.items():  # ordem de dependência
        origem: dict[tuple, str] = {}  # item já gravado nesta importação -> arquivo de onde veio
        for arquivo in por_entidade.get(nome, []):
            resultado = _importar_arquivo(conn, arquivo, nome, entidade, mapeamento.colunas[nome], origem)
            conn.commit()
            relatorio.arquivos.append(resultado)
            relatorio.avisos.extend(f"{arquivo.name}: {aviso}" for aviso in resultado.avisos)
    return relatorio


def _importar_arquivo(conn, arquivo: Path, nome: str, entidade: Entidade, mapa: dict[str, str],
                      origem: dict[tuple, str]) -> ResultadoArquivo:
    resultado = ResultadoArquivo(arquivo=arquivo.name, entidade=nome)
    try:
        df = ler(arquivo)
    except Exception as e:  # planilha corrompida, formato inesperado...
        resultado.rejeicoes.append(Rejeicao(arquivo.name, 0, f"não foi possível ler o arquivo: {e}"))
        return resultado

    colunas = {c: mapa.get(normalizar_nome(c)) for c in df.columns}
    faltando = [c for c in entidade.obrigatorios if c not in colunas.values()]
    if faltando:
        resultado.rejeicoes.append(
            Rejeicao(arquivo.name, 1, "colunas obrigatórias ausentes: " + ", ".join(faltando))
        )
        return resultado

    # O formato dos números é decidido pela coluna inteira, antes de gravar qualquer linha.
    formatos: dict[str, str] = {}
    for coluna, campo in colunas.items():
        if campo is None or entidade.campos[campo] is not para_decimal:
            continue
        try:
            formatos[coluna], aviso = detectar_formato(coluna, df[coluna].tolist())
        except FormatosConflitantes as e:
            resultado.rejeicoes.append(Rejeicao(arquivo.name, e.linha, str(e)))
            continue
        if aviso:
            resultado.avisos.append(aviso)
    if resultado.rejeicoes:
        return resultado

    ids: dict[tuple[str, str], int] = {}
    grupos: dict[object, list[tuple[int, dict]]] = {}  # o que vira um registro -> [(linha, valores)]
    for indice, linha in enumerate(df.to_dict("records")):
        numero_linha = indice + 2  # linha 1 é o cabeçalho
        if not any(linha.values()):
            continue
        try:
            valores = _converter(linha, colunas, formatos, entidade, conn, ids)
        except ValueError as e:
            resultado.rejeicoes.append(Rejeicao(arquivo.name, numero_linha, str(e)))
            continue
        chave = tuple(valores[c] for c in entidade.conflito) if entidade.juntar else numero_linha
        grupos.setdefault(chave, []).append((numero_linha, valores))

    repetidos: dict[str, int] = {}  # arquivo anterior -> itens que este arquivo substituiu
    for chave, linhas in grupos.items():
        try:
            valores = entidade.juntar([v for _, v in linhas]) if entidade.juntar else linhas[0][1]
            inserida = _gravar(conn, entidade, valores)
        except (ValueError, psycopg.Error) as e:
            motivo = str(e)
            if isinstance(e, psycopg.Error):
                motivo = f"recusada pelo banco: {e.diag.message_primary or e}"
            resultado.rejeicoes.extend(Rejeicao(arquivo.name, numero, motivo) for numero, _ in linhas)
            continue
        if inserida:
            resultado.inseridas += 1
        else:
            resultado.atualizadas += 1
        resultado.somadas += len(linhas) - 1
        if entidade.juntar:
            if chave in origem:
                repetidos[origem[chave]] = repetidos.get(origem[chave], 0) + 1
            origem[chave] = arquivo.name
    resultado.rejeicoes.sort(key=lambda r: r.linha)
    for anterior, n in repetidos.items():
        resultado.avisos.append(
            f"{n} {'item já veio' if n == 1 else 'itens já vieram'} de {anterior} (mesma venda e produto); "
            "não somei os dois arquivos: valeu este arquivo"
        )
    return resultado


def _converter(linha: dict, colunas: dict, formatos: dict, entidade: Entidade, conn, ids: dict) -> dict:
    """Converte uma linha da planilha em {coluna_do_banco: valor}. Erros viram ValueError."""
    valores: dict[str, object] = {}
    extras: dict[str, str] = {}
    for coluna, texto in linha.items():
        campo = colunas[coluna]
        if campo is None:
            if texto:
                extras[coluna] = texto
            continue
        if texto == "":
            continue
        try:
            if coluna in formatos:
                valores[campo] = para_decimal(texto, formatos[coluna])
            else:
                valores[campo] = entidade.campos[campo](texto)
        except ValueError as e:
            raise ValueError(f"{campo}: {e}") from None

    vazios = [c for c in entidade.obrigatorios if valores.get(c) in (None, "")]
    if vazios:
        raise ValueError("campo obrigatório vazio: " + ", ".join(vazios))

    for campo, ref in entidade.referencias.items():
        if campo not in valores:
            continue
        codigo = valores.pop(campo)
        valores[ref.coluna_banco] = _buscar_id(conn, ref, codigo, ids)

    if entidade.carimbo and entidade.carimbo not in valores:
        valores[entidade.carimbo] = sql.SQL("now()")
    valores["extras"] = Jsonb(extras)
    return valores


def _buscar_id(conn, ref, codigo: str, ids: dict) -> int:
    chave = (ref.tabela, codigo)
    if chave not in ids:
        consulta = sql.SQL("SELECT id FROM {} WHERE {} = %s").format(
            sql.Identifier(ref.tabela), sql.Identifier(ref.chave)
        )
        linha = conn.execute(consulta, (codigo,)).fetchone()
        if linha is None:
            raise ValueError(f"{ref.rotulo} {codigo!r} não encontrad{'a' if ref.feminino else 'o'}")
        ids[chave] = linha[0]
    return ids[chave]


def _gravar(conn, entidade: Entidade, valores: dict) -> bool:
    """Upsert de uma linha. Devolve True se inseriu, False se atualizou.

    Só as colunas presentes na linha são gravadas: célula vazia não apaga valor existente.
    Os extras novos se juntam aos antigos.
    """
    nomes = list(valores)
    marcadores = [v if isinstance(v, sql.Composable) else sql.Placeholder() for v in valores.values()]
    params = [v for v in valores.values() if not isinstance(v, sql.Composable)]
    tabela = sql.Identifier(entidade.tabela)
    atualizar = [
        sql.SQL("{c} = {t}.{c} || EXCLUDED.{c}").format(c=sql.Identifier(n), t=tabela)
        if n == "extras"
        else sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(n))
        for n in nomes
        if n not in entidade.conflito
    ]
    comando = sql.SQL(
        "INSERT INTO {t} ({cols}) VALUES ({vals}) ON CONFLICT ({conf}) DO UPDATE SET {upd} "
        "RETURNING (xmax = 0) AS inserida"
    ).format(
        t=tabela,
        cols=sql.SQL(", ").join(map(sql.Identifier, nomes)),
        vals=sql.SQL(", ").join(marcadores),
        conf=sql.SQL(", ").join(map(sql.Identifier, entidade.conflito)),
        upd=sql.SQL(", ").join(atualizar),
    )
    with conn.transaction():  # savepoint: erro do banco descarta só esta linha
        return conn.execute(comando, params).fetchone()[0]
