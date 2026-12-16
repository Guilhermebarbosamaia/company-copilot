<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/**
 * WhatsApp (tabelas do painel, não de negócio):
 * - users.whatsapp: telefone cadastrado pelo dono, só dígitos com DDI (5511987654321);
 * - conversas.canal: de onde veio a conversa (painel | whatsapp);
 * - whatsapp_recebidas: ids das mensagens já recebidas, porque a Meta reenvia o webhook.
 */
return new class extends Migration
{
    public function up(): void
    {
        Schema::table('users', function (Blueprint $table) {
            $table->string('whatsapp', 20)->nullable()->unique();
        });

        Schema::table('conversas', function (Blueprint $table) {
            $table->string('canal', 20)->default('painel');
        });

        Schema::create('whatsapp_recebidas', function (Blueprint $table) {
            $table->id();
            $table->string('mensagem_id', 191)->unique();
            $table->timestamp('created_at')->nullable();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('whatsapp_recebidas');
        Schema::table('conversas', fn (Blueprint $table) => $table->dropColumn('canal'));
        Schema::table('users', function (Blueprint $table) {
            $table->dropUnique(['whatsapp']);
            $table->dropColumn('whatsapp');
        });
    }
};
