<?php

namespace App\Servicos;

use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;

/**
 * Fala com o agente pela rede interna (POST /chat, token no header).
 * O painel nunca chama a API do Claude: só este cliente HTTP.
 */
class ClienteAgente
{
    /** O agente aceita até 40 mensagens de histórico. */
    public const MAX_HISTORICO = 40;

    /**
     * @param  list<array{papel: string, texto: string}>  $historico
     * @return array{texto: string, grafico: ?array, fonte: list<array>, avisos: list<string>}
     *
     * @throws AgenteIndisponivel
     */
    public function perguntar(string $usuario, string $pergunta, array $historico = []): array
    {
        $url = rtrim((string) config('services.agente.url'), '/').'/chat';
        $token = (string) config('services.agente.token');
        if ($token === '') {
            throw new AgenteIndisponivel('O painel está sem AGENTE_TOKEN configurado.');
        }

        try {
            $resposta = Http::withToken($token)
                ->acceptJson()
                ->timeout((int) config('services.agente.timeout'))
                ->post($url, [
                    'usuario' => $usuario,
                    'pergunta' => $pergunta,
                    'historico' => array_slice($historico, -self::MAX_HISTORICO),
                ]);
        } catch (ConnectionException $e) {
            Log::error('agente inacessível', ['erro' => $e->getMessage()]);
            throw new AgenteIndisponivel('Não consegui falar com o agente agora. Tente de novo em instantes.', previous: $e);
        }

        if ($resposta->failed()) {
            Log::error('agente respondeu com erro', ['status' => $resposta->status(), 'corpo' => $resposta->body()]);
            throw new AgenteIndisponivel(match ($resposta->status()) {
                422 => 'A pergunta não pôde ser processada. Tente reformular (até 2000 caracteres).',
                502 => 'O modelo de IA não respondeu agora. Tente de novo em instantes.',
                default => 'O agente está indisponível no momento. Avise o responsável pelo sistema.',
            });
        }

        $json = $resposta->json();

        return [
            'texto' => (string) ($json['texto'] ?? ''),
            'grafico' => is_array($json['grafico'] ?? null) ? $json['grafico'] : null,
            'fonte' => is_array($json['fonte'] ?? null) ? $json['fonte'] : [],
            'avisos' => is_array($json['avisos'] ?? null) ? array_values(array_map('strval', $json['avisos'])) : [],
        ];
    }
}
