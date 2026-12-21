<?php

namespace App\Servicos\Dashboard;

use Carbon\CarbonImmutable;
use Illuminate\Database\ConnectionInterface;

/**
 * Números do dashboard de vendas (RF05, M7). SQL direto nas tabelas de negócio, sem IA.
 * Mesmo critério do agente: faturamento = soma de vendas.valor_total com status 'concluida';
 * canceladas e pendentes ficam de fora. Os dias seguem o fuso da conexão (FUSO_CLIENTE).
 */
class VendasDashboard
{
    /** Vendas concluídas no período; recebe os dois valores de Periodo::limites(). */
    private static function concluidas(string $tabela = ''): string
    {
        $p = $tabela === '' ? '' : "{$tabela}.";

        return "{$p}status = 'concluida' AND {$p}data_hora >= ?::date AND {$p}data_hora < ?::date";
    }

    public function __construct(private ConnectionInterface $db) {}

    /**
     * @return array{
     *   periodo: string, periodo_anterior: string,
     *   faturamento: float, vendas: int, ticket_medio: ?float,
     *   faturamento_anterior: float, vendas_anterior: int, variacao_percentual: ?float,
     *   por_dia: list<array{dia: string, faturamento: float}>,
     *   por_canal: list<array{nome: string, faturamento: float, vendas: int}>,
     *   por_vendedor: list<array{nome: string, faturamento: float, vendas: int}>
     * }
     */
    public function resumo(Periodo $periodo, ?CarbonImmutable $hoje = null): array
    {
        $anterior = $periodo->anterior($hoje);
        $atual = $this->totais($periodo);
        $antes = $this->totais($anterior);

        return [
            'periodo' => $periodo->texto(),
            'periodo_anterior' => $anterior->texto(),
            'faturamento' => $atual['faturamento'],
            'vendas' => $atual['vendas'],
            'ticket_medio' => $atual['vendas'] ? round($atual['faturamento'] / $atual['vendas'], 2) : null,
            'faturamento_anterior' => $antes['faturamento'],
            'vendas_anterior' => $antes['vendas'],
            'variacao_percentual' => $antes['faturamento'] > 0
                ? round(($atual['faturamento'] - $antes['faturamento']) / $antes['faturamento'] * 100, 1)
                : null,
            'por_dia' => $this->porDia($periodo),
            'por_canal' => $this->agrupado($periodo, "COALESCE(NULLIF(trim(v.canal), ''), 'Sem canal')", ''),
            'por_vendedor' => $this->agrupado($periodo, "COALESCE(d.nome, 'Sem vendedor')", 'LEFT JOIN vendedores d ON d.id = v.vendedor_id'),
        ];
    }

    /** @return array{faturamento: float, vendas: int} */
    private function totais(Periodo $periodo): array
    {
        $linha = $this->db->selectOne(
            'SELECT COALESCE(SUM(valor_total), 0) AS faturamento, COUNT(*) AS vendas FROM vendas WHERE '.self::concluidas(),
            $periodo->limites(),
        );

        return ['faturamento' => (float) $linha->faturamento, 'vendas' => (int) $linha->vendas];
    }

    /** Um ponto por dia do período, com zero nos dias sem venda. */
    private function porDia(Periodo $periodo): array
    {
        $linhas = $this->db->select(
            'SELECT d::date AS dia, COALESCE(x.faturamento, 0) AS faturamento
             FROM generate_series(?::date, ?::date, interval \'1 day\') AS d
             LEFT JOIN (
                 SELECT data_hora::date AS dia, SUM(valor_total) AS faturamento
                 FROM vendas WHERE '.self::concluidas().'
                 GROUP BY 1
             ) x ON x.dia = d::date
             ORDER BY 1',
            [$periodo->inicio->toDateString(), $periodo->fim->toDateString(), ...$periodo->limites()],
        );

        return array_map(fn ($l) => ['dia' => (string) $l->dia, 'faturamento' => (float) $l->faturamento], $linhas);
    }

    /** Faturamento e número de vendas por canal ou vendedor, do maior para o menor. */
    private function agrupado(Periodo $periodo, string $nome, string $join): array
    {
        $linhas = $this->db->select(
            "SELECT {$nome} AS nome, SUM(v.valor_total) AS faturamento, COUNT(*) AS vendas
             FROM vendas v {$join}
             WHERE ".self::concluidas('v')."
             GROUP BY 1
             ORDER BY 2 DESC, 1",
            $periodo->limites(),
        );

        return array_map(fn ($l) => [
            'nome' => (string) $l->nome,
            'faturamento' => (float) $l->faturamento,
            'vendas' => (int) $l->vendas,
        ], $linhas);
    }
}
