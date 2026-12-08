<?php

namespace App\Livewire;

use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Str;
use Illuminate\Validation\ValidationException;
use Livewire\Attributes\Layout;
use Livewire\Attributes\Title;
use Livewire\Attributes\Validate;
use Livewire\Component;

#[Layout('layouts.app')]
#[Title('Entrar')]
class Login extends Component
{
    #[Validate('required|email')]
    public string $email = '';

    #[Validate('required|string')]
    public string $senha = '';

    public bool $lembrar = false;

    public function entrar()
    {
        $this->validate();

        $chave = Str::transliterate(Str::lower($this->email)).'|'.request()->ip();
        if (RateLimiter::tooManyAttempts($chave, 5)) {
            throw ValidationException::withMessages([
                'email' => 'Muitas tentativas. Tente de novo em '.RateLimiter::availableIn($chave).' segundos.',
            ]);
        }

        if (! Auth::attempt(['email' => $this->email, 'password' => $this->senha], $this->lembrar)) {
            RateLimiter::hit($chave);
            $this->reset('senha');
            throw ValidationException::withMessages(['email' => 'E-mail ou senha incorretos.']);
        }

        RateLimiter::clear($chave);
        session()->regenerate();

        return $this->redirectIntended(route('chat'));
    }

    public function render()
    {
        return view('livewire.login');
    }
}
