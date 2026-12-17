<?php

namespace Tests\Feature;

use App\Livewire\Chat;
use App\Models\Conversa;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Http;
use Livewire\Livewire;
use Tests\TestCase;

/** Conversas gravadas e lista lateral do chat. O agente é simulado com Http::fake. */
class ConversasTest extends TestCase
{
    use RefreshDatabase;

    private User $ana;

    protected function setUp(): void
    {
        parent::setUp();
        Http::preventStrayRequests();
        config(['services.agente.url' => 'http://agente:8001', 'services.agente.token' => 'token-de-teste']);
        $this->ana = User::factory()->create(['email' => 'ana@empresa.com']);
        $this->actingAs($this->ana);
    }

    private function resposta(string $texto = 'Vendeu R$ 300,00.', ?array $grafico = null): array
    {
        return ['texto' => $texto, 'grafico' => $grafico, 'fonte' => [['tabelas' => ['vendas'], 'periodo' => 'dezembro']],
            'avisos' => ['Sem custo cadastrado.'], 'ferramentas' => [], 'uso' => []];
    }

    private function conversaDe(User $dono, string $titulo, array $mensagens = []): Conversa
    {
        $c = $dono->conversas()->create(['titulo' => $titulo]);
        foreach ($mensagens as [$papel, $texto]) {
            $c->mensagens()->create(['papel' => $papel, 'texto' => $texto]);
        }

        return $c;
    }

    public function test_primeira_pergunta_cria_a_conversa_e_grava_pergunta_e_resposta(): void
    {
        $grafico = ['tipo' => 'barras', 'eixos' => ['x' => 'dia', 'y' => 'total'], 'dados' => [['rotulo' => '01/12', 'total' => 300]]];
        Http::fake(['agente:8001/chat' => Http::response($this->resposta(grafico: $grafico))]);

        $chat = Livewire::test(Chat::class)->set('pergunta', '  Quanto vendi em dezembro?  ')->call('enviar');

        $conversa = $this->ana->conversas()->sole();
        $this->assertSame('Quanto vendi em dezembro?', $conversa->titulo);
        $chat->assertSet('conversaId', $conversa->id);

        [$pergunta, $resposta] = $conversa->mensagens->all();
        $this->assertSame(['usuario', 'Quanto vendi em dezembro?'], [$pergunta->papel, $pergunta->texto]);
        $this->assertSame(['assistente', 'Vendeu R$ 300,00.'], [$resposta->papel, $resposta->texto]);
        $this->assertSame($grafico, $resposta->grafico);
        $this->assertSame(['Sem custo cadastrado.'], $resposta->avisos);
        $this->assertSame('vendas', $resposta->fonte[0]['tabelas'][0]);
    }

    public function test_perguntas_seguintes_ficam_na_mesma_conversa(): void
    {
        Http::fake(['agente:8001/chat' => Http::response($this->resposta())]);

        Livewire::test(Chat::class)
            ->set('pergunta', 'primeira')->call('enviar')
            ->set('pergunta', 'segunda')->call('enviar');

        $this->assertSame(1, Conversa::count());
        $this->assertSame(['primeira', 'Vendeu R$ 300,00.', 'segunda', 'Vendeu R$ 300,00.'],
            $this->ana->conversas()->sole()->mensagens->pluck('texto')->all());
    }

    public function test_titulo_longo_e_cortado(): void
    {
        Http::fake(['agente:8001/chat' => Http::response($this->resposta())]);

        Livewire::test(Chat::class)->set('pergunta', str_repeat('palavra ', 30))->call('enviar');

        $titulo = Conversa::sole()->titulo;
        $this->assertLessThanOrEqual(Conversa::TITULO_MAX + 1, mb_strlen($titulo));
        $this->assertStringEndsWith('…', $titulo);
    }

    public function test_conversas_aparecem_na_lateral_da_mais_recente_para_a_mais_antiga(): void
    {
        $antiga = $this->conversaDe($this->ana, 'Estoque baixo');
        $antiga->forceFill(['updated_at' => now()->subDay()])->saveQuietly();
        $this->conversaDe($this->ana, 'Vendas de dezembro');

        Livewire::test(Chat::class)
            ->assertSeeHtml('<aside class="lateral" aria-label="Conversas">')
            ->assertSeeInOrder(['Nova conversa', 'Conversas', 'Vendas de dezembro', 'Estoque baixo'])
            ->assertDontSeeHtml('type="search"');
    }

    public function test_excluir_fica_dentro_do_menu_de_tres_pontos_e_pede_confirmacao(): void
    {
        $this->conversaDe($this->ana, 'Vendas');

        Livewire::test(Chat::class)
            ->assertSeeHtml('aria-label="Opções da conversa “Vendas”"')
            ->assertSeeHtml('aria-haspopup="menu"')
            ->assertSeeHtml('role="menu" x-show="menu" x-cloak')
            ->assertSeeInOrder(['⋯', 'role="menuitem"', 'wire:confirm="Excluir esta conversa?', 'Excluir</button>'], false)
            ->assertDontSeeHtml('class="fechar"');
    }

    public function test_titulo_da_conversa_aberta_vira_o_cabecalho(): void
    {
        $c = $this->conversaDe($this->ana, 'Vendas por canal');

        Livewire::test(Chat::class)
            ->assertSeeHtml('<h1>Nova conversa</h1>')
            ->call('abrir', $c->id)->assertSeeHtml('<h1>Vendas por canal</h1>')
            ->call('novaConversa')->assertSeeHtml('<h1>Nova conversa</h1>');
    }

    public function test_abrir_uma_aba_mostra_a_conversa_gravada_com_grafico(): void
    {
        $c = $this->conversaDe($this->ana, 'Faturamento', [['usuario', 'Quanto vendi?']]);
        $c->mensagens()->create(['papel' => 'assistente', 'texto' => 'Foram **R$ 300,00**.',
            'grafico' => ['tipo' => 'barras', 'eixos' => ['x' => 'produto', 'y' => 'quantidade'],
                'dados' => [['rotulo' => 'Café', 'quantidade' => 42]]],
            'fonte' => [['tabelas' => ['vendas']]], 'avisos' => []]);

        Livewire::test(Chat::class)
            ->call('abrir', $c->id)
            ->assertSet('conversaId', $c->id)
            ->assertSee('Quanto vendi?')
            ->assertSeeHtml('<strong>R$ 300,00</strong>')
            ->assertSeeHtml('<canvas role="img"')
            ->assertSeeHtml('aria-current="true"');
    }

    public function test_link_com_conversa_abre_a_aba(): void
    {
        $c = $this->conversaDe($this->ana, 'Estoque', [['usuario', 'O que está zerado?'], ['assistente', 'Nada zerado.']]);

        $this->get('/chat?conversa='.$c->id)->assertOk()->assertSee('Nada zerado.');
    }

    public function test_conversa_reaberta_manda_o_historico_gravado_ao_agente(): void
    {
        $c = $this->conversaDe($this->ana, 'Vendas', [['usuario', 'Quanto vendi em novembro?'], ['assistente', 'R$ 200,00.']]);
        Http::fake(['agente:8001/chat' => Http::response($this->resposta())]);

        Livewire::test(Chat::class)->call('abrir', $c->id)->set('pergunta', 'e em dezembro?')->call('enviar');

        $this->assertSame([
            ['papel' => 'usuario', 'texto' => 'Quanto vendi em novembro?'],
            ['papel' => 'assistente', 'texto' => 'R$ 200,00.'],
        ], Http::recorded()[0][0]['historico']);
        $this->assertSame(4, $c->mensagens()->count());
        $this->assertSame(1, Conversa::count());
    }

    public function test_nova_conversa_so_e_gravada_na_primeira_pergunta(): void
    {
        $c = $this->conversaDe($this->ana, 'Antiga', [['usuario', 'oi']]);
        Http::fake(['agente:8001/chat' => Http::response($this->resposta())]);

        $chat = Livewire::test(Chat::class)->call('abrir', $c->id)->call('novaConversa')
            ->assertSet('conversaId', null)->assertSet('mensagens', []);
        $this->assertSame(1, Conversa::count());

        $chat->set('pergunta', 'outra coisa')->call('enviar');
        $this->assertSame(2, Conversa::count());
        $this->assertSame(1, $c->mensagens()->count());
    }

    public function test_erro_do_agente_nao_e_gravado(): void
    {
        Http::fake(['agente:8001/chat' => Http::response(['detail' => 'falha'], 502)]);

        Livewire::test(Chat::class)->set('pergunta', 'oi')->call('enviar')
            ->assertSee('O modelo de IA não respondeu agora');

        $this->assertSame([['usuario', 'oi']],
            Conversa::sole()->mensagens->map(fn ($m) => [$m->papel, $m->texto])->all());
    }

    public function test_apagar_remove_a_conversa_e_limpa_a_tela_se_era_a_aberta(): void
    {
        $c = $this->conversaDe($this->ana, 'Para apagar', [['usuario', 'oi']]);
        $fica = $this->conversaDe($this->ana, 'Fica');

        Livewire::test(Chat::class)->call('abrir', $c->id)->call('apagar', $c->id)
            ->assertSet('conversaId', null)->assertSet('mensagens', [])
            ->assertDontSee('Para apagar')->assertSee('Fica');

        $this->assertModelMissing($c);
        $this->assertDatabaseMissing('mensagens_conversa', ['conversa_id' => $c->id]);
        $this->assertModelExists($fica);
    }

    public function test_cada_usuario_ve_so_as_suas_conversas(): void
    {
        $bruno = User::factory()->create();
        $doBruno = $this->conversaDe($bruno, 'Segredo do Bruno', [['usuario', 'margem da loja 2']]);
        $this->conversaDe($this->ana, 'Da Ana');

        Livewire::test(Chat::class)->assertSee('Da Ana')->assertDontSee('Segredo do Bruno');
        // Conversa alheia recebe a mesma resposta que uma excluída: não revela nem o conteúdo nem que ela existe.
        $this->get('/chat?conversa='.$doBruno->id)->assertOk()
            ->assertSee('Essa conversa não existe mais')->assertDontSee('Segredo do Bruno')->assertDontSee('margem da loja 2');

        Livewire::test(Chat::class)->call('abrir', $doBruno->id)
            ->assertSet('conversaId', null)->assertSet('mensagens', [])->assertDontSee('margem da loja 2');
        Livewire::test(Chat::class)->call('apagar', $doBruno->id)->assertOk();
        $this->assertModelExists($doBruno);
        $this->assertSame(1, $doBruno->mensagens()->count());
    }

    public function test_link_de_conversa_excluida_abre_conversa_nova_com_aviso(): void
    {
        $c = $this->conversaDe($this->ana, 'Antiga', [['usuario', 'oi']]);
        $id = $c->id;
        $c->delete();

        $this->get('/chat?conversa='.$id)->assertOk()
            ->assertSee('Essa conversa não existe mais')->assertSeeHtml('<h1>Nova conversa</h1>');
    }

    public function test_aba_antiga_que_clica_em_conversa_excluida_recebe_aviso_e_lista_atualizada(): void
    {
        $c = $this->conversaDe($this->ana, 'Apagada em outra aba', [['usuario', 'oi']]);
        $fica = $this->conversaDe($this->ana, 'Fica');

        $chat = Livewire::test(Chat::class)->assertSee('Apagada em outra aba');
        $c->delete();

        $chat->call('abrir', $c->id)
            ->assertSet('conversaId', null)
            ->assertSee('Essa conversa não existe mais')
            ->assertDontSee('Apagada em outra aba')->assertSee('Fica');

        $chat->call('abrir', $fica->id)->assertDontSee('Essa conversa não existe mais');
    }

    public function test_excluir_conversa_ja_excluida_nao_da_erro(): void
    {
        $c = $this->conversaDe($this->ana, 'Duas vezes');
        $chat = Livewire::test(Chat::class)->call('abrir', $c->id);
        $c->delete();

        $chat->call('apagar', $c->id)->assertOk()->assertSet('conversaId', null)->assertDontSee('Duas vezes');
    }

    public function test_tres_pontos_ficam_visiveis_em_tela_de_toque(): void
    {
        $this->get('/chat')->assertSeeHtml('@media (hover: none) { .item-conversa .tres-pontos { opacity:1; } }');
    }

    /** Sem coluna travada, um título longo alarga a lista e empurra o "⋯" para fora da lateral. */
    public function test_titulo_longo_nao_empurra_os_tres_pontos_para_fora_da_lateral(): void
    {
        $this->get('/chat')
            ->assertSeeHtml('grid-template-columns:minmax(0, 1fr); gap:1px')
            ->assertSeeHtml('.tela-chat { grid-template-columns:minmax(0, 1fr); min-height:0; }')
            ->assertDontSeeHtml('.tela-chat { grid-template-columns:1fr;');
    }

    public function test_conversa_some_quando_o_usuario_e_apagado(): void
    {
        $c = $this->conversaDe($this->ana, 'Qualquer', [['usuario', 'oi']]);

        $this->ana->delete();

        $this->assertModelMissing($c);
        $this->assertDatabaseCount('mensagens_conversa', 0);
    }
}
