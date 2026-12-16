<?php

use App\Http\Controllers\WebhookWhatsApp;
use App\Livewire\Chat;
use App\Livewire\Dashboard;
use App\Livewire\Login;
use App\Livewire\Usuarios;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Route;

Route::redirect('/', '/chat');

// Webhook da Meta (WhatsApp): público, mas o POST só aceita corpo assinado com o segredo do app.
Route::get('/whatsapp/webhook', [WebhookWhatsApp::class, 'verificar']);
Route::post('/whatsapp/webhook', [WebhookWhatsApp::class, 'receber'])->middleware('throttle:600,1');

Route::middleware('guest')->group(function () {
    Route::get('/login', Login::class)->name('login');
});

Route::middleware('auth')->group(function () {
    Route::get('/dashboard', Dashboard::class)->name('dashboard');
    Route::get('/chat', Chat::class)->name('chat');
    Route::get('/usuarios', Usuarios::class)->middleware('can:gerenciar-usuarios')->name('usuarios');

    Route::post('/logout', function (Request $request) {
        Auth::logout();
        $request->session()->invalidate();
        $request->session()->regenerateToken();

        return redirect()->route('login');
    })->name('logout');
});
