<?php

namespace App\Enums;

/** Papéis do painel (RF07). O dono vê tudo e cadastra usuários; a equipe usa chat e dashboard. */
enum Papel: string
{
    case Dono = 'dono';
    case Equipe = 'equipe';

    public function rotulo(): string
    {
        return match ($this) {
            self::Dono => 'Dono',
            self::Equipe => 'Equipe',
        };
    }
}
