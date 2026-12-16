<?php

namespace App\Servicos\WhatsApp;

/**
 * Converte a resposta do agente (markdown) para a formatação do WhatsApp e junta avisos e fonte.
 * WhatsApp: *negrito*, _itálico_, ~riscado~; sem títulos, tabelas nem links em markdown.
 */
final class FormatadorWhatsApp
{
    /** Limite de uma mensagem de texto do WhatsApp. */
    public const MAX_TEXTO = 4096;

    /** Limite da legenda de uma imagem. */
    public const MAX_LEGENDA = 1024;

    /** @param  array{texto: string, fonte?: array, avisos?: array}  $resposta */
    public static function resposta(array $resposta): string
    {
        $partes = [trim(self::markdown((string) ($resposta['texto'] ?? '')))];

        foreach ($resposta['avisos'] ?? [] as $aviso) {
            $partes[] = '⚠️ _'.trim((string) $aviso).'_';
        }

        $fontes = array_filter(array_map(self::fonte(...), $resposta['fonte'] ?? []));
        if ($fontes) {
            $partes[] = '_Fonte: '.implode('; ', array_unique($fontes)).'_';
        }

        return implode("\n\n", array_filter($partes, fn ($p) => $p !== ''));
    }

    public static function markdown(string $texto): string
    {
        $linhas = [];
        foreach (preg_split('/\R/u', $texto) as $linha) {
            // Tabela: some a linha separadora; as outras viram "a · b · c".
            if (preg_match('/^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/u', $linha)) {
                continue;
            }
            if (preg_match('/^\s*\|(.*)\|\s*$/u', $linha, $m)) {
                $linha = implode(' · ', array_map('trim', explode('|', $m[1])));
            }
            $linha = preg_replace_callback('/^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$/u',
                fn ($m) => "\x01".str_replace(['**', '__'], '', $m[1])."\x01", $linha);
            $linha = preg_replace('/^(\s*)[-*+]\s+/u', '$1• ', $linha);
            $linhas[] = $linha;
        }
        $texto = implode("\n", $linhas);

        $texto = preg_replace('/\*\*(.+?)\*\*|__(.+?)__/u', "\x01$1$2\x01", $texto);
        $texto = preg_replace('/(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])/u', '_$1_', $texto);
        $texto = preg_replace('/~~(.+?)~~/u', '~$1~', $texto);
        $texto = preg_replace('/\[([^\]]+)\]\((https?:[^)\s]+)\)/u', '$1 ($2)', $texto);
        $texto = str_replace("\x01\x01", '', $texto);

        return str_replace("\x01", '*', $texto);
    }

    /**
     * Quebra em mensagens de até $limite caracteres, de preferência entre parágrafos ou linhas.
     *
     * @return list<string>
     */
    public static function dividir(string $texto, int $limite = self::MAX_TEXTO): array
    {
        $partes = [];
        while (mb_strlen($texto) > $limite) {
            $pedaco = mb_substr($texto, 0, $limite);
            $corte = mb_strrpos($pedaco, "\n\n") ?: mb_strrpos($pedaco, "\n") ?: mb_strrpos($pedaco, ' ') ?: $limite;
            $partes[] = rtrim(mb_substr($texto, 0, $corte));
            $texto = ltrim(mb_substr($texto, $corte));
        }
        if ($texto !== '') {
            $partes[] = $texto;
        }

        return $partes;
    }

    private static function fonte(mixed $fonte): string
    {
        if (! is_array($fonte)) {
            return '';
        }
        $tabelas = implode(', ', (array) ($fonte['tabelas'] ?? [])) ?: 'banco da loja';

        return isset($fonte['periodo']) ? "{$tabelas} ({$fonte['periodo']})" : $tabelas;
    }
}
