<?php

namespace Tests\Feature;

use App\Livewire\Dashboard;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Livewire\Livewire;
use Tests\TestCase;
use Tests\UsaBancoDeNegocio;

/** Dashboard de produtos com o banco de negócio vazio (cliente que ainda não importou nada). */
class DashboardProdutosVazioTest extends TestCase
{
    use RefreshDatabase;
    use UsaBancoDeNegocio;

    public function test_sem_dados_mostra_os_estados_vazios(): void
    {
        $this->criarBancoDeNegocio(comSemente: false);
        $this->actingAs(User::factory()->create());

        Livewire::test(Dashboard::class)
            ->set('aba', 'produtos')
            ->assertSeeHtml('<strong>0</strong>')
            ->assertSee('Nenhuma venda concluída neste período.')
            ->assertSee('Nenhum produto ativo cadastrado.')
            ->assertDontSee('fora da margem')
            ->assertDontSeeHtml('<canvas');
    }
}
