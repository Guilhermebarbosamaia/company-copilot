<?php

namespace Tests\Feature;

use App\Livewire\Login;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Livewire\Livewire;
use Tests\TestCase;

class LoginTest extends TestCase
{
    use RefreshDatabase;

    public function test_visitante_vai_para_o_login(): void
    {
        $this->get('/')->assertRedirect('/chat');
        $this->get('/chat')->assertRedirect('/login');
        $this->get('/usuarios')->assertRedirect('/login');
        $this->get('/login')->assertOk()->assertSee('Entrar');
    }

    public function test_entra_com_senha_certa(): void
    {
        $user = User::factory()->create(['email' => 'ana@empresa.com', 'password' => 'senha-forte-1']);

        Livewire::test(Login::class)
            ->set('email', 'ana@empresa.com')
            ->set('senha', 'senha-forte-1')
            ->call('entrar')
            ->assertRedirect(route('chat'));

        $this->assertAuthenticatedAs($user);
    }

    public function test_senha_errada_nao_entra(): void
    {
        User::factory()->create(['email' => 'ana@empresa.com', 'password' => 'senha-forte-1']);

        Livewire::test(Login::class)
            ->set('email', 'ana@empresa.com')
            ->set('senha', 'errada')
            ->call('entrar')
            ->assertHasErrors('email')
            ->assertSet('senha', '');

        $this->assertGuest();
    }

    public function test_bloqueia_apos_muitas_tentativas(): void
    {
        User::factory()->create(['email' => 'ana@empresa.com', 'password' => 'senha-forte-1']);

        for ($i = 0; $i < 5; $i++) {
            Livewire::test(Login::class)->set('email', 'ana@empresa.com')->set('senha', 'errada')->call('entrar');
        }

        Livewire::test(Login::class)
            ->set('email', 'ana@empresa.com')
            ->set('senha', 'senha-forte-1')
            ->call('entrar')
            ->assertHasErrors('email');

        $this->assertGuest();
    }

    public function test_usuario_logado_nao_ve_o_login_e_pode_sair(): void
    {
        $user = User::factory()->create();

        $this->actingAs($user)->get('/login')->assertRedirect('/chat');
        $this->actingAs($user)->post('/logout')->assertRedirect('/login');
        $this->assertGuest();
    }
}
