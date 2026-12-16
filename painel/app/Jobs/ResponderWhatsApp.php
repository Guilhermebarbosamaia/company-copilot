<?php

namespace App\Jobs;

use App\Models\Conversa;
use App\Models\User;
use App\Servicos\AgenteIndisponivel;
use App\Servicos\ClienteAgente;
use App\Servicos\GraficoPng;
use App\Servicos\WhatsApp\ApiWhatsApp;
use App\Servicos\WhatsApp\FormatadorWhatsApp;
use App\Servicos\WhatsApp\Telefone;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Illuminate\Support\Facades\Log;
use Throwable;

/**
 * Responde uma mensagem recebida no WhatsApp: acha o usuário pelo telefone, pergunta ao agente
 * (com o histórico da conversa do WhatsApp) e devolve texto e, se houver, o gráfico como imagem.
 *
 * A conversa fica gravada como as do chat (canal "whatsapp") e aparece na lista lateral do painel.
 * Mensagens seguidas continuam a mesma conversa; depois de JANELA_HORAS sem falar, começa outra.
 * Número sem usuário cadastrado não recebe resposta (cada mensagem enviada tem custo).
 */
class ResponderWhatsApp implements ShouldQueue
{
    use Queueable;

    public const JANELA_HORAS = 12;

    public const MAX_PERGUNTA = 2000;

    /** O agente pode demorar; sem nova tentativa para não responder duas vezes. */
    public int $tries = 1;

    public int $timeout = 180;

    public function __construct(
        public string $de,
        public ?string $texto,
    ) {}

    public function handle(ClienteAgente $agente, ApiWhatsApp $whatsapp): void
    {
        $usuario = User::whereIn('whatsapp', Telefone::variantes($this->de))->first();
        if (! $usuario) {
            Log::info('whatsapp: mensagem de número não cadastrado ignorada', ['de' => $this->mascarado()]);

            return;
        }

        $pergunta = trim((string) $this->texto);
        if ($pergunta === '') {
            $whatsapp->enviarTexto($this->de, 'Por enquanto eu só entendo mensagens de texto. Escreva sua pergunta sobre a loja.');

            return;
        }
        if (mb_strlen($pergunta) > self::MAX_PERGUNTA) {
            $whatsapp->enviarTexto($this->de, 'A pergunta pode ter até '.self::MAX_PERGUNTA.' caracteres. Pode resumir?');

            return;
        }

        $conversa = $usuario->conversas()
            ->where('canal', 'whatsapp')
            ->where('updated_at', '>=', now()->subHours(self::JANELA_HORAS))
            ->latest('updated_at')->latest('id')
            ->first();

        // As últimas mensagens, em ordem cronológica. reorder(): a relação já ordena por id crescente.
        $historico = $conversa
            ? $conversa->mensagens()->reorder('id', 'desc')->limit(ClienteAgente::MAX_HISTORICO)->get()
                ->reverse()->map(fn ($m) => ['papel' => $m->papel, 'texto' => $m->texto])->values()->all()
            : [];

        try {
            $resposta = $agente->perguntar((string) $usuario->email, $pergunta, $historico);
        } catch (AgenteIndisponivel $e) {
            $whatsapp->enviarTexto($this->de, $e->getMessage());

            return;
        }

        // Só grava depois que o agente respondeu: falha não deixa conversa vazia na lista.
        $conversa ??= $usuario->conversas()->create(['titulo' => Conversa::tituloDe($pergunta), 'canal' => 'whatsapp']);
        $conversa->mensagens()->create(['papel' => 'usuario', 'texto' => $pergunta]);
        $conversa->mensagens()->create([
            'papel' => 'assistente',
            'texto' => $resposta['texto'],
            'grafico' => $resposta['grafico'] ?? null,
            'fonte' => $resposta['fonte'] ?? [],
            'avisos' => $resposta['avisos'] ?? [],
        ]);

        $this->enviar($whatsapp, $resposta);
    }

    /** Texto curto vai como legenda do gráfico (uma mensagem só); texto longo vai antes da imagem. */
    private function enviar(ApiWhatsApp $whatsapp, array $resposta): void
    {
        $texto = FormatadorWhatsApp::resposta($resposta);
        $png = null;
        try {
            $png = GraficoPng::desenhar($resposta['grafico'] ?? null);
        } catch (Throwable $e) {
            Log::warning('whatsapp: não consegui desenhar o gráfico', ['erro' => $e->getMessage()]);
        }

        if ($png !== null && mb_strlen($texto) <= FormatadorWhatsApp::MAX_LEGENDA) {
            $whatsapp->enviarImagem($this->de, $png, $texto);

            return;
        }
        foreach (FormatadorWhatsApp::dividir($texto) as $parte) {
            $whatsapp->enviarTexto($this->de, $parte);
        }
        if ($png !== null) {
            $whatsapp->enviarImagem($this->de, $png);
        }
    }

    public function failed(?Throwable $e): void
    {
        Log::error('whatsapp: falha ao responder', ['de' => $this->mascarado(), 'erro' => $e?->getMessage()]);
    }

    /** Telefone nos logs só com os 4 últimos dígitos. */
    private function mascarado(): string
    {
        return str_repeat('*', max(0, strlen($this->de) - 4)).substr($this->de, -4);
    }
}
