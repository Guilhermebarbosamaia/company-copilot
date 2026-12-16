<?php

namespace Tests\Unit;

use App\Servicos\ConferenciaAmbiente;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use RuntimeException;

class ConferenciaAmbienteTest extends TestCase
{
    private function fortes(array $extra = []): array
    {
        return array_merge([
            'senha_banco' => 'senha-gerada-forte-1',
            'senha_negocio' => 'senha-gerada-forte-2',
            'token_agente' => str_repeat('a', 32),
            'debug' => false,
        ], $extra);
    }

    public function test_producao_com_configuracao_forte_sobe(): void
    {
        ConferenciaAmbiente::conferir('production', $this->fortes());
        $this->assertSame([], ConferenciaAmbiente::problemas($this->fortes()));
    }

    public static function inseguros(): array
    {
        return [
            'senha do banco de exemplo' => [['senha_banco' => 'troque-esta-senha'], 'DB_PASSWORD'],
            'senha do banco vazia' => [['senha_banco' => ''], 'DB_PASSWORD'],
            'senha do banco nula' => [['senha_banco' => null], 'DB_PASSWORD'],
            'senha só leitura de exemplo' => [['senha_negocio' => 'TROQUE-esta-senha'], 'AGENTE_DB_PASSWORD'],
            'token de exemplo' => [['token_agente' => 'troque-este-token'], 'AGENTE_TOKEN'],
            'token vazio' => [['token_agente' => '  '], 'AGENTE_TOKEN'],
            'token curto' => [['token_agente' => 'curto-demais'], 'menos de 32'],
            'debug ligado' => [['debug' => true], 'APP_DEBUG'],
        ];
    }

    #[DataProvider('inseguros')]
    public function test_producao_recusa_configuracao_insegura(array $extra, string $esperado): void
    {
        $this->expectException(RuntimeException::class);
        $this->expectExceptionMessage($esperado);

        ConferenciaAmbiente::conferir('production', $this->fortes($extra));
    }

    public function test_mensagem_lista_todos_os_problemas_sem_mostrar_valores(): void
    {
        try {
            ConferenciaAmbiente::conferir('production', [
                'senha_banco' => 'troque-esta-senha',
                'senha_negocio' => 'troque-esta-senha',
                'token_agente' => 'troque-este-token',
                'debug' => true,
            ]);
            $this->fail('deveria recusar');
        } catch (RuntimeException $e) {
            $this->assertCount(4, ConferenciaAmbiente::problemas([
                'senha_banco' => 'troque-esta-senha',
                'senha_negocio' => 'troque-esta-senha',
                'token_agente' => 'troque-este-token',
                'debug' => true,
            ]));
            $this->assertStringNotContainsString('troque-esta-senha', $e->getMessage());
        }
    }

    public function test_fora_de_producao_nao_confere(): void
    {
        foreach (['local', 'testing'] as $ambiente) {
            ConferenciaAmbiente::conferir($ambiente, [
                'senha_banco' => 'troque-esta-senha',
                'senha_negocio' => '',
                'token_agente' => 'troque-este-token',
                'debug' => true,
            ]);
        }
        $this->addToAssertionCount(1);
    }
}
