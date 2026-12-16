<?php

namespace App\Servicos;

use GdImage;

/**
 * Desenha a spec de gráfico do agente num PNG (GD), para canais sem navegador, como o WhatsApp.
 * Usa a mesma conversão do chat (GraficoChartJs::configurar): nomes, rótulos, cores e
 * barras horizontais a partir de 9 itens ficam iguais nos dois lugares.
 */
final class GraficoPng
{
    public const LARGURA = 1000;

    private const ALTURA = 560;

    private const FONTE = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';

    private const FONTE_NEGRITO = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf';

    private const TEXTO = '#1f2933';

    private const TEXTO_SUAVE = '#5b6672';

    private const GRADE = '#e4e7eb';

    /** PNG do gráfico; null se a spec não dá para desenhar ou o PHP está sem GD/FreeType. */
    public static function desenhar(mixed $spec): ?string
    {
        $grafico = GraficoChartJs::configurar($spec);
        if ($grafico === null || ! function_exists('imagettftext') || ! is_file(self::FONTE)) {
            return null;
        }
        $imagem = $grafico['horizontal'] ? self::horizontal($grafico) : self::vertical($grafico);

        ob_start();
        imagepng($imagem);

        return (string) ob_get_clean();
    }

    public static function titulo(array $grafico): string
    {
        return $grafico['eixos']['y'].' por '.mb_strtolower($grafico['eixos']['x']);
    }

    /** Barras verticais ou linha. */
    private static function vertical(array $g): GdImage
    {
        $img = self::tela(self::LARGURA, self::ALTURA);
        $n = count($g['rotulos']);
        [$min, $max, $passo] = self::escala($g);

        $topo = self::cabecalho($img, $g);
        $esquerda = 20 + max(array_map(
            fn ($v) => self::largura(self::valor($v, $g['formato']), 10),
            range($min, $max, $passo),
        ));
        $direita = self::LARGURA - 30;
        $base = self::ALTURA - 95;
        $y = fn (float $v) => $base - ($v - $min) / ($max - $min) * ($base - $topo);

        for ($v = $min; $v <= $max + $passo / 2; $v += $passo) {
            imageline($img, $esquerda, (int) $y($v), $direita, (int) $y($v), self::cor($img, self::GRADE));
            self::escrever($img, 10, $esquerda - 10, (int) $y($v) + 4, self::valor($v, $g['formato']), self::TEXTO_SUAVE, alinhar: 'dir');
        }

        $faixa = ($direita - $esquerda) / $n;
        $girar = $n > 8 || max(array_map(fn ($r) => self::largura($r, 10), $g['rotulos'])) > $faixa - 6;
        $cada = (int) max(1, ceil($n / 20));
        foreach ($g['rotulos'] as $i => $rotulo) {
            if ($i % $cada !== 0) {
                continue;
            }
            $x = (int) ($esquerda + $faixa * ($i + 0.5));
            $texto = mb_strimwidth($rotulo, 0, 22, '…');
            if ($girar) {
                self::escrever($img, 10, $x + 4, $base + 14, $texto, self::TEXTO_SUAVE, angulo: 40, alinhar: 'dir');
            } else {
                self::escrever($img, 10, $x, $base + 20, $texto, self::TEXTO_SUAVE, alinhar: 'centro');
            }
        }

        $zero = (int) $y(max($min, 0));
        $nSeries = count($g['series']);
        $mostrarValores = $g['tipo'] === 'bar' && $n * $nSeries <= 12;
        foreach ($g['series'] as $s => $serie) {
            $cor = self::cor($img, $serie['cor']);
            $anterior = null;
            foreach ($serie['valores'] as $i => $v) {
                if ($v === null) {
                    $anterior = null;

                    continue;
                }
                if ($g['tipo'] === 'bar') {
                    $grupo = $faixa * 0.7;
                    $x0 = $esquerda + $faixa * $i + ($faixa - $grupo) / 2 + $s * $grupo / $nSeries;
                    $x1 = $x0 + $grupo / $nSeries - 2;
                    imagefilledrectangle($img, (int) $x0, (int) min($y($v), $zero), (int) $x1, (int) max($y($v), $zero), $cor);
                    if ($mostrarValores) {
                        self::escrever($img, 9, (int) (($x0 + $x1) / 2), (int) min($y($v), $zero) - 6,
                            self::valor($v, $g['formato']), self::TEXTO, alinhar: 'centro');
                    }
                } else {
                    $ponto = [(int) ($esquerda + $faixa * ($i + 0.5)), (int) $y($v)];
                    if ($anterior) {
                        imagesetthickness($img, 3);
                        imageline($img, $anterior[0], $anterior[1], $ponto[0], $ponto[1], $cor);
                        imagesetthickness($img, 1);
                    }
                    imagefilledellipse($img, $ponto[0], $ponto[1], 8, 8, $cor);
                    $anterior = $ponto;
                }
            }
        }
        imageline($img, $esquerda, $zero, $direita, $zero, self::cor($img, self::TEXTO_SUAVE));

        return $img;
    }

    /** Barras horizontais (muitos itens): um item por linha, valor no fim da barra. */
    private static function horizontal(array $g): GdImage
    {
        $n = count($g['rotulos']);
        $nSeries = count($g['series']);
        $linha = 18 * $nSeries + 14;
        $altura = 80 + ($nSeries > 1 ? 24 : 0) + $n * $linha + 30;
        $img = self::tela(self::LARGURA, $altura);
        [$min, $max] = self::escala($g);

        $topo = self::cabecalho($img, $g) + 6;
        $rotulos = array_map(fn ($r) => mb_strimwidth($r, 0, 34, '…'), $g['rotulos']);
        $esquerda = min(380, 20 + max(array_map(fn ($r) => self::largura($r, 11), $rotulos)));
        $direita = self::LARGURA - 130;
        $x = fn (float $v) => $esquerda + ($v - $min) / ($max - $min) * ($direita - $esquerda);
        $zero = (int) $x(max($min, 0));

        foreach ($rotulos as $i => $rotulo) {
            $y0 = $topo + $i * $linha;
            self::escrever($img, 11, $esquerda - 10, (int) ($y0 + $linha / 2 + 4), $rotulo, self::TEXTO, alinhar: 'dir');
            foreach ($g['series'] as $s => $serie) {
                $v = $serie['valores'][$i];
                if ($v === null) {
                    continue;
                }
                $b0 = $y0 + 7 + $s * 18;
                imagefilledrectangle($img, (int) min($x($v), $zero), $b0, (int) max($x($v), $zero), $b0 + 15,
                    self::cor($img, $serie['cor']));
                self::escrever($img, 10, (int) max($x($v), $zero) + 6, $b0 + 12, self::valor($v, $g['formato']), self::TEXTO);
            }
        }
        imageline($img, $zero, $topo, $zero, $topo + $n * $linha, self::cor($img, self::TEXTO_SUAVE));

        return $img;
    }

    /** Título e, com mais de uma série, a legenda. Devolve onde a área do gráfico começa. */
    private static function cabecalho(GdImage $img, array $g): int
    {
        self::escrever($img, 16, 24, 38, self::titulo($g), self::TEXTO, negrito: true);
        if (count($g['series']) < 2) {
            return 70;
        }
        $x = 24;
        foreach ($g['series'] as $serie) {
            imagefilledrectangle($img, $x, 56, $x + 12, 68, self::cor($img, $serie['cor']));
            self::escrever($img, 11, $x + 18, 67, $serie['nome'], self::TEXTO);
            $x += 40 + self::largura($serie['nome'], 11);
        }

        return 94;
    }

    /** [mínimo, máximo, passo] arredondados, sempre incluindo o zero. */
    private static function escala(array $g): array
    {
        $valores = array_filter(array_merge(...array_column($g['series'], 'valores')), fn ($v) => $v !== null);
        $min = min(0.0, ...($valores ?: [0.0]));
        $max = max(0.0, ...($valores ?: [0.0]));
        if ($max == $min) {
            $max = $min + 1;
        }
        $bruto = ($max - $min) / 5;
        $potencia = 10 ** floor(log10($bruto));
        $passo = $potencia * match (true) {
            $bruto / $potencia <= 1 => 1,
            $bruto / $potencia <= 2 => 2,
            $bruto / $potencia <= 5 => 5,
            default => 10,
        };

        return [floor($min / $passo) * $passo, ceil($max / $passo) * $passo, $passo];
    }

    private static function valor(float $v, string $formato): string
    {
        $decimais = $formato === 'moeda' && abs($v) < 1000 && floor($v) != $v ? 2 : 0;
        if ($formato !== 'moeda' && floor($v) != $v) {
            $decimais = 1;
        }
        $numero = number_format($v, $decimais, ',', '.');

        return $formato === 'moeda' ? 'R$ '.$numero : $numero;
    }

    private static function tela(int $largura, int $altura): GdImage
    {
        $img = imagecreatetruecolor($largura, $altura);
        imagefill($img, 0, 0, self::cor($img, '#ffffff'));

        return $img;
    }

    private static function cor(GdImage $img, string $hex): int
    {
        [$r, $g, $b] = sscanf($hex, '#%02x%02x%02x');

        return imagecolorallocate($img, $r, $g, $b);
    }

    private static function largura(string $texto, int $tamanho, bool $negrito = false): int
    {
        $caixa = imagettfbbox($tamanho, 0, $negrito ? self::FONTE_NEGRITO : self::FONTE, $texto);

        return (int) abs($caixa[2] - $caixa[0]);
    }

    private static function escrever(GdImage $img, int $tamanho, int $x, int $y, string $texto, string $cor,
        bool $negrito = false, int $angulo = 0, string $alinhar = 'esq'): void
    {
        $largura = self::largura($texto, $tamanho, $negrito);
        if ($angulo === 0) {
            $x -= match ($alinhar) { 'dir' => $largura, 'centro' => intdiv($largura, 2), default => 0 };
        } elseif ($alinhar === 'dir') {
            // Texto girado termina no ponto (x, y): recua pela projeção da largura.
            $x -= (int) ($largura * cos(deg2rad($angulo)));
            $y += (int) ($largura * sin(deg2rad($angulo)));
        }
        imagettftext($img, $tamanho, $angulo, $x, $y, self::cor($img, $cor),
            $negrito ? self::FONTE_NEGRITO : self::FONTE, $texto);
    }
}
