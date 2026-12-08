<?php

namespace App\Livewire;

use App\Enums\Papel;
use App\Models\User;
use Illuminate\Support\Facades\Gate;
use Illuminate\Validation\Rule;
use Illuminate\Validation\Rules\Password;
use Livewire\Attributes\Layout;
use Livewire\Attributes\Title;
use Livewire\Component;

/** Cadastro de usuários do painel. Só o dono acessa (RF07). */
#[Layout('layouts.app')]
#[Title('Usuários')]
class Usuarios extends Component
{
    public string $nome = '';

    public string $email = '';

    public string $senha = '';

    public string $papel = 'equipe';

    public function mount(): void
    {
        Gate::authorize('gerenciar-usuarios');
    }

    public function criar(): void
    {
        Gate::authorize('gerenciar-usuarios');

        $dados = $this->validate([
            'nome' => 'required|string|max:255',
            'email' => 'required|email|max:255|unique:users,email',
            'senha' => ['required', Password::min(8)],
            'papel' => ['required', Rule::enum(Papel::class)],
        ]);

        User::create([
            'name' => $dados['nome'],
            'email' => $dados['email'],
            'password' => $dados['senha'],
            'papel' => $dados['papel'],
        ]);

        $this->reset('nome', 'email', 'senha', 'papel');
        session()->flash('aviso', 'Usuário criado.');
    }

    public function mudarPapel(int $id, string $papel): void
    {
        Gate::authorize('gerenciar-usuarios');
        $novo = Papel::tryFrom($papel) ?? abort(422, 'Papel inválido.');
        $usuario = User::findOrFail($id);

        if ($novo !== Papel::Dono && $this->ultimoDono($usuario)) {
            $this->addError('lista', 'O painel precisa de pelo menos um dono.');

            return;
        }

        $usuario->update(['papel' => $novo]);
    }

    public function remover(int $id): void
    {
        Gate::authorize('gerenciar-usuarios');
        $usuario = User::findOrFail($id);

        if ($usuario->is(auth()->user())) {
            $this->addError('lista', 'Você não pode remover a si mesmo.');

            return;
        }
        if ($this->ultimoDono($usuario)) {
            $this->addError('lista', 'O painel precisa de pelo menos um dono.');

            return;
        }

        $usuario->delete();
    }

    private function ultimoDono(User $usuario): bool
    {
        return $usuario->eDono() && User::where('papel', Papel::Dono)->count() === 1;
    }

    public function render()
    {
        return view('livewire.usuarios', [
            'usuarios' => User::orderBy('name')->get(),
            'papeis' => Papel::cases(),
        ]);
    }
}
