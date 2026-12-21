<?php

namespace Tests\Feature;

use App\Livewire\Dashboard;
use App\Models\User;
use App\Servicos\Dashboard\Periodo;
use App\Servicos\Dashboard\VendasDashboard;
use Illuminate\Database\QueryException;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Livewire\Livewire;
use Tests\TestCase;
use Tests\UsaBancoDeNegocio;

/**
 * Dashboard de vendas (M7) contra a semente das evals (fixtures/semente_agente.sql):
 * dezembro/2026 tem 3 vendas concluídas (R$ 300: loja R$ 150, online R$ 150; Ana R$ 150, Bruno R$ 150),
 * novembro R$ 200, e uma venda de R$ 999 em 01/01/2027 00:00 (-03). Canceladas e a pendente ficam de fora.
 */
class DashboardVendasTest extends TestCase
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

    private function resumo(string $inicio, string $fim): array
    {
        return app(VendasDashboard::class)->resumo(Periodo::intervalo($inicio, $fim));
    }

    public function test_dezembro_bate_com_o_gabarito_das_evals(): void
    {
        $r = $this->resumo('2026-12-01', '2026-12-31');

        $this->assertSame(300.0, $r['faturamento']);
        $this->assertSame(3, $r['vendas']);
        $this->assertSame(100.0, $r['ticket_medio']);
        $this->assertSame('01/11/2026 a 30/11/2026', $r['periodo_anterior']);
        $this->assertSame(200.0, $r['faturamento_anterior']);
        $this->assertSame(1, $r['vendas_anterior']);
        $this->assertSame(50.0, $r['variacao_percentual']);
    }

    public function test_canais_e_vendedores_de_dezembro(): void
    {
        $r = $this->resumo('2026-12-01', '2026-12-31');

        $this->assertSame([
            ['nome' => 'loja', 'faturamento' => 150.0, 'vendas' => 2],
            ['nome' => 'online', 'faturamento' => 150.0, 'vendas' => 1],
        ], $r['por_canal']);
        $this->assertSame([
            ['nome' => 'Ana', 'faturamento' => 150.0, 'vendas' => 2],
            ['nome' => 'Bruno', 'faturamento' => 150.0, 'vendas' => 1],
        ], $r['por_vendedor']);
    }

    public function test_um_ponto_por_dia_no_fuso_do_cliente(): void
    {
        $dias = collect($this->resumo('2026-12-01', '2026-12-31')['por_dia'])->pluck('faturamento', 'dia');

        $this->assertCount(31, $dias);
        $this->assertSame(100.0, $dias['2026-12-01']);
        $this->assertSame(150.0, $dias['2026-12-02']);  // a cancelada de 60 do mesmo dia fica de fora
        $this->assertSame(0.0, $dias['2026-12-03']);    // só a pendente de 80
        $this->assertSame(50.0, $dias['2026-12-31']);   // 23:59 de 31/12 (-03) ainda é dezembro
    }

    public function test_venda_da_meia_noite_de_janeiro_fica_em_janeiro(): void
    {
        $r = $this->resumo('2027-01-01', '2027-01-05');

        $this->assertSame(999.0, $r['faturamento']);
        $this->assertSame('01/12/2026 a 05/12/2026', $r['periodo_anterior']);
        $this->assertSame(250.0, $r['faturamento_anterior']);
    }

    public function test_sem_faturamento_antes_nao_calcula_variacao(): void
    {
        $r = $this->resumo('2026-12-01', '2026-12-02');

        $this->assertSame(250.0, $r['faturamento']);
        $this->assertSame(0.0, $r['faturamento_anterior']);
        $this->assertNull($r['variacao_percentual']);
    }

    public function test_tela_do_mes_passado(): void
    {
        Livewire::test(Dashboard::class)
            ->set('periodo', 'mes_passado')
            ->assertSee('01/12/2026 a 31/12/2026 · comparado a 01/11/2026 a 30/11/2026')
            ->assertSeeHtml('<strong>R$ 300,00</strong>')
            ->assertSee('▲ +50,0% vs. R$ 200,00')
            ->assertSeeHtml('<strong>3</strong>')
            ->assertSeeHtml('<strong>R$ 100,00</strong>')
            ->assertSee(['Faturamento por dia', 'Por canal', 'Por vendedor'])
            ->assertSeeHtml('x-data="graficoChat(')
            ->assertSeeHtml('<td>31/12</td>')
            ->assertSeeHtml('<td>Ana</td>')
            ->assertSeeHtml('<td class="num">R$ 150,00</td>')
            ->assertDontSee('R$ 999');
    }

    public function test_este_mes_e_o_padrao(): void
    {
        $this->get('/dashboard')
            ->assertOk()
            ->assertSee('01/01/2027 a 05/01/2027')
            ->assertSee('R$ 999,00');
    }

    public function test_este_mes_no_ultimo_dia_compara_com_os_mesmos_dias_do_mes_anterior(): void
    {
        $this->travelTo(now('America/Sao_Paulo')->setDate(2028, 2, 29)->setTime(22, 30));

        foreach (['vendas', 'produtos'] as $aba) {
            Livewire::test(Dashboard::class)
                ->set('aba', $aba)
                ->assertSee('01/02/2028 a 29/02/2028 · comparado a 01/01/2028 a 29/01/2028');
        }
    }

    public function test_periodo_sem_vendas(): void
    {
        $this->travelTo(now('America/Sao_Paulo')->setDate(2027, 6, 15));

        Livewire::test(Dashboard::class)
            ->set('periodo', 'ultimos_7')
            ->assertSee('Nenhuma venda concluída neste período.')
            ->assertSee('sem faturamento no período anterior')
            ->assertDontSeeHtml('<canvas');
    }

    public function test_intervalo_comeca_no_periodo_que_estava_na_tela(): void
    {
        Livewire::test(Dashboard::class)
            ->set('periodo', 'mes_passado')
            ->set('periodo', 'intervalo')
            ->assertSet('inicio', '2026-12-01')
            ->assertSet('fim', '2026-12-31')
            ->set('fim', '2026-12-02')
            ->assertSee('01/12/2026 a 02/12/2026')
            ->assertSeeHtml('<strong>R$ 250,00</strong>');
    }

    public function test_intervalo_invertido_mostra_erro(): void
    {
        Livewire::test(Dashboard::class)
            ->set('periodo', 'intervalo')
            ->set('inicio', '2026-12-10')
            ->set('fim', '2026-12-01')
            ->assertHasErrors('fim')
            ->assertSee('O fim precisa ser depois do início.')
            ->assertDontSee('comparado a');
    }

    public function test_intervalo_longo_demais_mostra_erro(): void
    {
        Livewire::test(Dashboard::class)
            ->set('periodo', 'intervalo')
            ->set('inicio', '2025-01-01')
            ->set('fim', '2026-12-31')
            ->assertSee('O intervalo pode ter até 366 dias.');
    }

    public function test_equipe_ve_o_dashboard_e_o_link_no_menu(): void
    {
        $this->get('/chat')->assertOk()->assertSeeHtml('href="'.route('dashboard').'"');
        $this->get('/dashboard')->assertOk()->assertSee('Vendas');
    }

    public function test_visitante_vai_para_o_login(): void
    {
        auth()->logout();

        $this->get('/dashboard')->assertRedirect('/login');
    }

    public function test_banco_fora_do_ar_mostra_aviso(): void
    {
        config(['database.connections.negocio.database' => 'banco_que_nao_existe']);
        DB::purge('negocio');

        Livewire::test(Dashboard::class)
            ->assertSee('Não consegui ler os dados de vendas agora.')
            ->assertDontSee('comparado a');
    }

    public function test_conexao_do_dashboard_e_so_leitura(): void
    {
        $this->expectException(QueryException::class);
        DB::connection('negocio')->statement("UPDATE vendas SET valor_total = 0 WHERE numero = '1001'");
    }

    public function test_em_producao_entra_com_o_papel_do_agente(): void
    {
        $config = require config_path('database.php');

        $this->assertSame('copilot_agente', $config['connections']['negocio']['username']);
        $this->assertSame('on', $config['connections']['negocio']['server_options']['default_transaction_read_only']);
    }
}
