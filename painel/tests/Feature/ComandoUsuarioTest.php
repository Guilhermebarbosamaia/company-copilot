<?php

namespace Tests\Feature;

use App\Enums\Papel;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Hash;
use Tests\TestCase;

class ComandoUsuarioTest extends TestCase
{
    use RefreshDatabase;

    public function test_cria_o_primeiro_dono(): void
    {
        $this->artisan('painel:usuario', ['email' => 'dono@empresa.com', '--nome' => 'Dona Maria', '--papel' => 'dono'])
            ->expectsQuestion('Senha (mínimo 8 caracteres)', 'senha-forte-1')
            ->assertSuccessful();

        $dono = User::where('email', 'dono@empresa.com')->firstOrFail();
        $this->assertSame(Papel::Dono, $dono->papel);
        $this->assertSame('Dona Maria', $dono->name);
        $this->assertTrue(Hash::check('senha-forte-1', $dono->password));
    }

    public function test_recusa_papel_invalido_e_senha_curta(): void
    {
        $this->artisan('painel:usuario', ['email' => 'x@empresa.com', '--papel' => 'admin'])->assertFailed();

        $this->artisan('painel:usuario', ['email' => 'x@empresa.com'])
            ->expectsQuestion('Senha (mínimo 8 caracteres)', '123')
            ->assertFailed();

        $this->assertDatabaseMissing('users', ['email' => 'x@empresa.com']);
    }
}
