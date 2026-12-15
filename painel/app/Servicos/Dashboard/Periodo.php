<?php

namespace App\Servicos\Dashboard;

use Carbon\CarbonImmutable;
use InvalidArgumentException;

/**
 * Período do dashboard: dias inteiros, inclusivos, no fuso do cliente.
 *
 * Comparação (anterior()):
 *  - meses inteiros (dezembro, um trimestre) → os mesmos N meses antes;
 *  - mês até hoje (01/12 a 05/12) → os mesmos dias do mês anterior (01/11 a 05/11);
 *  - qualquer outro → o mesmo número de dias imediatamente antes.
 */
final class Periodo
{
    public const PREDEFINIDOS = [
        'este_mes' => 'Este mês',
        'mes_passado' => 'Mês passado',
        'ultimos_7' => 'Últimos 7 dias',
        'ultimos_30' => 'Últimos 30 dias',
    ];

    public readonly CarbonImmutable $inicio;

    public readonly CarbonImmutable $fim;

    public function __construct(CarbonImmutable $inicio, CarbonImmutable $fim)
    {
        $this->inicio = $inicio->startOfDay();
        $this->fim = $fim->startOfDay();
        if ($this->fim->lt($this->inicio)) {
            throw new InvalidArgumentException('O fim do período é antes do início.');
        }
    }

    public static function predefinido(string $chave, CarbonImmutable $hoje): self
    {
        $hoje = $hoje->startOfDay();

        return match ($chave) {
            'este_mes' => new self($hoje->startOfMonth(), $hoje),
            'mes_passado' => new self($hoje->subMonthNoOverflow()->startOfMonth(), $hoje->subMonthNoOverflow()->endOfMonth()),
            'ultimos_7' => new self($hoje->subDays(6), $hoje),
            'ultimos_30' => new self($hoje->subDays(29), $hoje),
            default => throw new InvalidArgumentException("Período desconhecido: {$chave}"),
        };
    }

    /** Datas no formato AAAA-MM-DD. */
    public static function intervalo(string $inicio, string $fim): self
    {
        return new self(CarbonImmutable::createFromFormat('!Y-m-d', $inicio), CarbonImmutable::createFromFormat('!Y-m-d', $fim));
    }

    public function dias(): int
    {
        return (int) $this->inicio->diffInDays($this->fim) + 1;
    }

    /** Quantos meses o período cobre se vai do dia 1 ao último dia de um mês; senão 0. */
    public function mesesInteiros(): int
    {
        if ($this->inicio->day !== 1 || $this->fim->addDay()->day !== 1) {
            return 0;
        }

        return ($this->fim->year - $this->inicio->year) * 12 + $this->fim->month - $this->inicio->month + 1;
    }

    public function anterior(): self
    {
        if ($meses = $this->mesesInteiros()) {
            return new self($this->inicio->subMonthsNoOverflow($meses), $this->inicio->subDay());
        }

        if ($this->inicio->day === 1 && $this->inicio->isSameMonth($this->fim)) {
            $mes = $this->inicio->subMonthNoOverflow();

            return new self($mes, $mes->setDay(min($this->fim->day, $mes->daysInMonth)));
        }

        $fim = $this->inicio->subDay();

        return new self($fim->subDays($this->dias() - 1), $fim);
    }

    /** [início, fim exclusivo] para data_hora >= ? AND data_hora < ? (datas no fuso da sessão). */
    public function limites(): array
    {
        return [$this->inicio->toDateString(), $this->fim->addDay()->toDateString()];
    }

    public function texto(): string
    {
        return $this->inicio->format('d/m/Y').' a '.$this->fim->format('d/m/Y');
    }
}
