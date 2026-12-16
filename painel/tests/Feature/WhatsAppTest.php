<?php

namespace Tests\Feature;

use App\Livewire\Chat;
use App\Models\Conversa;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Client\Request;
use Illuminate\Support\Facades\Http;
use Livewire\Livewire;
use Tests\TestCase;

/**
 * WhatsApp (M12): webhook da Meta → fila → agente → resposta pela Cloud API.
 * A fila roda em modo sync nos testes; agente e Meta são falsos (Http::fake), sem internet.
 */
class WhatsAppTest extends TestCase
{
    use RefreshDatabase;

    private const SEGREDO = 'segredo-de-teste';

    private const URL_MSG = 'https://graph.facebook.com/v23.0/123456/messages';

    private const URL_MIDIA = 'https://graph.facebook.com/v23.0/123456/media';

    protected function setUp(): void
    {
        parent::setUp();
        config([
            'services.whatsapp.token' => 'token-meta',
            'services.whatsapp.numero_id' => '123456',
            'services.whatsapp.segredo_app' => self::SEGREDO,
            'services.whatsapp.token_verificacao' => 'verifica-123',
            'services.whatsapp.versao' => 'v23.0',
            'services.whatsapp.url' => 'https://graph.facebook.com',
        ]);
        Http::preventStrayRequests();
    }

    private function fakes(array $resposta = [], int $statusAgente = 200): void
    {
        Http::fake([
            'agente:8001/chat' => Http::response($resposta + [
                'texto' => 'O faturamento de dezembro foi **R$ 1.234,56**.',
                'grafico' => null,
                'fonte' => [['tabelas' => ['vendas'], 'periodo' => '01/12/2026 a 15/12/2026']],
                'avisos' => [],
            ], $statusAgente),
            self::URL_MIDIA => Http::response(['id' => 'midia-1']),
            self::URL_MSG => Http::response(['messages' => [['id' => 'wamid.resposta']]]),
        ]);
    }

    private function evento(string $de, ?string $texto, string $id = 'wamid.1', string $tipo = 'text'): array
    {
        $mensagem = ['from' => $de, 'id' => $id, 'timestamp' => '1765800000', 'type' => $tipo];
        if ($tipo === 'text') {
            $mensagem['text'] = ['body' => $texto];
        }

        return ['object' => 'whatsapp_business_account', 'entry' => [['id' => 'waba', 'changes' => [[
            'field' => 'messages',
            'value' => ['messaging_product' => 'whatsapp', 'metadata' => ['phone_number_id' => '123456'],
                'contacts' => [['wa_id' => $de]], 'messages' => [$mensagem]],
        ]]]]];
    }

    private function postar(array $corpo, ?string $segredo = self::SEGREDO)
    {
        $json = json_encode($corpo);
        $cabecalhos = ['Content-Type' => 'application/json'];
        if ($segredo !== null) {
            $cabecalhos['X-Hub-Signature-256'] = 'sha256='.hash_hmac('sha256', $json, $segredo);
        }

        return $this->call('POST', '/whatsapp/webhook', [], [], [], $this->transformHeadersToServerVars($cabecalhos), $json);
    }

    /** @return list<Request> mensagens enviadas à Meta */
    private function enviadas(): array
    {
        // values(): recorded() filtra mas mantém as posições originais (a chamada ao agente vem antes).
        return Http::recorded(fn (Request $r) => $r->url() === self::URL_MSG)->map(fn ($par) => $par[0])->values()->all();
    }

    public function test_verificacao_do_webhook(): void
    {
        $this->get('/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=verifica-123&hub.challenge=4242')
            ->assertOk()->assertSeeText('4242');
        $this->get('/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=errado&hub.challenge=4242')
            ->assertForbidden();
    }

    public function test_recusa_corpo_sem_assinatura_valida(): void
    {
        $this->fakes();
        User::factory()->create(['whatsapp' => '5511987654321']);

        $this->postar($this->evento('5511987654321', 'oi'), segredo: null)->assertForbidden();
        $this->postar($this->evento('5511987654321', 'oi'), segredo: 'outro-segredo')->assertForbidden();

        Http::assertNothingSent();
    }

    public function test_sem_segredo_configurado_o_webhook_fica_fechado(): void
    {
        config(['services.whatsapp.segredo_app' => '']);

        $this->postar($this->evento('5511987654321', 'oi'))->assertStatus(503);
    }

    public function test_responde_quem_tem_telefone_cadastrado(): void
    {
        $this->fakes();
        $maria = User::factory()->create(['email' => 'maria@loja.com', 'whatsapp' => '5511987654321']);

        $this->postar($this->evento('5511987654321', 'Quanto faturei em dezembro?'))->assertOk();

        Http::assertSent(fn (Request $r) => $r->url() === 'http://agente:8001/chat'
            && $r['usuario'] === 'maria@loja.com' && $r['pergunta'] === 'Quanto faturei em dezembro?'
            && $r->hasHeader('Authorization', 'Bearer token-de-teste'));

        [$envio] = $this->enviadas();
        $this->assertSame('5511987654321', $envio['to']);
        $this->assertSame('text', $envio['type']);
        $this->assertTrue($envio->hasHeader('Authorization', 'Bearer token-meta'));
        // markdown → WhatsApp, e a fonte vai junto (rastreabilidade).
        $this->assertStringContainsString('*R$ 1.234,56*', $envio['text']['body']);
        $this->assertStringContainsString('Fonte: vendas (01/12/2026 a 15/12/2026)', $envio['text']['body']);

        $conversa = $maria->conversas()->sole();
        $this->assertSame('whatsapp', $conversa->canal);
        $this->assertSame(['usuario', 'assistente'], $conversa->mensagens->pluck('papel')->all());
    }

    public function test_celular_sem_o_nono_digito_tambem_e_reconhecido(): void
    {
        $this->fakes();
        User::factory()->create(['whatsapp' => '5511987654321']);

        $this->postar($this->evento('551187654321', 'oi'))->assertOk();

        $this->assertSame('551187654321', $this->enviadas()[0]['to']);
    }

    public function test_numero_nao_cadastrado_nao_recebe_resposta(): void
    {
        $this->fakes();
        User::factory()->create(['whatsapp' => '5511987654321']);

        $this->postar($this->evento('5521999990000', 'Quanto faturei?'))->assertOk();

        Http::assertNothingSent();
        $this->assertSame(0, Conversa::count());
    }

    public function test_reenvio_da_meta_nao_responde_duas_vezes(): void
    {
        $this->fakes();
        User::factory()->create(['whatsapp' => '5511987654321']);

        $this->postar($this->evento('5511987654321', 'oi', id: 'wamid.X'))->assertOk();
        $this->postar($this->evento('5511987654321', 'oi', id: 'wamid.X'))->assertOk();

        $this->assertCount(1, $this->enviadas());
    }

    public function test_perguntas_seguidas_continuam_a_conversa_com_historico(): void
    {
        $this->fakes();
        $maria = User::factory()->create(['whatsapp' => '5511987654321']);

        $this->postar($this->evento('5511987654321', 'Quanto faturei em dezembro?', id: 'wamid.1'));
        $this->postar($this->evento('5511987654321', 'E em novembro?', id: 'wamid.2'));

        Http::assertSent(fn (Request $r) => $r->url() === 'http://agente:8001/chat' && $r['pergunta'] === 'E em novembro?'
            && $r['historico'] === [
                ['papel' => 'usuario', 'texto' => 'Quanto faturei em dezembro?'],
                ['papel' => 'assistente', 'texto' => 'O faturamento de dezembro foi **R$ 1.234,56**.'],
            ]);
        $this->assertSame(1, $maria->conversas()->count());
    }

    public function test_conversa_longa_manda_as_ultimas_mensagens_em_ordem(): void
    {
        $this->fakes();
        $maria = User::factory()->create(['whatsapp' => '5511987654321']);
        $conversa = $maria->conversas()->create(['titulo' => 'Longa', 'canal' => 'whatsapp']);
        $total = \App\Servicos\ClienteAgente::MAX_HISTORICO + 4;
        for ($i = 1; $i <= $total; $i++) {
            $conversa->mensagens()->create(['papel' => $i % 2 ? 'usuario' : 'assistente', 'texto' => "m{$i}"]);
        }

        $this->postar($this->evento('5511987654321', 'e agora?'))->assertOk();

        $esperado = array_map(fn ($i) => "m{$i}", range($total - \App\Servicos\ClienteAgente::MAX_HISTORICO + 1, $total));
        Http::assertSent(fn (Request $r) => $r->url() === 'http://agente:8001/chat'
            && array_column($r['historico'], 'texto') === $esperado);
    }

    public function test_depois_da_janela_comeca_outra_conversa(): void
    {
        $this->fakes();
        $maria = User::factory()->create(['whatsapp' => '5511987654321']);

        $this->postar($this->evento('5511987654321', 'Quanto faturei em dezembro?', id: 'wamid.1'));
        $this->travel(13)->hours();
        $this->postar($this->evento('5511987654321', 'E o estoque?', id: 'wamid.2'));

        $this->assertSame(2, $maria->conversas()->count());
        Http::assertSent(fn (Request $r) => $r->url() === 'http://agente:8001/chat' && $r['pergunta'] === 'E o estoque?'
            && $r['historico'] === []);
    }

    public function test_grafico_vai_como_imagem_com_o_texto_na_legenda(): void
    {
        if (! function_exists('imagettftext')) {
            $this->markTestSkipped('PHP sem GD/FreeType (o Dockerfile do painel instala).');
        }
        $this->fakes(['grafico' => [
            'tipo' => 'barras', 'eixos' => ['x' => 'produto', 'y' => 'quantidade'],
            'dados' => [['rotulo' => 'Camiseta', 'quantidade' => 12], ['rotulo' => 'Boné', 'quantidade' => 5]],
        ]]);
        User::factory()->create(['whatsapp' => '5511987654321']);

        $this->postar($this->evento('5511987654321', 'O que mais vendeu?'));

        Http::assertSent(fn (Request $r) => $r->url() === self::URL_MIDIA && $r->isMultipart()
            && collect($r->data())->contains(fn ($parte) => $parte['name'] === 'file'
                && str_starts_with($parte['contents'], "\x89PNG")));
        [$envio] = $this->enviadas();
        $this->assertSame('image', $envio['type']);
        $this->assertSame('midia-1', $envio['image']['id']);
        $this->assertStringContainsString('*R$ 1.234,56*', $envio['image']['caption']);
    }

    public function test_agente_fora_do_ar_vira_mensagem_amigavel(): void
    {
        $this->fakes(statusAgente: 502);
        $maria = User::factory()->create(['whatsapp' => '5511987654321']);

        $this->postar($this->evento('5511987654321', 'oi'))->assertOk();

        $this->assertStringContainsString('não respondeu agora', $this->enviadas()[0]['text']['body']);
        $this->assertSame(0, $maria->conversas()->count());
    }

    public function test_mensagem_que_nao_e_texto(): void
    {
        $this->fakes();
        User::factory()->create(['whatsapp' => '5511987654321']);

        $this->postar($this->evento('5511987654321', null, tipo: 'audio'))->assertOk();

        Http::assertNotSent(fn (Request $r) => $r->url() === 'http://agente:8001/chat');
        $this->assertStringContainsString('só entendo mensagens de texto', $this->enviadas()[0]['text']['body']);
    }

    public function test_status_de_entrega_e_ignorado(): void
    {
        $this->fakes();
        $corpo = ['object' => 'whatsapp_business_account', 'entry' => [['changes' => [[
            'field' => 'messages', 'value' => ['statuses' => [['id' => 'wamid.r', 'status' => 'read']]],
        ]]]]];

        $this->postar($corpo)->assertOk();

        Http::assertNothingSent();
    }

    public function test_conversa_do_whatsapp_aparece_marcada_no_chat(): void
    {
        $maria = User::factory()->create();
        $maria->conversas()->create(['titulo' => 'Quanto faturei?', 'canal' => 'whatsapp']);

        $this->actingAs($maria);
        Livewire::test(Chat::class)->assertSeeHtml('<span class="canal">WhatsApp</span>');
    }
}
