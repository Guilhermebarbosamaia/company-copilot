<?php

namespace App\Servicos;

/**
 * Converte a spec de gráfico do agente (tipo, eixos, series, dados) no que o Chart.js desenha.
 * Fica em PHP para ser testável; o JavaScript do layout só monta as opções visuais.
 *
 * Spec do agente: {"tipo": "barras"|"linha", "eixos": {"x": "...", "y": "..."},
 *                  "series": ["..."], "dados": [{"rotulo": ..., "<serie>": número}]}
 */
class GraficoChartJs
{
    private const TIPOS = ['barras' => 'bar', 'linha' => 'line'];

    /** Paleta categórica validada (skill dataviz, fundo claro), em ordem fixa. */
    public const CORES = ['#257de0', '#f47230', '#00b894', '#f2a600'];

    private const NOMES = [
        'produto' => 'Produto',
        'dia' => 'Dia',
        'quantidade' => 'Quantidade',
        'quantidade_atual' => 'Quantidade atual',
        'estoque_minimo' => 'Estoque mínimo',
        'faturamento' => 'Faturamento',
        'canceladas' => 'Canceladas',
        'cliente' => 'Cliente',
        'vendedor' => 'Vendedor',
        'canal' => 'Canal',
    ];

    private const MOEDA = ['faturamento', 'valor', 'valor_total', 'valor_cancelado', 'ticket_medio'];

    /** Acima disto, barras viram horizontais para os rótulos caberem. */
    public const BARRAS_HORIZONTAIS_A_PARTIR_DE = 9;

    /**
     * @return array{tipo: string, horizontal: bool, formato: string, eixos: array{x: string, y: string},
     *               rotulos: list<string>, series: list<array{nome: string, cor: string, valores: list<float|null>}>}|null
     *         null quando a spec não dá para desenhar.
     */
    public static function configurar(mixed $spec): ?array
    {
        if (! is_array($spec) || ! isset(self::TIPOS[$spec['tipo'] ?? null])) {
            return null;
        }
        $dados = $spec['dados'] ?? null;
        if (! is_array($dados) || $dados === [] || ! array_is_list($dados)) {
            return null;
        }

        $eixoY = (string) ($spec['eixos']['y'] ?? '');
        $series = $spec['series'] ?? [$eixoY];
        if (! is_array($series) || $series === [] || count($series) > count(self::CORES)) {
            return null;
        }

        $rotulos = [];
        $valores = array_fill(0, count($series), []);
        foreach ($dados as $linha) {
            if (! is_array($linha) || ! array_key_exists('rotulo', $linha)) {
                return null;
            }
            $rotulos[] = self::rotulo($linha['rotulo']);
            foreach (array_values($series) as $i => $serie) {
                $v = $linha[$serie] ?? null;
                $valores[$i][] = is_numeric($v) ? (float) $v : null;
            }
        }

        $tipo = self::TIPOS[$spec['tipo']];

        return [
            'tipo' => $tipo,
            'horizontal' => $tipo === 'bar' && count($rotulos) >= self::BARRAS_HORIZONTAIS_A_PARTIR_DE,
            'formato' => in_array($eixoY, self::MOEDA, true) ? 'moeda' : 'numero',
            'eixos' => ['x' => self::nome((string) ($spec['eixos']['x'] ?? '')), 'y' => self::nome($eixoY)],
            'rotulos' => $rotulos,
            'series' => array_map(fn ($serie, $i) => [
                'nome' => self::nome((string) $serie),
                'cor' => self::CORES[$i],
                'valores' => $valores[$i],
            ], array_values($series), array_keys(array_values($series))),
        ];
    }

    public static function nome(string $campo): string
    {
        return self::NOMES[$campo] ?? ucfirst(str_replace('_', ' ', $campo));
    }

    /** Datas ISO (2026-12-07) viram 07/12; o resto vira texto. */
    private static function rotulo(mixed $valor): string
    {
        $texto = is_scalar($valor) ? (string) $valor : '';
        if (preg_match('/^(\d{4})-(\d{2})-(\d{2})/', $texto, $m)) {
            return "{$m[3]}/{$m[2]}";
        }

        return $texto;
    }
}
