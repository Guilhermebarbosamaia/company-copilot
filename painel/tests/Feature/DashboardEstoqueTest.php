<?php

namespace Tests\Feature;

use App\Livewire\Dashboard;
use App\Models\User;
use App\Servicos\Dashboard\EstoqueDashboard;
use Carbon\CarbonImmutable;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Livewire\Livewire;
use Tests\TestCase;
use Tests\UsaBancoDeNegocio;

/**
 * Dashboard de estoque (M8) contra a semente das evals (fixtures/semente_agente.sql), hoje = 05/01/2027:
 *   Camiseta 0/5 (zerada), Boné 3/5, Calça 10/5, Bermuda 5/5, Cinto 1 sem mínimo, Meia 0/5 inativa.
 *   Últimas vendas concluídas: Camiseta 31/12, Boné 01/12, Calça 01/01/2027; Cinto e Bermuda nunca venderam.
 */
class DashboardEstoqueTest extends TestCase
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

    private function resumo(int $dias = 60, string $hoje = '2027-01-05'): array
    {
        return app(EstoqueDashboard::class)->resumo(CarbonImmutable::parse($hoje, 'America/Sao_Paulo'), $dias);
    }

    public function test_totais_so_de_produtos_ativos(): void
    {
        $r = $this->resumo();

        $this->assertSame(5, $r['ativos']);      // a Meia está inativa
        $this->assertSame(1, $r['zerados']);     // só a Camiseta; a Meia zerada é inativa
        $this->assertSame(1, $r['sem_minimo']);  // o Cinto
    }

    public function test_abaixo_do_minimo_bate_com_o_agente(): void
    {
        $abaixo = $this->resumo()['abaixo'];

        $this->assertSame(['Camiseta', 'Boné', 'Bermuda'], array_column($abaixo, 'nome'));
        $this->assertSame([0.0, 3.0, 5.0], array_column($abaixo, 'atual'));
        $this->assertSame([5.0, 2.0, 0.0], array_column($abaixo, 'falta'));
    }

    public function test_parados_em_60_dias(): void
    {
        $parados = $this->resumo(60)['parados'];

        $this->assertSame(['Bermuda', 'Cinto'], array_column($parados, 'nome'));
        $this->assertSame([null, null], array_column($parados, 'ultima_venda'));
    }

    public function test_parados_em_30_dias_incluem_o_bone(): void
    {
        $parados = $this->resumo(30)['parados'];

        $this->assertSame(['Bermuda', 'Cinto', 'Boné'], array_column($parados, 'nome'));
        $this->assertSame('01/12/2026', $parados[2]['ultima_venda']);
        $this->assertSame(35, $parados[2]['dias']);
    }

    public function test_venda_pendente_nao_tira_o_produto_de_parado(): void
    {
        // A única venda do Boné depois de 01/12 é a pendente de 03/12: em 30 dias ele continua parado.
        $this->assertContains('Boné', array_column($this->resumo(30)['parados'], 'nome'));
    }

    public function test_venda_depois_de_hoje_nao_conta(): void
    {
        // Em 30/11/2026 a Calça ainda não tinha vendido (as vendas dela são de dezembro e janeiro).
        $parados = collect($this->resumo(30, '2026-11-30')['parados'])->keyBy('nome');

        $this->assertNull($parados['Calça']['ultima_venda']);
        $this->assertArrayNotHasKey('Boné', $parados->all());  // vendeu em 15/11
    }

    public function test_tela_do_estoque(): void
    {
        Livewire::test(Dashboard::class)
            ->set('aba', 'estoque')
            ->assertSeeHtmlInOrder(['class="aba atual"', 'aria-current="page"', 'Estoque</button>'])
            ->assertSee(['Produtos ativos', 'Zerados', 'Abaixo do mínimo', 'Parados', 'Para repor'])
            ->assertSee('1 produto ativo não tem estoque mínimo cadastrado')
            ->assertSeeHtml('<td>Camiseta</td>')
            ->assertSeeHtml('<td class="num alerta">zerado</td>')
            ->assertSeeHtml('x-data="graficoChat(')
            ->assertSeeHtml('<th class="num">Quantidade atual</th>')
            ->assertSee('Parados há 60 dias ou mais')
            ->assertSee('nunca vendeu')
            ->assertDontSee('Meia')
            ->assertDontSee('Faturamento por dia');
    }

    public function test_trocar_os_dias_de_parado(): void
    {
        Livewire::test(Dashboard::class)
            ->set('aba', 'estoque')
            ->set('parado', 30)
            ->assertSee('Parados há 30 dias ou mais')
            ->assertSeeHtml('<td>01/12/2026</td>')
            ->assertSeeHtml('<td class="num">35</td>');
    }

    public function test_dias_de_parado_fora_da_lista_voltam_para_60(): void
    {
        Livewire::withQueryParams(['aba' => 'estoque', 'parado' => 45])
            ->test(Dashboard::class)
            ->assertSet('parado', 60)
            ->assertSee('Parados há 60 dias ou mais');
    }

    public function test_aba_pela_url_e_volta_para_vendas(): void
    {
        $this->get('/dashboard?aba=estoque')->assertOk()->assertSee('Para repor');

        Livewire::withQueryParams(['aba' => 'estoque'])
            ->test(Dashboard::class)
            ->set('aba', 'vendas')
            ->assertSee('Faturamento por dia')
            ->assertDontSee('Para repor');
    }

    public function test_aba_desconhecida_mostra_vendas(): void
    {
        Livewire::withQueryParams(['aba' => 'financeiro'])
            ->test(Dashboard::class)
            ->assertSet('aba', 'vendas')
            ->assertSee('Faturamento por dia');
    }

    public function test_banco_fora_do_ar_mostra_aviso(): void
    {
        config(['database.connections.negocio.database' => 'banco_que_nao_existe']);
        DB::purge('negocio');

        Livewire::test(Dashboard::class)
            ->set('aba', 'estoque')
            ->assertSee('Não consegui ler os dados de estoque agora.')
            ->assertDontSee('Para repor');
    }
}
