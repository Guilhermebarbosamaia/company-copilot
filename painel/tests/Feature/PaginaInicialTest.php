<?php

namespace Tests\Feature;

use Tests\TestCase;

class PaginaInicialTest extends TestCase
{
    public function test_rota_inicial_responde_200(): void
    {
        $this->get('/')->assertStatus(200);
    }
}
