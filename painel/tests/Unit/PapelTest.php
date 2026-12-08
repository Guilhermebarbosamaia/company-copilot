<?php

namespace Tests\Unit;

use App\Enums\Papel;
use PHPUnit\Framework\TestCase;

class PapelTest extends TestCase
{
    public function test_papeis_do_painel(): void
    {
        $this->assertSame(['dono', 'equipe'], array_map(fn (Papel $p) => $p->value, Papel::cases()));
        $this->assertSame('Dono', Papel::Dono->rotulo());
        $this->assertNull(Papel::tryFrom('admin'));
    }
}
