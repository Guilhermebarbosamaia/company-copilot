<?php

namespace Tests\Unit;

use App\Servicos\Dashboard\Periodo;
use Carbon\CarbonImmutable;
use InvalidArgumentException;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

class PeriodoTest extends TestCase
{
    private function hoje(): CarbonImmutable
    {
        return CarbonImmutable::create(2027, 1, 5, 14, 30);
    }

    public static function predefinidos(): array
    {
        return [
            'este mês' => ['este_mes', '01/01/2027 a 05/01/2027'],
            'mês passado' => ['mes_passado', '01/12/2026 a 31/12/2026'],
            'últimos 7 dias' => ['ultimos_7', '30/12/2026 a 05/01/2027'],
            'últimos 30 dias' => ['ultimos_30', '07/12/2026 a 05/01/2027'],
        ];
    }

    #[DataProvider('predefinidos')]
    public function test_periodos_predefinidos(string $chave, string $texto): void
    {
        $this->assertSame($texto, Periodo::predefinido($chave, $this->hoje())->texto());
    }

    public function test_mes_passado_no_dia_31_nao_pula_fevereiro(): void
    {
        $this->assertSame('01/02/2027 a 28/02/2027', Periodo::predefinido('mes_passado', CarbonImmutable::create(2027, 3, 31))->texto());
    }

    public static function anteriores(): array
    {
        return [
            'mês inteiro compara com o mês anterior inteiro' => ['2026-12-01', '2026-12-31', '01/11/2026 a 30/11/2026'],
            'março inteiro compara com fevereiro inteiro' => ['2027-03-01', '2027-03-31', '01/02/2027 a 28/02/2027'],
            'trimestre compara com o trimestre anterior' => ['2027-01-01', '2027-03-31', '01/10/2026 a 31/12/2026'],
            'mês até hoje compara com os mesmos dias do mês anterior' => ['2027-01-01', '2027-01-05', '01/12/2026 a 05/12/2026'],
            'mês até o dia 30 para no fim de um mês anterior mais curto' => ['2027-03-01', '2027-03-30', '01/02/2027 a 28/02/2027'],
            'intervalo do dia 1 compara com os mesmos dias do mês anterior' => ['2026-12-01', '2026-12-02', '01/11/2026 a 02/11/2026'],
            'intervalo livre compara com os mesmos dias antes' => ['2026-12-10', '2026-12-11', '08/12/2026 a 09/12/2026'],
            'intervalo que vira o mês compara com os mesmos dias antes' => ['2026-11-30', '2026-12-01', '28/11/2026 a 29/11/2026'],
            'últimos 7 dias comparam com os 7 dias antes' => ['2026-12-30', '2027-01-05', '23/12/2026 a 29/12/2026'],
        ];
    }

    #[DataProvider('anteriores')]
    public function test_periodo_anterior(string $inicio, string $fim, string $anterior): void
    {
        $this->assertSame($anterior, Periodo::intervalo($inicio, $fim)->anterior()->texto());
    }

    public function test_limites_terminam_no_dia_seguinte(): void
    {
        $this->assertSame(['2026-12-01', '2027-01-01'], Periodo::intervalo('2026-12-01', '2026-12-31')->limites());
    }

    public function test_dias_contam_o_inicio_e_o_fim(): void
    {
        $this->assertSame(1, Periodo::intervalo('2026-12-01', '2026-12-01')->dias());
        $this->assertSame(31, Periodo::intervalo('2026-12-01', '2026-12-31')->dias());
    }

    public function test_fim_antes_do_inicio_e_recusado(): void
    {
        $this->expectException(InvalidArgumentException::class);
        Periodo::intervalo('2026-12-02', '2026-12-01');
    }

    public function test_periodo_desconhecido_e_recusado(): void
    {
        $this->expectException(InvalidArgumentException::class);
        Periodo::predefinido('ano_que_vem', $this->hoje());
    }
}
