<?php

use Illuminate\Foundation\Inspiring;
use Illuminate\Support\Facades\Artisan;

Artisan::command('inspire', function () {
    $this->comment(Inspiring::quote());
})->purpose('Display an inspiring quote');

// Cria (ou atualiza a senha e o papel de) um usuário do painel. Uso: php artisan painel:usuario dono@empresa.com --papel=dono
Artisan::command('painel:usuario {email} {--nome=} {--papel=equipe}', function (string $email) {
    $papel = \App\Enums\Papel::tryFrom((string) $this->option('papel'));
    if (! $papel) {
        $this->error('Papel inválido. Use dono ou equipe.');

        return 1;
    }
    if (! filter_var($email, FILTER_VALIDATE_EMAIL)) {
        $this->error('E-mail inválido.');

        return 1;
    }

    $senha = $this->secret('Senha (mínimo 8 caracteres)');
    if (strlen((string) $senha) < 8) {
        $this->error('Senha curta demais.');

        return 1;
    }

    $usuario = \App\Models\User::updateOrCreate(
        ['email' => $email],
        ['name' => $this->option('nome') ?: $email, 'password' => $senha, 'papel' => $papel],
    );
    $this->info(($usuario->wasRecentlyCreated ? 'Criado' : 'Atualizado').": {$usuario->email} ({$papel->rotulo()})");

    return 0;
})->purpose('Cria ou atualiza um usuário do painel');
