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

    /** Casos de fixtures/periodos.json, os mesmos que o agente testa em agente/tests/test_periodos.py. */
    private static function tabela(string ...$grupos): array
    {
        $raiz = rtrim(getenv('REPO_RAIZ') ?: '/repo', '/');
        $tabela = json_decode(file_get_contents("{$raiz}/fixtures/periodos.json"), true, flags: JSON_THROW_ON_ERROR);
        $casos = array_merge(...array_map(fn ($grupo) => $tabela[$grupo], $grupos));

        return array_map(fn ($c) => [$c], array_column($casos, null, 'caso'));
    }

    public static function casosDaTabela(): array
    {
        return self::tabela('este_mes', 'outros_periodos');
    }

    public static function casosDeEsteMes(): array
    {
        return self::tabela('este_mes');
    }

    #[DataProvider('casosDaTabela')]
    public function test_periodo_anterior_segue_a_tabela_do_agente(array $caso): void
    {
        $anterior = Periodo::intervalo(...$caso['atual'])->anterior(CarbonImmutable::parse($caso['hoje']));

        $this->assertSame($caso['anterior'], [$anterior->inicio->toDateString(), $anterior->fim->toDateString()]);
    }

    #[DataProvider('casosDeEsteMes')]
    public function test_este_mes_segue_a_tabela_do_agente(array $caso): void
    {
        $hoje = CarbonImmutable::parse($caso['hoje'].' 23:30', 'America/Sao_Paulo');
        $atual = Periodo::predefinido('este_mes', $hoje);
        $anterior = $atual->anterior($hoje);

        $this->assertSame($caso['atual'], [$atual->inicio->toDateString(), $atual->fim->toDateString()]);
        $this->assertSame($caso['anterior'], [$anterior->inicio->toDateString(), $anterior->fim->toDateString()]);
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
