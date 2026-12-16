<?php

namespace App\Http\Controllers;

use App\Jobs\ResponderWhatsApp;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;

/**
 * Webhook da WhatsApp Cloud API (Meta) para o número deste cliente.
 *
 * GET: verificação do webhook (hub.verify_token = WHATSAPP_TOKEN_VERIFICACAO).
 * POST: só aceita corpo assinado com o segredo do app (X-Hub-Signature-256). Responde 200 na hora
 * e coloca cada mensagem nova na fila: o agente pode levar segundos e a Meta reenvia se demorar.
 * A Meta também reenvia o mesmo evento às vezes; o id da mensagem impede responder duas vezes.
 */
class WebhookWhatsApp extends Controller
{
    public function verificar(Request $request): Response
    {
        $esperado = (string) config('services.whatsapp.token_verificacao');

        if ($esperado !== '' && $request->query('hub_mode') === 'subscribe'
            && hash_equals($esperado, (string) $request->query('hub_verify_token'))) {
            return response((string) $request->query('hub_challenge'), 200, ['Content-Type' => 'text/plain']);
        }

        return response('', 403);
    }

    public function receber(Request $request): Response
    {
        $segredo = (string) config('services.whatsapp.segredo_app');
        if ($segredo === '') {
            Log::error('whatsapp: WHATSAPP_SEGREDO_APP não configurado; webhook recusado');

            return response('', 503);
        }

        $assinatura = 'sha256='.hash_hmac('sha256', $request->getContent(), $segredo);
        if (! hash_equals($assinatura, (string) $request->header('X-Hub-Signature-256'))) {
            return response('', 403);
        }

        foreach ($request->json('entry') ?? [] as $entrada) {
            foreach ($entrada['changes'] ?? [] as $mudanca) {
                // Só mensagens recebidas; status (entregue, lida) e outros eventos são ignorados.
                foreach ($mudanca['value']['messages'] ?? [] as $mensagem) {
                    $this->enfileirar($mensagem);
                }
            }
        }

        return response('', 200);
    }

    private function enfileirar(array $mensagem): void
    {
        $id = (string) ($mensagem['id'] ?? '');
        $de = preg_replace('/\D+/', '', (string) ($mensagem['from'] ?? ''));
        if ($id === '' || $de === '') {
            return;
        }

        try {
            DB::table('whatsapp_recebidas')->insert(['mensagem_id' => $id, 'created_at' => now()]);
        } catch (UniqueConstraintViolationException) {
            return; // reenvio da Meta: já está na fila
        }

        $texto = ($mensagem['type'] ?? null) === 'text' ? (string) ($mensagem['text']['body'] ?? '') : null;
        ResponderWhatsApp::dispatch($de, $texto);
    }
}
