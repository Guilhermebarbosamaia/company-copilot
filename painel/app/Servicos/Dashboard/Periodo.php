<?php

namespace App\Servicos\Dashboard;

use Carbon\CarbonImmutable;
use InvalidArgumentException;

/**
 * Período do dashboard: dias inteiros, inclusivos, no fuso do cliente.
 *
 * Comparação (anterior()), a mesma regra do agente (agente/ferramentas/base.py), testada nos dois lados
 * com fixtures/periodos.json:
 *  - mês em andamento (do dia 1 até hoje, mesmo que hoje seja o último dia do mês) → os mesmos dias do mês
 *    anterior, até o último dia dele se for mais curto (01 a 31/03 → 01 a 28/02);
 *  - meses inteiros já fechados (dezembro, um trimestre) → os mesmos N meses antes;
 *  - outro intervalo que começa no dia 1 e fica no mesmo mês → os mesmos dias do mês anterior;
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

    /** Sem $hoje, um período de meses inteiros é tratado como fechado. */
    public function anterior(?CarbonImmutable $hoje = null): self
    {
        $noMesmoMes = $this->inicio->day === 1 && $this->inicio->isSameMonth($this->fim);
        // Compara só a data: $hoje vem no fuso do cliente e o período pode vir de um texto sem fuso.
        $emAndamento = $noMesmoMes && $this->fim->toDateString() === $hoje?->toDateString();

        if (! $emAndamento && $meses = $this->mesesInteiros()) {
            return new self($this->inicio->subMonthsNoOverflow($meses), $this->inicio->subDay());
        }

        if ($noMesmoMes) {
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
