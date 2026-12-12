<?php

namespace Tests;

use Illuminate\Support\Facades\DB;
use PDO;
use RuntimeException;

/**
 * Banco de negócio temporário para os testes do dashboard: Postgres de verdade (o SQL é de Postgres),
 * com as migrations de db/migrations e a semente de fixtures/semente_agente.sql (os mesmos dados das evals).
 * Cada teste cria e apaga o próprio banco; o banco de trabalho nunca é tocado.
 * A conexão 'negocio' entra como copilot_agente (SET ROLE), em transação só leitura, como em produção.
 */
trait UsaBancoDeNegocio
{
    private ?string $bancoDeNegocio = null;

    protected function criarBancoDeNegocio(bool $comSemente = true): void
    {
        $raiz = rtrim((string) env('REPO_RAIZ', '/repo'), '/');
        $migrations = glob("{$raiz}/db/migrations/*.sql") ?: [];
        if (! $migrations) {
            throw new RuntimeException("Migrations não encontradas em {$raiz}/db/migrations (veja os volumes do painel no docker-compose.yml).");
        }
        sort($migrations);

        $this->bancoDeNegocio = 'painel_teste_'.bin2hex(random_bytes(6));
        $this->pdoAdmin('postgres')->exec("CREATE DATABASE {$this->bancoDeNegocio}");
        $this->beforeApplicationDestroyed(fn () => $this->apagarBancoDeNegocio());

        $pdo = $this->pdoAdmin($this->bancoDeNegocio);
        foreach ($migrations as $arquivo) {
            $pdo->exec(file_get_contents($arquivo));
        }
        if ($comSemente) {
            $pdo->exec(file_get_contents("{$raiz}/fixtures/semente_agente.sql"));
        }
        $pdo = null;

        config([
            'database.connections.negocio.database' => $this->bancoDeNegocio,
            'database.connections.negocio.username' => env('DB_USERNAME'),
            'database.connections.negocio.password' => env('DB_PASSWORD'),
        ]);
        DB::purge('negocio');
        // Em produção o login já é copilot_agente; aqui o admin assume o papel para usar só as permissões dele.
        DB::connection('negocio')->statement('SET ROLE copilot_agente');
    }

    /** Ajusta os dados da semente num teste (como admin, fora da conexão só leitura do painel). */
    protected function executarComoAdmin(string $sql): void
    {
        $this->pdoAdmin($this->bancoDeNegocio)->exec($sql);
    }

    private function apagarBancoDeNegocio(): void
    {
        if (! $this->bancoDeNegocio) {
            return;
        }
        DB::disconnect('negocio');
        $this->pdoAdmin('postgres')->exec("DROP DATABASE IF EXISTS {$this->bancoDeNegocio} WITH (FORCE)");
        $this->bancoDeNegocio = null;
    }

    private function pdoAdmin(string $banco): PDO
    {
        $host = env('DB_HOST');
        if (! $host || ! env('DB_USERNAME')) {
            throw new RuntimeException('Os testes do dashboard precisam do Postgres do docker compose (rode com make verify).');
        }

        return new PDO("pgsql:host={$host};port=".env('DB_PORT', '5432').";dbname={$banco}", env('DB_USERNAME'), env('DB_PASSWORD'), [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        ]);
    }
}
