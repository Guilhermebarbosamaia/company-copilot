<?php

namespace Tests;

use Illuminate\Foundation\Testing\TestCase as BaseTestCase;
use RuntimeException;

abstract class TestCase extends BaseTestCase
{
    protected function setUp(): void
    {
        parent::setUp();

        // Trava: RefreshDatabase apaga todas as tabelas. Teste só roda em SQLite em memória, nunca no Postgres de trabalho.
        $conexao = config('database.default');
        $banco = config("database.connections.$conexao.database");
        if ($conexao !== 'sqlite' || $banco !== ':memory:') {
            throw new RuntimeException("Testes do painel precisam de SQLite em memória; banco atual: $conexao ($banco). Veja phpunit.xml.");
        }
    }
}
