<?php

namespace App\Servicos\WhatsApp;

/**
 * Telefones do WhatsApp: só dígitos, com DDI (5511987654321).
 *
 * Celulares brasileiros antigos às vezes chegam no webhook sem o nono dígito
 * (551187654321 em vez de 5511987654321), então a busca tenta as duas formas.
 */
final class Telefone
{
    /**
     * Normaliza o que o dono digitou; null se não parece um telefone.
     * Com "+" ou "00" na frente o DDI já veio (+1 415 555 0100); sem isso, assume Brasil (55).
     */
    public static function normalizar(?string $valor): ?string
    {
        $valor = trim((string) $valor);
        $comDdi = str_starts_with($valor, '+') || str_starts_with($valor, '00');
        $digitos = preg_replace('/\D+/', '', $valor);
        if ($digitos === '') {
            return null;
        }
        $digitos = ltrim($digitos, '0');
        if (! $comDdi && (strlen($digitos) === 10 || strlen($digitos) === 11)) {
            $digitos = '55'.$digitos;
        }

        return strlen($digitos) >= 10 && strlen($digitos) <= 15 ? $digitos : null;
    }

    /** Formas equivalentes do mesmo número, para achar o usuário a partir do wa_id do webhook. */
    public static function variantes(string $numero): array
    {
        $numero = preg_replace('/\D+/', '', $numero);
        $variantes = [$numero];
        if (str_starts_with($numero, '55')) {
            $ddd = substr($numero, 2, 2);
            $resto = substr($numero, 4);
            if (strlen($resto) === 9 && $resto[0] === '9') {
                $variantes[] = '55'.$ddd.substr($resto, 1);
            } elseif (strlen($resto) === 8 && in_array($resto[0], ['6', '7', '8', '9'], true)) {
                $variantes[] = '55'.$ddd.'9'.$resto;
            }
        }

        return $variantes;
    }

    /** +55 (11) 98765-4321, para mostrar no painel. */
    public static function formatar(?string $numero): string
    {
        if (! $numero) {
            return '';
        }
        if (preg_match('/^55(\d{2})(\d{4,5})(\d{4})$/', $numero, $m)) {
            return "+55 ({$m[1]}) {$m[2]}-{$m[3]}";
        }

        return '+'.$numero;
    }
}
