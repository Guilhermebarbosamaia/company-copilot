<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/** Conversas do chat (tabelas do painel, não de negócio): cada usuário vê só as suas. */
return new class extends Migration
{
    public function up(): void
    {
        Schema::create('conversas', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->constrained()->cascadeOnDelete();
            $table->string('titulo', 80);
            $table->timestamps();
            $table->index(['user_id', 'updated_at']);
        });

        Schema::create('mensagens_conversa', function (Blueprint $table) {
            $table->id();
            $table->foreignId('conversa_id')->constrained('conversas')->cascadeOnDelete();
            $table->string('papel', 20); // usuario | assistente
            $table->text('texto');
            $table->json('grafico')->nullable();
            $table->json('fonte')->nullable();
            $table->json('avisos')->nullable();
            $table->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('mensagens_conversa');
        Schema::dropIfExists('conversas');
    }
};
