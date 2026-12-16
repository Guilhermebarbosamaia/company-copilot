<?php

namespace App\Livewire;

use App\Models\Conversa;
use App\Servicos\AgenteIndisponivel;
use App\Servicos\ClienteAgente;
use Illuminate\Support\Collection;
use Livewire\Attributes\Computed;
use Livewire\Attributes\Layout;
use Livewire\Attributes\Locked;
use Livewire\Attributes\Title;
use Livewire\Component;

/**
 * Chat com o agente (RF01–RF04). Cada conversa fica gravada (tabelas `conversas` e
 * `mensagens_conversa`) e aparece na lista lateral; cada usuário vê só as suas.
 * "Nova conversa" abre uma conversa em branco, que só é gravada na primeira pergunta.
 * Mensagens de erro do agente não são gravadas nem vão no histórico.
 * O gráfico que o agente devolve (spec JSON) fica guardado na mensagem para o painel desenhar.
 */
#[Layout('layouts.app')]
#[Title('Chat')]
class Chat extends Component
{
    public const MAX_LISTA = 50;

    public string $pergunta = '';

    #[Locked]
    public string $titulo = 'Nova conversa';

    #[Locked]
    public ?int $conversaId = null;

    /** @var list<array{papel: string, texto: string, grafico?: ?array, fonte?: array, avisos?: array}> */
    #[Locked]
    public array $mensagens = [];

    /** Aviso no topo do chat, ex.: link ou aba antiga de uma conversa que já foi excluída. */
    #[Locked]
    public string $aviso = '';

    public function mount(): void
    {
        if ($id = request()->integer('conversa')) {
            $this->abrir($id);
        }
    }

    /** Lista lateral: as conversas do usuário, a mais recente primeiro. */
    #[Computed]
    public function conversas(): Collection
    {
        return auth()->user()->conversas()
            ->latest('updated_at')->latest('id')
            ->limit(self::MAX_LISTA)
            ->get(['id', 'titulo', 'canal']);
    }

    public function enviar(ClienteAgente $agente): void
    {
        $this->validate(['pergunta' => 'required|string|max:2000'], [
            'pergunta.required' => 'Escreva uma pergunta.',
            'pergunta.max' => 'A pergunta pode ter até 2000 caracteres.',
        ]);

        $this->aviso = '';
        $pergunta = trim($this->pergunta);
        // Só perguntas e respostas de verdade vão como histórico; mensagens de erro ficam de fora.
        $historico = collect($this->mensagens)
            ->whereIn('papel', ['usuario', 'assistente'])
            ->map(fn ($m) => ['papel' => $m['papel'], 'texto' => $m['texto']])
            ->values()
            ->all();

        $conversa = $this->conversaAtual()
            ?? auth()->user()->conversas()->create(['titulo' => Conversa::tituloDe($pergunta)]);
        $this->conversaId = $conversa->id;
        $this->titulo = $conversa->titulo;

        $conversa->mensagens()->create(['papel' => 'usuario', 'texto' => $pergunta]);
        $this->mensagens[] = ['papel' => 'usuario', 'texto' => $pergunta];
        $this->reset('pergunta');

        try {
            $resposta = $agente->perguntar((string) auth()->user()->email, $pergunta, $historico);
            $conversa->mensagens()->create([
                'papel' => 'assistente',
                'texto' => $resposta['texto'],
                'grafico' => $resposta['grafico'] ?? null,
                'fonte' => $resposta['fonte'] ?? [],
                'avisos' => $resposta['avisos'] ?? [],
            ]);
            $this->mensagens[] = ['papel' => 'assistente', ...$resposta];
        } catch (AgenteIndisponivel $e) {
            $this->mensagens[] = ['papel' => 'erro', 'texto' => $e->getMessage()];
        }

        unset($this->conversas);
    }

    /**
     * Conversa que não existe (excluída, ou de outro usuário) não dá erro: abre uma conversa
     * nova com aviso. A mesma resposta nos dois casos, para não revelar conversas alheias.
     */
    public function abrir(int $id): void
    {
        $conversa = auth()->user()->conversas()->with('mensagens')->find($id);
        if (! $conversa) {
            $this->novaConversa();
            $this->aviso = 'Essa conversa não existe mais. Ela pode ter sido excluída.';
            unset($this->conversas);

            return;
        }

        $this->aviso = '';
        $this->conversaId = $conversa->id;
        $this->titulo = $conversa->titulo;
        $this->mensagens = $conversa->mensagens->map->paraChat()->all();
        $this->reset('pergunta');
        $this->resetErrorBag();
    }

    public function novaConversa(): void
    {
        $this->reset('conversaId', 'titulo', 'mensagens', 'pergunta', 'aviso');
        $this->resetErrorBag();
    }

    public function apagar(int $id): void
    {
        // Já excluída (ex.: em outra aba) ou de outro usuário: nada a apagar, só atualiza a lista.
        auth()->user()->conversas()->find($id)?->delete();

        if ($this->conversaId === $id) {
            $this->novaConversa();
        }
        unset($this->conversas);
    }

    public function render()
    {
        return view('livewire.chat');
    }

    private function conversaAtual(): ?Conversa
    {
        return $this->conversaId ? auth()->user()->conversas()->find($this->conversaId) : null;
    }
}
