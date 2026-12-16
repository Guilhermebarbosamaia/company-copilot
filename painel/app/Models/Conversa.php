<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Database\Eloquent\Relations\HasMany;
use Illuminate\Support\Str;

/** Uma conversa de um usuário, no chat do painel ou no WhatsApp (`canal`). Aparece na lista lateral do chat. */
#[Fillable(['titulo', 'canal'])]
class Conversa extends Model
{
    public const TITULO_MAX = 60;

    public static function tituloDe(string $pergunta): string
    {
        return Str::limit(Str::squish($pergunta), self::TITULO_MAX, '…');
    }

    public function usuario(): BelongsTo
    {
        return $this->belongsTo(User::class, 'user_id');
    }

    public function mensagens(): HasMany
    {
        return $this->hasMany(MensagemConversa::class)->orderBy('id');
    }
}
