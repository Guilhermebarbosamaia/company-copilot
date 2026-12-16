<?php

namespace App\Servicos\WhatsApp;

use Illuminate\Http\Client\PendingRequest;
use Illuminate\Support\Facades\Http;
use RuntimeException;

/**
 * Envia mensagens pela WhatsApp Cloud API (Meta), com o número deste cliente.
 * Só respostas a quem escreveu (janela de 24 h): nada de mensagem iniciada pelo painel.
 */
class ApiWhatsApp
{
    public function configurada(): bool
    {
        return filled(config('services.whatsapp.token')) && filled(config('services.whatsapp.numero_id'));
    }

    public function enviarTexto(string $para, string $texto): void
    {
        $this->mensagem($para, ['type' => 'text', 'text' => ['body' => $texto, 'preview_url' => false]]);
    }

    /** Sobe o PNG e manda como imagem; a legenda tem até 1024 caracteres. */
    public function enviarImagem(string $para, string $png, ?string $legenda = null): void
    {
        $resposta = $this->cliente()
            ->attach('file', $png, 'grafico.png', ['Content-Type' => 'image/png'])
            ->post($this->url('media'), ['messaging_product' => 'whatsapp', 'type' => 'image/png']);
        $id = $resposta->json('id');
        if ($resposta->failed() || ! $id) {
            throw new RuntimeException('WhatsApp recusou a imagem: HTTP '.$resposta->status().' '.$resposta->body());
        }

        $imagem = ['id' => $id];
        if ($legenda !== null && $legenda !== '') {
            $imagem['caption'] = $legenda;
        }
        $this->mensagem($para, ['type' => 'image', 'image' => $imagem]);
    }

    private function mensagem(string $para, array $conteudo): void
    {
        $resposta = $this->cliente()->asJson()->post($this->url('messages'), [
            'messaging_product' => 'whatsapp',
            'recipient_type' => 'individual',
            'to' => $para,
            ...$conteudo,
        ]);
        if ($resposta->failed()) {
            throw new RuntimeException('WhatsApp recusou a mensagem: HTTP '.$resposta->status().' '.$resposta->body());
        }
    }

    private function cliente(): PendingRequest
    {
        if (! $this->configurada()) {
            throw new RuntimeException('WhatsApp sem WHATSAPP_TOKEN ou WHATSAPP_NUMERO_ID.');
        }

        return Http::withToken((string) config('services.whatsapp.token'))->acceptJson()->timeout(30);
    }

    private function url(string $recurso): string
    {
        return rtrim((string) config('services.whatsapp.url'), '/').'/'.config('services.whatsapp.versao')
            .'/'.config('services.whatsapp.numero_id').'/'.$recurso;
    }
}
