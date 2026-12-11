<?php

namespace Tests\Feature;

use App\Livewire\Dashboard;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Livewire\Livewire;
use Tests\TestCase;
use Tests\UsaBancoDeNegocio;

/** Dashboard de estoque com o banco de negócio vazio (cliente que ainda não importou nada). */
class DashboardEstoqueVazioTest extends TestCase
{
    use RefreshDatabase;
    use UsaBancoDeNegocio;

    public function test_sem_produtos_mostra_os_estados_vazios(): void
    {
        $this->criarBancoDeNegocio(comSemente: false);
        $this->actingAs(User::factory()->create());

        Livewire::test(Dashboard::class)
            ->set('aba', 'estoque')
            ->assertSeeHtml('<strong>0</strong>')
            ->assertSee('Nenhum produto ativo está abaixo do estoque mínimo.')
            ->assertSee('Todo produto com estoque vendeu nos últimos 60 dias.')
            ->assertDontSee('estoque mínimo cadastrado')
            ->assertDontSeeHtml('<canvas');
    }
}
