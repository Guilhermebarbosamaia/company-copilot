<?php

return [

    /*
    |--------------------------------------------------------------------------
    | Third Party Services
    |--------------------------------------------------------------------------
    |
    | This file is for storing the credentials for third party services such
    | as Resend, Postmark, AWS, and more. This file provides the de facto
    | location for this type of information, allowing packages to have
    | a conventional file to locate the various service credentials.
    |
    */

    'postmark' => [
        'key' => env('POSTMARK_API_KEY'),
    ],

    'resend' => [
        'key' => env('RESEND_API_KEY'),
    ],

    'ses' => [
        'key' => env('AWS_ACCESS_KEY_ID'),
        'secret' => env('AWS_SECRET_ACCESS_KEY'),
        'region' => env('AWS_DEFAULT_REGION', 'us-east-1'),
    ],

    'slack' => [
        'notifications' => [
            'bot_user_oauth_token' => env('SLACK_BOT_USER_OAUTH_TOKEN'),
            'channel' => env('SLACK_BOT_USER_DEFAULT_CHANNEL'),
        ],
    ],

    // Agente de IA (rede interna). Só ele chama a API do Claude; o painel fala com ele por POST /chat.
    'agente' => [
        'url' => env('AGENTE_URL', 'http://agente:8001'),
        'token' => env('AGENTE_TOKEN'),
        'timeout' => (int) env('AGENTE_TIMEOUT', 120),
    ],

    // WhatsApp Cloud API (Meta): um número por cliente. O webhook é POST /whatsapp/webhook.
    'whatsapp' => [
        'token' => env('WHATSAPP_TOKEN'),                    // token de acesso do app (usuário do sistema)
        'numero_id' => env('WHATSAPP_NUMERO_ID'),            // phone_number_id do número deste cliente
        'segredo_app' => env('WHATSAPP_SEGREDO_APP'),        // app secret: confere a assinatura do webhook
        'token_verificacao' => env('WHATSAPP_TOKEN_VERIFICACAO'), // o mesmo digitado no painel da Meta
        'versao' => env('WHATSAPP_VERSAO_API', 'v23.0'),
        'url' => env('WHATSAPP_URL_API', 'https://graph.facebook.com'),
    ],

];
