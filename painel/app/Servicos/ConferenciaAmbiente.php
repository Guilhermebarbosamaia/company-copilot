<?php

namespace App\Servicos;

use RuntimeException;

/**
 * Recusa subir em produção com senha ou token de exemplo.
 *
 * Em APP_ENV=production o painel não sobe se a senha do banco, a senha do papel só leitura
 * (dashboard) ou o token do agente estiverem vazios, forem os valores de exemplo do .env.example
 * ("troque-...") ou se o token for curto demais; nem com APP_DEBUG ligado (mostraria detalhes
 * internos nas páginas de erro). Fora de produção nada é conferido. O mesmo vale para o agente
 * (agente/seguranca.py).
 */
class ConferenciaAmbiente
{
    public const PREFIXO_EXEMPLO = 'troque-';

    public const TOKEN_MINIMO = 32;

    /**
     * @param  array{senha_banco: ?string, senha_negocio: ?string, token_agente: ?string, debug: bool}  $valores
     *
     * @throws RuntimeException
     */
    public static function conferir(string $ambiente, array $valores): void
    {
        if ($ambiente !== 'production') {
            return;
        }

        $problemas = self::problemas($valores);
        if ($problemas !== []) {
            throw new RuntimeException(
                'Painel não sobe em produção com configuração insegura: '.implode('; ', $problemas)
                .'. Gere valores novos no .env (ex.: openssl rand -hex 32).'
            );
        }
    }

    /**
     * @param  array{senha_banco: ?string, senha_negocio: ?string, token_agente: ?string, debug: bool}  $valores
     * @return list<string>
     */
    public static function problemas(array $valores): array
    {
        $problemas = [];

        if (self::fraco($valores['senha_banco'] ?? null)) {
            $problemas[] = 'DB_PASSWORD está vazia ou com o valor de exemplo';
        }
        if (self::fraco($valores['senha_negocio'] ?? null)) {
            $problemas[] = 'AGENTE_DB_PASSWORD (NEGOCIO_DB_PASSWORD) está vazia ou com o valor de exemplo';
        }

        $token = trim((string) ($valores['token_agente'] ?? ''));
        if (self::fraco($token)) {
            $problemas[] = 'AGENTE_TOKEN está vazio ou com o valor de exemplo';
        } elseif (mb_strlen($token) < self::TOKEN_MINIMO) {
            $problemas[] = 'AGENTE_TOKEN tem menos de '.self::TOKEN_MINIMO.' caracteres';
        }

        if ($valores['debug'] ?? false) {
            $problemas[] = 'APP_DEBUG está ligado';
        }

        return $problemas;
    }

    private static function fraco(?string $valor): bool
    {
        $valor = trim((string) $valor);

        return $valor === '' || str_starts_with(mb_strtolower($valor), self::PREFIXO_EXEMPLO);
    }
}
