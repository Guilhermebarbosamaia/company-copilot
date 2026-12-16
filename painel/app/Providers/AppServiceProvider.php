<?php

namespace App\Providers;

use App\Models\User;
use App\Servicos\ConferenciaAmbiente;
use App\Servicos\Dashboard\EstoqueDashboard;
use App\Servicos\Dashboard\ProdutosDashboard;
use App\Servicos\Dashboard\VendasDashboard;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        // Dashboard: só a conexão só leitura das tabelas de negócio (config/database.php, 'negocio').
        $this->app->bind(VendasDashboard::class, fn () => new VendasDashboard(DB::connection('negocio')));
        $this->app->bind(EstoqueDashboard::class, fn () => new EstoqueDashboard(DB::connection('negocio')));
        $this->app->bind(ProdutosDashboard::class, fn () => new ProdutosDashboard(DB::connection('negocio')));
    }

    public function boot(): void
    {
        // Em produção, não sobe com senha ou token de exemplo nem com APP_DEBUG ligado.
        ConferenciaAmbiente::conferir((string) $this->app->environment(), [
            'senha_banco' => config('database.connections.'.config('database.default').'.password'),
            'senha_negocio' => config('database.connections.negocio.password'),
            'token_agente' => config('services.agente.token'),
            'debug' => (bool) config('app.debug'),
        ]);

        // RF07: só o dono cadastra e altera usuários.
        Gate::define('gerenciar-usuarios', fn (User $user) => $user->eDono());
    }
}
