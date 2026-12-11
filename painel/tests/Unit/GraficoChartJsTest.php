<?php

namespace Tests\Unit;

use App\Servicos\GraficoChartJs;
use PHPUnit\Framework\TestCase;

/** Specs no formato de agente/ferramentas/base.py:grafico(). */
class GraficoChartJsTest extends TestCase
{
    public function test_barras_de_top_produtos(): void
    {
        $g = GraficoChartJs::configurar([
            'tipo' => 'barras',
            'eixos' => ['x' => 'produto', 'y' => 'quantidade'],
            'series' => ['quantidade'],
            'dados' => [['rotulo' => 'Café 500g', 'quantidade' => 42], ['rotulo' => 'Açúcar 1kg', 'quantidade' => 30.0]],
        ]);

        $this->assertSame('bar', $g['tipo']);
        $this->assertFalse($g['horizontal']);
        $this->assertSame('numero', $g['formato']);
        $this->assertSame(['x' => 'Produto', 'y' => 'Quantidade'], $g['eixos']);
        $this->assertSame(['Café 500g', 'Açúcar 1kg'], $g['rotulos']);
        $this->assertSame([['nome' => 'Quantidade', 'cor' => '#257de0', 'valores' => [42.0, 30.0]]], $g['series']);
    }

    public function test_linha_de_faturamento_com_datas_e_moeda(): void
    {
        $g = GraficoChartJs::configurar([
            'tipo' => 'linha',
            'eixos' => ['x' => 'dia', 'y' => 'faturamento'],
            'series' => ['faturamento'],
            'dados' => [['rotulo' => '2026-12-01', 'faturamento' => 199.9], ['rotulo' => '2026-12-02', 'faturamento' => null]],
        ]);

        $this->assertSame('line', $g['tipo']);
        $this->assertSame('moeda', $g['formato']);
        $this->assertSame(['01/12', '02/12'], $g['rotulos']);
        $this->assertSame([199.9, null], $g['series'][0]['valores']);
    }

    public function test_duas_series_de_estoque_em_ordem_fixa_de_cor(): void
    {
        $g = GraficoChartJs::configurar([
            'tipo' => 'barras',
            'eixos' => ['x' => 'produto', 'y' => 'quantidade'],
            'series' => ['quantidade_atual', 'estoque_minimo'],
            'dados' => [['rotulo' => 'Café', 'quantidade_atual' => 2, 'estoque_minimo' => 10]],
        ]);

        $this->assertSame(['Quantidade atual', 'Estoque mínimo'], array_column($g['series'], 'nome'));
        $this->assertSame(['#257de0', '#f47230'], array_column($g['series'], 'cor'));
    }

    public function test_muitas_barras_viram_horizontais(): void
    {
        $dados = array_map(fn ($i) => ['rotulo' => "Produto $i", 'quantidade' => $i], range(1, 9));
        $g = GraficoChartJs::configurar(['tipo' => 'barras', 'eixos' => ['x' => 'produto', 'y' => 'quantidade'], 'series' => ['quantidade'], 'dados' => $dados]);

        $this->assertTrue($g['horizontal']);
    }

    public function test_sem_series_usa_o_eixo_y(): void
    {
        $g = GraficoChartJs::configurar(['tipo' => 'barras', 'eixos' => ['x' => 'canal', 'y' => 'canceladas'], 'dados' => [['rotulo' => 'loja', 'canceladas' => 3]]]);

        $this->assertSame('Canceladas', $g['series'][0]['nome']);
        $this->assertSame([3.0], $g['series'][0]['valores']);
    }

    public function test_spec_que_nao_da_para_desenhar(): void
    {
        $base = ['tipo' => 'barras', 'eixos' => ['x' => 'produto', 'y' => 'q'], 'series' => ['q'], 'dados' => [['rotulo' => 'a', 'q' => 1]]];

        $this->assertNull(GraficoChartJs::configurar(null));
        $this->assertNull(GraficoChartJs::configurar('barras'));
        $this->assertNull(GraficoChartJs::configurar(['tipo' => 'pizza'] + $base));
        $this->assertNull(GraficoChartJs::configurar(['dados' => []] + $base));
        $this->assertNull(GraficoChartJs::configurar(['dados' => [['q' => 1]]] + $base));
        $this->assertNull(GraficoChartJs::configurar(['series' => ['a', 'b', 'c', 'd', 'e']] + $base));
    }
}
