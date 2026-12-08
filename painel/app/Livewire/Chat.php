<?php

namespace App\Livewire;

use App\Servicos\AgenteIndisponivel;
use App\Servicos\ClienteAgente;
use Livewire\Attributes\Layout;
use Livewire\Attributes\Locked;
use Livewire\Attributes\Title;
use Livewire\Component;

/**
 * Chat com o agente (RF01–RF04). A conversa fica no componente; "Nova conversa" limpa.
 * O gráfico que o agente devolve (spec JSON) fica guardado na mensagem para o painel desenhar.
 */
#[Layout('layouts.app')]
#[Title('Chat')]
class Chat extends Component
{
    public string $pergunta = '';

    /** @var list<array{papel: string, texto: string, grafico?: ?array, fonte?: array, avisos?: array}> */
    #[Locked]
    public array $mensagens = [];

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

        $this->mensagens[] = ['papel' => 'usuario', 'texto' => $pergunta];
        $this->reset('pergunta');

        try {
            $resposta = $agente->perguntar((string) auth()->user()->email, $pergunta, $historico);
            $this->mensagens[] = ['papel' => 'assistente', ...$resposta];
        } catch (AgenteIndisponivel $e) {
            $this->mensagens[] = ['papel' => 'erro', 'texto' => $e->getMessage()];
        }
    }

    public function novaConversa(): void
    {
        $this->reset('mensagens', 'pergunta');
    }

    public function render()
    {
        return view('livewire.chat');
    }
}
