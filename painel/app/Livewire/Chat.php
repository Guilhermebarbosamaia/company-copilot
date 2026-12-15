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
 * `mensagens_conversa`) e aparece na lista lateral, com busca; cada usuário vê só as suas.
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

    /** Filtra a lista lateral pelo título ou pelo texto das mensagens. */
    public string $busca = '';

    #[Locked]
    public string $titulo = 'Nova conversa';

    #[Locked]
    public ?int $conversaId = null;

    /** @var list<array{papel: string, texto: string, grafico?: ?array, fonte?: array, avisos?: array}> */
    #[Locked]
    public array $mensagens = [];

    public function mount(): void
    {
        if ($id = request()->integer('conversa')) {
            $this->abrir($id);
        }
    }

    /** Lista lateral: as conversas do usuário, a mais recente primeiro, filtradas pela busca. */
    #[Computed]
    public function conversas(): Collection
    {
        $termo = mb_strtolower(mb_substr(trim($this->busca), 0, 100));

        return auth()->user()->conversas()
            ->when($termo !== '', function ($q) use ($termo) {
                $like = '%'.$termo.'%'; // % e _ digitados viram curinga: inofensivo numa busca
                $q->where(fn ($q) => $q->whereRaw('lower(titulo) like ?', [$like])
                    ->orWhereHas('mensagens', fn ($m) => $m->whereRaw('lower(texto) like ?', [$like])));
            })
            ->latest('updated_at')->latest('id')
            ->limit(self::MAX_LISTA)
            ->get(['id', 'titulo']);
    }

    public function enviar(ClienteAgente $agente): void
    {
        $this->validate(['pergunta' => 'required|string|max:2000'], [
            'pergunta.required' => 'Escreva uma pergunta.',
            'pergunta.max' => 'A pergunta pode ter até 2000 caracteres.',
        ]);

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

    public function abrir(int $id): void
    {
        $conversa = auth()->user()->conversas()->with('mensagens')->findOrFail($id);

        $this->conversaId = $conversa->id;
        $this->titulo = $conversa->titulo;
        $this->mensagens = $conversa->mensagens->map->paraChat()->all();
        $this->reset('pergunta');
        $this->resetErrorBag();
    }

    public function novaConversa(): void
    {
        $this->reset('conversaId', 'titulo', 'mensagens', 'pergunta');
        $this->resetErrorBag();
    }

    public function apagar(int $id): void
    {
        auth()->user()->conversas()->findOrFail($id)->delete();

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
