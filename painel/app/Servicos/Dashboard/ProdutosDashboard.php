<?php

namespace App\Servicos\Dashboard;

use Carbon\CarbonImmutable;
use Illuminate\Database\ConnectionInterface;

/**
 * Números do dashboard de produtos (RF05, M9). SQL direto nas tabelas de negócio, sem IA.
 * Mesmo critério do agente (ferramenta top_produtos): só vendas 'concluida'; valor do item =
 * quantidade × preço unitário − desconto + acréscimo (desconto e acréscimo da venda inteira não são rateados).
 * Margem = valor do item − quantidade × produtos.custo, só para produtos com custo cadastrado; os que não têm
 * ficam de fora da margem e são contados à parte, nunca tratados como custo zero.
 * "Menos vendidos": produtos ativos, incluindo os que não venderam nada no período.
 */
class ProdutosDashboard
{
    public const LIMITE = 10;

    /** Valor de cada item de venda; a mesma fórmula do agente. */
    private const VALOR_ITEM = '(i.quantidade * i.preco_unitario - i.desconto + i.acrescimo)';

    /** Itens de vendas concluídas no período; recebe os dois valores de Periodo::limites(). */
    private const ITENS_DO_PERIODO = "SELECT i.produto_id, i.quantidade, ".self::VALOR_ITEM." AS valor
        FROM itens_venda i JOIN vendas v ON v.id = i.venda_id
        WHERE v.status = 'concluida' AND v.data_hora >= ?::date AND v.data_hora < ?::date";

    public function __construct(private ConnectionInterface $db) {}

    /**
     * @return array{
     *   periodo: string, periodo_anterior: string,
     *   produtos_vendidos: int, itens: float, faturamento: float,
     *   margem: ?float, margem_percentual: ?float, sem_custo: int, faturamento_sem_custo: float,
     *   mais_vendidos: list<array{posicao: int, codigo: string, nome: string, categoria: ?string, quantidade: float,
     *                             faturamento: float, margem: ?float, margem_percentual: ?float, quantidade_anterior: float}>,
     *   menos_vendidos: list<array{codigo: string, nome: string, categoria: ?string, quantidade: float, faturamento: float}>
     * }
     */
    public function resumo(Periodo $periodo, ?CarbonImmutable $hoje = null): array
    {
        $anterior = $periodo->anterior($hoje);
        $totais = $this->db->selectOne(
            'SELECT COUNT(DISTINCT x.produto_id) AS produtos,
                    COALESCE(SUM(x.quantidade), 0) AS itens,
                    COALESCE(SUM(x.valor), 0) AS faturamento,
                    SUM(x.valor) FILTER (WHERE p.custo IS NOT NULL) AS faturamento_com_custo,
                    SUM(x.quantidade * p.custo) AS custo,
                    COUNT(DISTINCT x.produto_id) FILTER (WHERE p.custo IS NULL) AS sem_custo,
                    COALESCE(SUM(x.valor) FILTER (WHERE p.custo IS NULL), 0) AS faturamento_sem_custo
             FROM ('.self::ITENS_DO_PERIODO.') x JOIN produtos p ON p.id = x.produto_id',
            $periodo->limites(),
        );

        [$margem, $percentual] = self::margem($totais->faturamento_com_custo, $totais->custo);

        return [
            'periodo' => $periodo->texto(),
            'periodo_anterior' => $anterior->texto(),
            'produtos_vendidos' => (int) $totais->produtos,
            'itens' => (float) $totais->itens,
            'faturamento' => (float) $totais->faturamento,
            'margem' => $margem,
            'margem_percentual' => $percentual,
            'sem_custo' => (int) $totais->sem_custo,
            'faturamento_sem_custo' => (float) $totais->faturamento_sem_custo,
            'mais_vendidos' => $this->maisVendidos($periodo, $anterior),
            'menos_vendidos' => $this->menosVendidos($periodo),
        ];
    }

    /** Por quantidade; empate desempata por faturamento. Traz a quantidade do período anterior para comparar. */
    private function maisVendidos(Periodo $periodo, Periodo $anterior): array
    {
        $linhas = $this->db->select(
            'SELECT p.codigo, p.nome, p.categoria, a.quantidade, a.faturamento,
                    CASE WHEN p.custo IS NOT NULL THEN a.faturamento END AS faturamento_com_custo,
                    a.quantidade * p.custo AS custo,
                    COALESCE(b.quantidade, 0) AS quantidade_anterior
             FROM (SELECT produto_id, SUM(quantidade) AS quantidade, SUM(valor) AS faturamento
                   FROM ('.self::ITENS_DO_PERIODO.') x GROUP BY produto_id) a
             JOIN produtos p ON p.id = a.produto_id
             LEFT JOIN (SELECT produto_id, SUM(quantidade) AS quantidade
                        FROM ('.self::ITENS_DO_PERIODO.') y GROUP BY produto_id) b ON b.produto_id = a.produto_id
             ORDER BY a.quantidade DESC, a.faturamento DESC, p.nome
             LIMIT '.self::LIMITE,
            [...$periodo->limites(), ...$anterior->limites()],
        );

        return array_map(function ($l, $i) {
            [$margem, $percentual] = self::margem($l->faturamento_com_custo, $l->custo);

            return [
                'posicao' => $i + 1,
                'codigo' => (string) $l->codigo,
                'nome' => (string) $l->nome,
                'categoria' => $l->categoria,
                'quantidade' => (float) $l->quantidade,
                'faturamento' => (float) $l->faturamento,
                'margem' => $margem,
                'margem_percentual' => $percentual,
                'quantidade_anterior' => (float) $l->quantidade_anterior,
            ];
        }, $linhas, array_keys($linhas));
    }

    /** Produtos ativos do que vendeu menos ao que vendeu mais; quem não vendeu nada vem primeiro. */
    private function menosVendidos(Periodo $periodo): array
    {
        $linhas = $this->db->select(
            'SELECT p.codigo, p.nome, p.categoria, COALESCE(a.quantidade, 0) AS quantidade, COALESCE(a.faturamento, 0) AS faturamento
             FROM produtos p
             LEFT JOIN (SELECT produto_id, SUM(quantidade) AS quantidade, SUM(valor) AS faturamento
                        FROM ('.self::ITENS_DO_PERIODO.') x GROUP BY produto_id) a ON a.produto_id = p.id
             WHERE p.ativo
             ORDER BY 4, 5, p.nome
             LIMIT '.self::LIMITE,
            $periodo->limites(),
        );

        return array_map(fn ($l) => [
            'codigo' => (string) $l->codigo,
            'nome' => (string) $l->nome,
            'categoria' => $l->categoria,
            'quantidade' => (float) $l->quantidade,
            'faturamento' => (float) $l->faturamento,
        ], $linhas);
    }

    /** @return array{0: ?float, 1: ?float} margem em reais e em % do faturamento; null sem custo cadastrado. */
    private static function margem(mixed $faturamento, mixed $custo): array
    {
        if ($faturamento === null || $custo === null) {
            return [null, null];
        }
        $margem = round((float) $faturamento - (float) $custo, 2);

        return [$margem, (float) $faturamento > 0 ? round($margem / (float) $faturamento * 100, 1) : null];
    }
}
