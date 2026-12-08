<?php

namespace App\Providers;

use App\Models\User;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        //
    }

    public function boot(): void
    {
        // RF07: só o dono cadastra e altera usuários.
        Gate::define('gerenciar-usuarios', fn (User $user) => $user->eDono());
    }
}
