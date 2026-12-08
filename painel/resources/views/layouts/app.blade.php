<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ $title ?? 'Painel' }} · Company Copilot</title>
    <style>
        :root { --fundo:#f6f7f9; --cartao:#fff; --texto:#1d2330; --suave:#5d6675; --borda:#dde1e7; --cor:#2457c5; --erro:#b42318; --ok:#067647; }
        * { box-sizing: border-box; }
        body { margin:0; font:15px/1.5 system-ui, sans-serif; background:var(--fundo); color:var(--texto); }
        header { display:flex; gap:1.5rem; align-items:center; padding:.75rem 1.5rem; background:var(--cartao); border-bottom:1px solid var(--borda); }
        header .marca { font-weight:600; margin-right:auto; }
        header a { color:var(--suave); text-decoration:none; }
        header a.atual { color:var(--cor); font-weight:600; }
        header form { margin:0; }
        main { max-width:860px; margin:0 auto; padding:1.5rem; }
        h1 { font-size:1.4rem; margin:0 0 1rem; } h2 { font-size:1.1rem; margin:2rem 0 .75rem; }
        .cartao { background:var(--cartao); border:1px solid var(--borda); border-radius:10px; padding:1.25rem; display:grid; gap:.75rem; }
        .estreito { max-width:380px; margin:4rem auto; }
        label { display:grid; gap:.25rem; color:var(--suave); font-size:.9rem; }
        label.linha { display:flex; align-items:center; gap:.5rem; }
        input, select, textarea { font:inherit; padding:.5rem .6rem; border:1px solid var(--borda); border-radius:6px; background:#fff; color:var(--texto); }
        button { font:inherit; padding:.5rem 1rem; border:0; border-radius:6px; background:var(--cor); color:#fff; cursor:pointer; }
        button.secundario { background:transparent; color:var(--suave); border:1px solid var(--borda); }
        button:disabled { opacity:.6; cursor:wait; }
        .erro { color:var(--erro); margin:0; font-size:.9rem; } .ok { color:var(--ok); }
        table { width:100%; border-collapse:collapse; background:var(--cartao); border:1px solid var(--borda); border-radius:10px; }
        th, td { text-align:left; padding:.5rem .75rem; border-bottom:1px solid var(--borda); }
        .topo-chat { display:flex; justify-content:space-between; align-items:center; }
        .mensagens { display:grid; gap:.75rem; margin-bottom:1rem; }
        .mensagem { padding:.75rem 1rem; border-radius:10px; max-width:85%; }
        .mensagem.usuario { background:var(--cor); color:#fff; justify-self:end; white-space:pre-wrap; }
        .mensagem.assistente { background:var(--cartao); border:1px solid var(--borda); }
        .mensagem.erro { background:#fef3f2; color:var(--erro); border:1px solid #fecdca; }
        .mensagem .texto > :first-child { margin-top:0; } .mensagem .texto > :last-child { margin-bottom:0; }
        .nota { color:var(--suave); font-size:.85rem; margin:.5rem 0 0; } .nota.aviso { color:#b54708; }
        .fonte { color:var(--suave); font-size:.85rem; margin-top:.5rem; } .fonte ul { margin:.25rem 0 0; padding-left:1.25rem; }
        .vazio { color:var(--suave); }
        .entrada { display:flex; gap:.5rem; } .entrada textarea { flex:1; resize:vertical; }
    </style>
    @livewireStyles
</head>
<body>
    @auth
        <header>
            <span class="marca">Company Copilot</span>
            <a href="{{ route('chat') }}" @class(['atual' => request()->routeIs('chat')])>Chat</a>
            @can('gerenciar-usuarios')
                <a href="{{ route('usuarios') }}" @class(['atual' => request()->routeIs('usuarios')])>Usuários</a>
            @endcan
            <span>{{ auth()->user()->name }}</span>
            <form method="POST" action="{{ route('logout') }}">
                @csrf
                <button type="submit" class="secundario">Sair</button>
            </form>
        </header>
    @endauth
    <main>{{ $slot }}</main>
    @livewireScripts
</body>
</html>
