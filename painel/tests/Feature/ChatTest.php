<?php

namespace Tests\Feature;

use App\Livewire\Chat;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Client\Request;
use Illuminate\Support\Facades\Http;
use Livewire\Livewire;
use Tests\TestCase;

/** O agente é simulado com Http::fake: nenhum teste sai para a rede nem chama a API do Claude. */
class ChatTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        Http::preventStrayRequests();
        config(['services.agente.url' => 'http://agente:8001', 'services.agente.token' => 'token-de-teste']);
        $this->actingAs(User::factory()->create(['email' => 'ana@empresa.com']));
    }

    private function respostaDoAgente(array $extra = []): array
    {
        return [
            'texto' => 'O mais vendido foi o **Café 500g**.',
            'grafico' => [
                'tipo' => 'barras',
                'eixos' => ['x' => 'produto', 'y' => 'quantidade'],
                'series' => ['quantidade'],
                'dados' => [['rotulo' => 'Café 500g', 'quantidade' => 42]],
            ],
            'fonte' => [['tabelas' => ['itens_venda', 'vendas', 'produtos'], 'periodo' => '01/12/2026 a 07/12/2026']],
            'avisos' => [],
            'ferramentas' => [['nome' => 'top_produtos', 'argumentos' => [], 'ok' => true, 'erro' => null]],
            'uso' => ['tokens_entrada' => 10],
            ...$extra,
        ];
    }

    public function test_pagina_do_chat_abre(): void
    {
        $this->get('/chat')->assertOk()->assertSee('Pergunte sobre produtos');
    }

    public function test_pergunta_vai_para_o_agente_com_token_e_resposta_aparece(): void
    {
        Http::fake(['agente:8001/chat' => Http::response($this->respostaDoAgente())]);

        Livewire::test(Chat::class)
            ->set('pergunta', 'Qual o produto mais vendido na semana?')
            ->call('enviar')
            ->assertSet('pergunta', '')
            ->assertSee('Café 500g')
            ->assertSee('itens_venda, vendas, produtos')
            ->assertSeeHtml('<strong>Café 500g</strong>');

        Http::assertSent(fn (Request $r) => $r->url() === 'http://agente:8001/chat'
            && $r->method() === 'POST'
            && $r->hasHeader('Authorization', 'Bearer token-de-teste')
            && $r['pergunta'] === 'Qual o produto mais vendido na semana?'
            && $r['usuario'] === 'ana@empresa.com'
            && $r['historico'] === []);
    }

    public function test_grafico_fica_guardado_na_mensagem(): void
    {
        Http::fake(['agente:8001/chat' => Http::response($this->respostaDoAgente())]);

        $c = Livewire::test(Chat::class)->set('pergunta', 'gráfico do top 1')->call('enviar');

        $this->assertSame('barras', $c->get('mensagens')[1]['grafico']['tipo']);
    }

    public function test_grafico_aparece_com_tabela_de_dados(): void
    {
        Http::fake(['agente:8001/chat' => Http::response($this->respostaDoAgente())]);

        Livewire::test(Chat::class)
            ->set('pergunta', 'top produtos')->call('enviar')
            ->assertSeeHtml('x-data="graficoChat(')
            ->assertSeeHtml('<canvas role="img"')
            ->assertSee('Ver dados')
            ->assertSeeHtml('<th>Produto</th>')
            ->assertSeeHtml('<th class="num">Quantidade</th>')
            ->assertSeeHtml('<td class="num">42</td>');
    }

    public function test_resposta_sem_grafico_nao_desenha_nada(): void
    {
        Http::fake(['agente:8001/chat' => Http::response($this->respostaDoAgente(['grafico' => null]))]);

        Livewire::test(Chat::class)
            ->set('pergunta', 'oi')->call('enviar')
            ->assertDontSeeHtml('<canvas')
            ->assertDontSee('Ver dados');
    }

    public function test_grafico_que_o_painel_nao_conhece_vira_aviso(): void
    {
        Http::fake(['agente:8001/chat' => Http::response($this->respostaDoAgente(['grafico' => ['tipo' => 'pizza', 'dados' => []]]))]);

        Livewire::test(Chat::class)
            ->set('pergunta', 'oi')->call('enviar')
            ->assertDontSeeHtml('<canvas')
            ->assertSee('o painel não sabe desenhar');
    }

    public function test_layout_carrega_o_chart_js_local(): void
    {
        $this->get('/chat')->assertOk()->assertSee('vendor/chartjs/chart.umd.min.js');
        $this->assertFileExists(public_path('vendor/chartjs/chart.umd.min.js'));
    }

    public function test_historico_vai_nas_perguntas_seguintes(): void
    {
        Http::fake(['agente:8001/chat' => Http::sequence()
            ->push($this->respostaDoAgente(['texto' => 'Primeira resposta']))
            ->push($this->respostaDoAgente(['texto' => 'Segunda resposta']))]);

        Livewire::test(Chat::class)
            ->set('pergunta', 'primeira')->call('enviar')
            ->set('pergunta', 'e a segunda?')->call('enviar')
            ->assertSee('Segunda resposta');

        $ultima = Http::recorded()[1][0];
        $this->assertSame([
            ['papel' => 'usuario', 'texto' => 'primeira'],
            ['papel' => 'assistente', 'texto' => 'Primeira resposta'],
        ], $ultima['historico']);
    }

    public function test_falha_do_agente_vira_mensagem_e_nao_entra_no_historico(): void
    {
        Http::fake(['agente:8001/chat' => Http::sequence()
            ->push(['detail' => 'falha'], 502)
            ->push($this->respostaDoAgente(['texto' => 'Agora foi']))]);

        Livewire::test(Chat::class)
            ->set('pergunta', 'primeira')->call('enviar')
            ->assertSee('O modelo de IA não respondeu agora')
            ->set('pergunta', 'de novo')->call('enviar')
            ->assertSee('Agora foi');

        $this->assertSame([['papel' => 'usuario', 'texto' => 'primeira']], Http::recorded()[1][0]['historico']);
    }

    public function test_agente_fora_do_ar(): void
    {
        Http::fake(fn () => throw new \Illuminate\Http\Client\ConnectionException('recusada'));

        Livewire::test(Chat::class)
            ->set('pergunta', 'oi')->call('enviar')
            ->assertSee('Não consegui falar com o agente agora');
    }

    public function test_sem_token_nao_chama_o_agente(): void
    {
        config(['services.agente.token' => '']);
        Http::fake();

        Livewire::test(Chat::class)
            ->set('pergunta', 'oi')->call('enviar')
            ->assertSee('sem AGENTE_TOKEN');

        Http::assertNothingSent();
    }

    public function test_texto_do_agente_nao_injeta_html(): void
    {
        Http::fake(['agente:8001/chat' => Http::response($this->respostaDoAgente(['texto' => 'oi <script>alert(1)</script>']))]);

        Livewire::test(Chat::class)
            ->set('pergunta', 'oi')->call('enviar')
            ->assertDontSeeHtml('<script>alert(1)</script>');
    }

    public function test_valida_pergunta(): void
    {
        Http::fake();

        Livewire::test(Chat::class)
            ->set('pergunta', '')->call('enviar')->assertHasErrors('pergunta')
            ->set('pergunta', str_repeat('a', 2001))->call('enviar')->assertHasErrors('pergunta');

        Http::assertNothingSent();
    }

    public function test_nova_conversa_limpa(): void
    {
        Http::fake(['agente:8001/chat' => Http::response($this->respostaDoAgente())]);

        Livewire::test(Chat::class)
            ->set('pergunta', 'oi')->call('enviar')
            ->call('novaConversa')
            ->assertSet('mensagens', []);
    }
}
