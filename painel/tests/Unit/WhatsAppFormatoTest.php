<?php

namespace Tests\Unit;

use App\Servicos\GraficoPng;
use App\Servicos\WhatsApp\FormatadorWhatsApp;
use App\Servicos\WhatsApp\Telefone;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

class WhatsAppFormatoTest extends TestCase
{
    public static function telefones(): array
    {
        return [
            'com máscara, sem DDI' => ['(11) 98765-4321', '5511987654321'],
            'com +55' => ['+55 11 98765-4321', '5511987654321'],
            'fixo' => ['11 3333-4444', '551133334444'],
            'outro país' => ['+1 415 555 0100', '14155550100'],
            'outro país com 00' => ['00 44 20 7946 0958', '442079460958'],
            'DDD com zero na frente' => ['(011) 98765-4321', '5511987654321'],
            'curto demais' => ['98765', null],
            'vazio' => ['', null],
        ];
    }

    #[DataProvider('telefones')]
    public function test_normaliza_telefone(string $entrada, ?string $esperado): void
    {
        $this->assertSame($esperado, Telefone::normalizar($entrada));
    }

    public function test_variantes_com_e_sem_nono_digito(): void
    {
        $this->assertSame(['5511987654321', '551187654321'], Telefone::variantes('5511987654321'));
        $this->assertSame(['551187654321', '5511987654321'], Telefone::variantes('551187654321'));
        $this->assertSame(['551133334444'], Telefone::variantes('551133334444')); // fixo não ganha 9
        $this->assertSame('+55 (11) 98765-4321', Telefone::formatar('5511987654321'));
    }

    public function test_markdown_vira_formatacao_do_whatsapp(): void
    {
        $markdown = "## Vendas de **dezembro**\n\nO faturamento foi **R$ 10,00** e *subiu*.\n"
            ."- Camiseta\n* Boné\n\n| Produto | Qtd |\n|---|---:|\n| Camiseta | 12 |\n\n[Painel](https://exemplo.com)";

        $this->assertSame(
            "*Vendas de dezembro*\n\nO faturamento foi *R$ 10,00* e _subiu_.\n"
            ."• Camiseta\n• Boné\n\nProduto · Qtd\nCamiseta · 12\n\nPainel (https://exemplo.com)",
            FormatadorWhatsApp::markdown($markdown),
        );
    }

    public function test_resposta_junta_avisos_e_fonte(): void
    {
        $texto = FormatadorWhatsApp::resposta([
            'texto' => 'Nenhuma venda.',
            'avisos' => ['Nenhuma venda no período.'],
            'fonte' => [['tabelas' => ['vendas'], 'periodo' => '01/12/2026 a 15/12/2026'], ['tabelas' => []]],
        ]);

        $this->assertSame(
            "Nenhuma venda.\n\n⚠️ _Nenhuma venda no período._\n\n_Fonte: vendas (01/12/2026 a 15/12/2026); banco da loja_",
            $texto,
        );
    }

    public function test_divide_texto_longo_entre_paragrafos(): void
    {
        $paragrafo = str_repeat('palavra ', 300); // ~2400 caracteres
        $partes = FormatadorWhatsApp::dividir(trim($paragrafo)."\n\n".trim($paragrafo));

        $this->assertCount(2, $partes);
        foreach ($partes as $parte) {
            $this->assertLessThanOrEqual(FormatadorWhatsApp::MAX_TEXTO, mb_strlen($parte));
        }
    }

    public static function graficos(): array
    {
        $dias = array_map(fn ($d) => ['rotulo' => sprintf('2026-12-%02d', $d), 'faturamento' => $d * 137.5], range(1, 15));
        $produtos = array_map(fn ($i) => ['rotulo' => "Produto $i com nome comprido", 'quantidade' => 30 - $i], range(1, 12));

        return [
            'linha' => [['tipo' => 'linha', 'eixos' => ['x' => 'dia', 'y' => 'faturamento'], 'dados' => $dias], 1000, 560],
            'barras' => [['tipo' => 'barras', 'eixos' => ['x' => 'vendedor', 'y' => 'faturamento'],
                'dados' => [['rotulo' => 'Ana', 'faturamento' => 1500], ['rotulo' => 'Bruno', 'faturamento' => 900.5]]], 1000, 560],
            'horizontais' => [['tipo' => 'barras', 'eixos' => ['x' => 'produto', 'y' => 'quantidade'], 'dados' => $produtos], 1000, null],
            'duas séries' => [['tipo' => 'barras', 'eixos' => ['x' => 'produto', 'y' => 'quantidade_atual'],
                'series' => ['quantidade_atual', 'estoque_minimo'],
                'dados' => [['rotulo' => 'Boné', 'quantidade_atual' => 2, 'estoque_minimo' => 5],
                    ['rotulo' => 'Meia', 'quantidade_atual' => 0, 'estoque_minimo' => 10]]], 1000, 560],
        ];
    }

    #[DataProvider('graficos')]
    public function test_desenha_png(array $spec, int $largura, ?int $altura): void
    {
        if (! function_exists('imagettftext')) {
            $this->markTestSkipped('PHP sem GD/FreeType (o Dockerfile do painel instala).');
        }
        $png = GraficoPng::desenhar($spec);

        $this->assertNotNull($png);
        $this->assertStringStartsWith("\x89PNG", $png);
        [$w, $h] = getimagesizefromstring($png);
        $this->assertSame($largura, $w);
        if ($altura) {
            $this->assertSame($altura, $h);
        }
    }

    public function test_spec_invalida_nao_vira_png(): void
    {
        $this->assertNull(GraficoPng::desenhar(['tipo' => 'pizza', 'dados' => []]));
        $this->assertNull(GraficoPng::desenhar(null));
    }
}
