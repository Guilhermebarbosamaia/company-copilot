<?php

namespace Tests\Feature;

use App\Enums\Papel;
use App\Livewire\Usuarios;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Hash;
use Livewire\Livewire;
use Tests\TestCase;

class UsuariosTest extends TestCase
{
    use RefreshDatabase;

    public function test_novo_usuario_e_da_equipe_por_padrao(): void
    {
        $this->assertSame(Papel::Equipe, User::factory()->create()->fresh()->papel);
    }

    public function test_equipe_nao_acessa_usuarios(): void
    {
        $equipe = User::factory()->create();

        $this->actingAs($equipe)->get('/usuarios')->assertForbidden();
        $this->actingAs($equipe)->get('/chat')->assertOk()->assertDontSee('Usuários');
    }

    public function test_dono_ve_a_lista(): void
    {
        $dono = User::factory()->dono()->create(['name' => 'Dona Maria']);
        User::factory()->create(['name' => 'João da Equipe']);

        $this->actingAs($dono)->get('/usuarios')->assertOk()->assertSee('João da Equipe');
    }

    public function test_dono_cria_usuario(): void
    {
        $this->actingAs(User::factory()->dono()->create());

        Livewire::test(Usuarios::class)
            ->set('nome', 'Carla')
            ->set('email', 'carla@empresa.com')
            ->set('senha', 'senha-forte-1')
            ->set('papel', 'equipe')
            ->call('criar')
            ->assertHasNoErrors();

        $carla = User::where('email', 'carla@empresa.com')->firstOrFail();
        $this->assertSame(Papel::Equipe, $carla->papel);
        $this->assertTrue(Hash::check('senha-forte-1', $carla->password));
    }

    public function test_valida_criacao(): void
    {
        $this->actingAs(User::factory()->dono()->create(['email' => 'dono@empresa.com']));

        Livewire::test(Usuarios::class)
            ->set('nome', '')
            ->set('email', 'dono@empresa.com')
            ->set('senha', 'curta')
            ->set('papel', 'admin')
            ->call('criar')
            ->assertHasErrors(['nome', 'email', 'senha', 'papel']);
    }

    public function test_equipe_nao_chama_acoes_do_componente(): void
    {
        $this->actingAs(User::factory()->create());

        Livewire::test(Usuarios::class)->assertForbidden();
    }

    public function test_dono_muda_papel_e_remove(): void
    {
        $dono = User::factory()->dono()->create();
        $joao = User::factory()->create();
        $this->actingAs($dono);

        Livewire::test(Usuarios::class)->call('mudarPapel', $joao->id, 'dono');
        $this->assertSame(Papel::Dono, $joao->fresh()->papel);

        Livewire::test(Usuarios::class)->call('remover', $joao->id);
        $this->assertNull($joao->fresh());
    }

    public function test_nao_deixa_o_painel_sem_dono(): void
    {
        $dono = User::factory()->dono()->create();
        $this->actingAs($dono);

        Livewire::test(Usuarios::class)
            ->call('mudarPapel', $dono->id, 'equipe')
            ->assertHasErrors('lista')
            ->call('remover', $dono->id)
            ->assertHasErrors('lista');

        $this->assertSame(Papel::Dono, $dono->fresh()->papel);
    }

    public function test_dono_cadastra_whatsapp(): void
    {
        $this->actingAs(User::factory()->dono()->create());
        $joao = User::factory()->create(['name' => 'João']);

        Livewire::test(Usuarios::class)
            ->set('nome', 'Carla')->set('email', 'carla@empresa.com')->set('senha', 'senha-forte-1')
            ->set('whatsapp', '(11) 98765-4321')
            ->call('criar')
            ->assertHasNoErrors()
            ->call('salvarWhatsapp', $joao->id, '+55 21 99999-0000')
            ->assertHasNoErrors();

        $this->assertSame('5511987654321', User::where('email', 'carla@empresa.com')->value('whatsapp'));
        $this->assertSame('5521999990000', $joao->fresh()->whatsapp);

        Livewire::test(Usuarios::class)->call('salvarWhatsapp', $joao->id, '');
        $this->assertNull($joao->fresh()->whatsapp);
    }

    public function test_whatsapp_invalido_ou_repetido(): void
    {
        $this->actingAs(User::factory()->dono()->create());
        User::factory()->create(['name' => 'Ana', 'whatsapp' => '5511987654321']);
        $joao = User::factory()->create();

        Livewire::test(Usuarios::class)
            ->call('salvarWhatsapp', $joao->id, '123')
            ->assertHasErrors('lista')
            // o mesmo celular, escrito sem o nono dígito
            ->call('salvarWhatsapp', $joao->id, '11 8765-4321')
            ->assertHasErrors('lista');

        $this->assertNull($joao->fresh()->whatsapp);
    }

    public function test_equipe_nao_cadastra_whatsapp(): void
    {
        $equipe = User::factory()->create();
        $this->actingAs($equipe);

        Livewire::test(Usuarios::class)->assertForbidden();
    }
}
