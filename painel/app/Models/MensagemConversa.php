<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

/** Pergunta do usuário ou resposta do agente (texto, gráfico, fontes e avisos), gravada como veio. */
#[Fillable(['papel', 'texto', 'grafico', 'fonte', 'avisos'])]
class MensagemConversa extends Model
{
    protected $table = 'mensagens_conversa';

    /** Quem salva uma mensagem "mexe" na conversa: ela sobe para a primeira aba. */
    protected $touches = ['conversa'];

    protected function casts(): array
    {
        return [
            'grafico' => 'array',
            'fonte' => 'array',
            'avisos' => 'array',
        ];
    }

    public function conversa(): BelongsTo
    {
        return $this->belongsTo(Conversa::class);
    }

    /** Formato que a view do chat e o histórico usam. */
    public function paraChat(): array
    {
        return $this->papel === 'usuario'
            ? ['papel' => 'usuario', 'texto' => $this->texto]
            : ['papel' => $this->papel, 'texto' => $this->texto, 'grafico' => $this->grafico,
                'fonte' => $this->fonte ?? [], 'avisos' => $this->avisos ?? []];
    }
}
