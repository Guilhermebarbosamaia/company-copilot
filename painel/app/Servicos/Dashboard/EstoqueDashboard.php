<?php

namespace App\Servicos\Dashboard;

use Carbon\CarbonImmutable;
use Illuminate\Database\ConnectionInterface;

/**
 * Números do dashboard de estoque (RF05, M8). SQL direto nas tabelas de negócio, sem IA.
 * Mesmo critério do agente (ferramenta estoque_baixo): só produtos ativos; "abaixo do mínimo" é
 * quantidade atual ≤ estoque mínimo, zerados primeiro; produto sem mínimo cadastrado não é avaliado.
 * "Parado": produto ativo com estoque e sem venda concluída nos últimos N dias (até hoje, no fuso do cliente).
 */
class EstoqueDashboard
{
    public const DIAS_PARADO = [30, 60, 90, 180];

    public function __construct(private ConnectionInterface $db) {}

    /**
     * @return array{
     *   ativos: int, zerados: int, sem_minimo: int, atualizado_em: ?string, dias_parado: int,
     *   abaixo: list<array{codigo: string, nome: string, categoria: ?string, atual: float, minimo: float, falta: float}>,
     *   parados: list<array{codigo: string, nome: string, categoria: ?string, atual: float, ultima_venda: ?string, dias: ?int}>
     * }
     */
    public function resumo(CarbonImmutable $hoje, int $diasParado): array
    {
        $hoje = $hoje->startOfDay();
        $totais = $this->db->selectOne(
            "SELECT COUNT(*) AS ativos,
                    COUNT(*) FILTER (WHERE e.quantidade_atual <= 0) AS zerados,
                    COUNT(*) FILTER (WHERE e.estoque_minimo IS NULL) AS sem_minimo,
                    to_char(MAX(e.atualizado_em), 'DD/MM/YYYY HH24:MI') AS atualizado_em
             FROM estoque e JOIN produtos p ON p.id = e.produto_id
             WHERE p.ativo",
        );

        return [
            'ativos' => (int) $totais->ativos,
            'zerados' => (int) $totais->zerados,
            'sem_minimo' => (int) $totais->sem_minimo,
            'atualizado_em' => $totais->atualizado_em,
            'dias_parado' => $diasParado,
            'abaixo' => $this->abaixoDoMinimo(),
            'parados' => $this->parados($hoje, $diasParado),
        ];
    }

    private function abaixoDoMinimo(): array
    {
        $linhas = $this->db->select(
            'SELECT p.codigo, p.nome, p.categoria, e.quantidade_atual AS atual, e.estoque_minimo AS minimo,
                    e.estoque_minimo - e.quantidade_atual AS falta
             FROM estoque e JOIN produtos p ON p.id = e.produto_id
             WHERE p.ativo AND e.estoque_minimo IS NOT NULL AND e.quantidade_atual <= e.estoque_minimo
             ORDER BY (e.quantidade_atual <= 0) DESC, falta DESC, p.nome',
        );

        return array_map(fn ($l) => [
            'codigo' => (string) $l->codigo,
            'nome' => (string) $l->nome,
            'categoria' => $l->categoria,
            'atual' => (float) $l->atual,
            'minimo' => (float) $l->minimo,
            'falta' => (float) $l->falta,
        ], $linhas);
    }

    /** Nunca vendidos primeiro, depois os que estão há mais tempo sem vender. */
    private function parados(CarbonImmutable $hoje, int $dias): array
    {
        $desde = $hoje->subDays($dias - 1)->toDateString();
        $amanha = $hoje->addDay()->toDateString();

        $linhas = $this->db->select(
            "SELECT p.codigo, p.nome, p.categoria, e.quantidade_atual AS atual, u.ultima::date AS ultima_venda
             FROM estoque e
             JOIN produtos p ON p.id = e.produto_id
             LEFT JOIN (
                 SELECT i.produto_id, MAX(v.data_hora) AS ultima
                 FROM itens_venda i JOIN vendas v ON v.id = i.venda_id
                 WHERE v.status = 'concluida' AND v.data_hora < ?::date
                 GROUP BY i.produto_id
             ) u ON u.produto_id = p.id
             WHERE p.ativo AND e.quantidade_atual > 0 AND (u.ultima IS NULL OR u.ultima < ?::date)
             ORDER BY u.ultima NULLS FIRST, p.nome",
            [$amanha, $desde],
        );

        return array_map(function ($l) use ($hoje) {
            $ultima = $l->ultima_venda ? CarbonImmutable::createFromFormat('!Y-m-d', (string) $l->ultima_venda, $hoje->getTimezone()) : null;

            return [
                'codigo' => (string) $l->codigo,
                'nome' => (string) $l->nome,
                'categoria' => $l->categoria,
                'atual' => (float) $l->atual,
                'ultima_venda' => $ultima?->format('d/m/Y'),
                'dias' => $ultima ? (int) $ultima->diffInDays($hoje) : null,
            ];
        }, $linhas);
    }
}
