<?php

namespace Tests\Feature;

use App\Livewire\Dashboard;
use App\Models\User;
use App\Servicos\Dashboard\Periodo;
use App\Servicos\Dashboard\ProdutosDashboard;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Livewire\Livewire;
use Tests\TestCase;
use Tests\UsaBancoDeNegocio;

/**
 * Dashboard de produtos (M9) contra a semente das evals (fixtures/semente_agente.sql), hoje = 05/01/2027.
 * Dezembro/2026, só vendas concluídas: Camiseta 3 un. (R$ 130), Calça 1 (R$ 150), Boné 1 (R$ 20).
 * Ficam de fora a Camiseta cancelada, o Boné pendente (4 un.) e a Calça de R$ 999 de 01/01/2027 00:00 (-03).
 * Novembro: Boné 10 un. A semente não tem custo (de propósito); os testes de margem cadastram o custo.
 */
class DashboardProdutosTest extends TestCase
{
    use RefreshDatabase;
    use UsaBancoDeNegocio;

    protected function setUp(): void
    {
        parent::setUp();
        $this->criarBancoDeNegocio();
        $this->travelTo(now('America/Sao_Paulo')->setDate(2027, 1, 5)->setTime(10, 0));
        $this->actingAs(User::factory()->create());
    }

    private function resumo(string $inicio = '2026-12-01', string $fim = '2026-12-31'): array
    {
        return app(ProdutosDashboard::class)->resumo(Periodo::intervalo($inicio, $fim));
    }

    private function cadastrarCustos(): void
    {
        $this->executarComoAdmin("UPDATE produtos SET custo = 20 WHERE codigo = 'P1'; UPDATE produtos SET custo = 90 WHERE codigo = 'P3'");
    }

    public function test_totais_de_dezembro(): void
    {
        $r = $this->resumo();

        $this->assertSame(3, $r['produtos_vendidos']);
        $this->assertSame(5.0, $r['itens']);
        $this->assertSame(300.0, $r['faturamento']);
        $this->assertSame('01/11/2026 a 30/11/2026', $r['periodo_anterior']);
    }

    public function test_mais_vendidos_batem_com_o_agente(): void
    {
        $mais = $this->resumo()['mais_vendidos'];

        // Camiseta campeã (eval mais_vendido); Calça e Boné empatam em 1 un., desempate pelo faturamento.
        $this->assertSame(['Camiseta', 'Calça', 'Boné'], array_column($mais, 'nome'));
        $this->assertSame([1, 2, 3], array_column($mais, 'posicao'));
        $this->assertSame([3.0, 1.0, 1.0], array_column($mais, 'quantidade'));
        $this->assertSame([130.0, 150.0, 20.0], array_column($mais, 'faturamento'));
        // Comparação com novembro (eval ranking_comparado): o Boné vendeu 10.
        $this->assertSame([0.0, 0.0, 10.0], array_column($mais, 'quantidade_anterior'));
    }

    public function test_menos_vendidos_incluem_quem_nao_vendeu_e_ignoram_inativos(): void
    {
        $menos = $this->resumo()['menos_vendidos'];

        // Eval menos_vendido: Bermuda e Cinto não venderam nada em dezembro. A Meia é inativa.
        $this->assertSame(['Bermuda', 'Cinto', 'Boné', 'Calça', 'Camiseta'], array_column($menos, 'nome'));
        $this->assertSame([0.0, 0.0, 1.0, 1.0, 3.0], array_column($menos, 'quantidade'));
    }

    public function test_sem_custo_nao_inventa_margem(): void
    {
        $r = $this->resumo();

        $this->assertNull($r['margem']);
        $this->assertNull($r['margem_percentual']);
        $this->assertSame(3, $r['sem_custo']);
        $this->assertSame([null, null, null], array_column($r['mais_vendidos'], 'margem'));
    }

    public function test_margem_so_com_custo_cadastrado(): void
    {
        $this->cadastrarCustos();
        $r = $this->resumo();

        // Camiseta 130 − 3×20 = 70; Calça 150 − 90 = 60; Boné sem custo fica de fora (não vira custo zero).
        $this->assertSame(130.0, $r['margem']);
        $this->assertSame(46.4, $r['margem_percentual']);  // 130 / 280
        $this->assertSame(1, $r['sem_custo']);
        $this->assertSame(20.0, $r['faturamento_sem_custo']);
        $this->assertSame([70.0, 60.0, null], array_column($r['mais_vendidos'], 'margem'));
        $this->assertSame([53.8, 40.0, null], array_column($r['mais_vendidos'], 'margem_percentual'));
    }

    public function test_virada_do_ano_no_fuso_do_cliente(): void
    {
        $mais = $this->resumo('2027-01-01', '2027-01-05')['mais_vendidos'];

        $this->assertSame([['Calça', 1.0, 999.0]], array_map(fn ($p) => [$p['nome'], $p['quantidade'], $p['faturamento']], $mais));
    }

    public function test_tela_de_produtos(): void
    {
        Livewire::test(Dashboard::class)
            ->set('aba', 'produtos')
            ->set('periodo', 'mes_passado')
            ->assertSeeHtmlInOrder(['class="aba atual"', 'aria-current="page"', 'Produtos</button>'])
            ->assertSee(['01/12/2026 a 31/12/2026', 'Produtos vendidos', 'Itens vendidos', 'Margem bruta', 'Mais vendidos', 'Menos vendidos'])
            ->assertSee('sem custo cadastrado nos produtos vendidos')
            ->assertSeeHtmlInOrder(['<td>Camiseta</td>', '<td>Calça</td>', '<td>Boné</td>'])
            ->assertSeeHtml('<td class="num">sem custo</td>')
            ->assertSeeHtml('<td class="num">não vendeu</td>')
            ->assertSeeHtml('x-data="graficoChat(')
            ->assertDontSee('Meia')
            ->assertDontSee('Faturamento por dia');
    }

    public function test_tela_com_margem(): void
    {
        $this->cadastrarCustos();

        Livewire::test(Dashboard::class)
            ->set('aba', 'produtos')
            ->set('periodo', 'mes_passado')
            ->assertSee('R$ 130,00')
            ->assertSee('46,4% do faturamento com custo')
            ->assertSee('1 produto vendido não tem custo cadastrado (R$ 20,00 em itens) e ficou fora da margem.')
            ->assertSeeHtml('<td class="num">R$ 70,00 (53,8%)</td>');
    }

    public function test_aba_pela_url_e_intervalo_invalido(): void
    {
        $this->get('/dashboard?aba=produtos')->assertOk()->assertSee('Mais vendidos');

        Livewire::withQueryParams(['aba' => 'produtos', 'periodo' => 'intervalo', 'inicio' => '2026-12-10', 'fim' => '2026-12-01'])
            ->test(Dashboard::class)
            ->assertSee('O fim precisa ser depois do início.')
            ->assertDontSee('Mais vendidos');
    }

    public function test_banco_fora_do_ar_mostra_aviso(): void
    {
        config(['database.connections.negocio.database' => 'banco_que_nao_existe']);
        DB::purge('negocio');

        Livewire::test(Dashboard::class)
            ->set('aba', 'produtos')
            ->assertSee('Não consegui ler os dados de produtos agora.')
            ->assertDontSee('Mais vendidos');
    }
}
