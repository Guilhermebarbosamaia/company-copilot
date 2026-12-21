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
        [x-cloak] { display:none !important; }
        main:has(.tela-chat) { max-width:none; padding:0; }
        .tela-chat { display:grid; grid-template-columns:17rem minmax(0, 1fr); min-height:calc(100vh - 3.6rem); }
        .tela-chat > .chat { width:100%; max-width:860px; margin:0 auto; padding:1.5rem; }
        .lateral { position:sticky; top:0; align-self:start; min-width:0; height:calc(100vh - 3.6rem); display:flex; flex-direction:column; gap:.25rem; padding:.75rem .5rem; background:#eef0f3; border-right:1px solid var(--borda); }
        .lateral button { font:inherit; background:transparent; color:var(--texto); border-radius:8px; }
        .lateral .nova { display:flex; align-items:center; gap:.75rem; width:100%; padding:.55rem .75rem; text-align:left; font-size:.95rem; }
        .lateral .nova .icone { font-size:1.35rem; line-height:1; width:1.25rem; text-align:center; font-weight:300; }
        .lateral .nova:hover { background:#e2e5ea; }
        .titulo-lista { margin:1.25rem .75rem .35rem; font-size:.8rem; font-weight:600; color:var(--suave); }
        /* minmax(0, 1fr): sem isso, um título longo alarga a coluna e empurra o "⋯" para fora da lateral. */
        .lista-conversas { list-style:none; margin:0; padding:0; overflow-y:auto; overflow-x:hidden; display:grid; grid-template-columns:minmax(0, 1fr); gap:1px; align-content:start; flex:1; }
        .item-conversa { position:relative; display:flex; align-items:center; min-width:0; border-radius:8px; }
        .item-conversa:hover, .item-conversa:focus-within { background:#e2e5ea; }
        .item-conversa.atual { background:#d9dde4; }
        .item-conversa .canal { font-size:.7rem; font-weight:600; color:#1d6b40; background:#e3f4ea; border-radius:4px; padding:.05rem .3rem; margin-right:.25rem; }
        .item-conversa .abrir { flex:1; min-width:0; text-align:left; padding:.55rem .75rem; font-size:.95rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
        .item-conversa .tres-pontos { flex:none; padding:.25rem .55rem; margin-right:.25rem; color:var(--suave); font-size:1.15rem; line-height:1; letter-spacing:.05em; opacity:0; }
        .item-conversa:hover .tres-pontos, .item-conversa:focus-within .tres-pontos, .item-conversa.atual .tres-pontos, .tres-pontos[aria-expanded=true] { opacity:1; }
        @media (hover: none) { .item-conversa .tres-pontos { opacity:1; } }
        .item-conversa .tres-pontos:hover { background:#c9ced7; color:var(--texto); }
        .menu-conversa { position:absolute; right:.25rem; top:100%; z-index:10; min-width:9rem; padding:.25rem; background:var(--cartao); border:1px solid var(--borda); border-radius:8px; box-shadow:0 6px 16px rgba(16,24,40,.12); }
        .menu-conversa .excluir { width:100%; text-align:left; padding:.45rem .6rem; color:var(--erro); font-size:.9rem; }
        .menu-conversa .excluir:hover { background:#fef3f2; }
        .sem-conversas { color:var(--suave); font-size:.85rem; padding:.45rem .75rem; }
        @media (max-width: 760px) {
            .tela-chat { grid-template-columns:minmax(0, 1fr); min-height:0; }
            .lateral { position:static; height:auto; border-right:0; border-bottom:1px solid var(--borda); }
            .lista-conversas { max-height:12rem; }
        }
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
        .grafico { margin:.75rem 0 0; } .area-grafico { position:relative; width:100%; }
        .dados-grafico { color:var(--suave); font-size:.85rem; margin-top:.25rem; }
        .dados-grafico table { margin-top:.5rem; font-size:.85rem; } .dados-grafico th, .dados-grafico td { padding:.3rem .6rem; }
        .num { text-align:right; font-variant-numeric:tabular-nums; }
        .mensagem.assistente:has(.grafico) { width:85%; }
        .filtros { display:flex; gap:.75rem; align-items:end; flex-wrap:wrap; }
        .indicadores { display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:.75rem; margin:1rem 0; }
        .indicador { background:var(--cartao); border:1px solid var(--borda); border-radius:10px; padding:1rem; display:grid; gap:.15rem; }
        .indicador span { color:var(--suave); font-size:.9rem; } .indicador strong { font-size:1.5rem; font-variant-numeric:tabular-nums; }
        .indicador small { color:var(--suave); font-size:.85rem; } .indicador small.ok { color:var(--ok); } .indicador small.erro { color:var(--erro); }
        .abas { display:flex; gap:.25rem; } .abas .aba { background:transparent; color:var(--suave); border:1px solid transparent; font-size:1.1rem; font-weight:600; padding:.35rem .8rem; }
        .abas .aba.atual { color:var(--cor); border-color:var(--borda); background:var(--cartao); }
        td.num, th.num { white-space:nowrap; } .tabela-estoque td.alerta { color:var(--erro); font-weight:600; }
        .lado-a-lado { display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:1rem; }
    </style>
    @livewireStyles
</head>
<body>
    @auth
        <header>
            <span class="marca">Company Copilot</span>
            <a href="{{ route('dashboard') }}" @class(['atual' => request()->routeIs('dashboard')])>Dashboard</a>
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
    <script src="{{ asset('vendor/chartjs/chart.umd.min.js') }}"></script>
    <script>
        // Desenha a config montada por App\Servicos\GraficoChartJs (a partir da spec do agente).
        document.addEventListener('alpine:init', () => {
            const texto = '#5d6675', grade = '#eceef2';
            const numero = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 2 });
            const moeda = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
            const moedaEixo = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
            Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;

            Alpine.data('graficoChat', (g) => ({
                grafico: null,
                init() {
                    const fmt = (v) => v === null || v === undefined ? '—' : (g.formato === 'moeda' ? moeda : numero).format(v);
                    const barras = g.tipo === 'bar';
                    const eixoValor = g.horizontal ? 'x' : 'y';
                    const eixoRotulo = g.horizontal ? 'y' : 'x';
                    const escalas = {
                        [eixoRotulo]: { grid: { display: false }, ticks: { color: texto, autoSkip: true, maxRotation: 0 },
                                        title: { display: true, text: g.eixos.x, color: texto } },
                        [eixoValor]: { beginAtZero: true, grid: { color: grade }, border: { display: false },
                                       ticks: { color: texto, callback: (v) => (g.formato === 'moeda' ? moedaEixo : numero).format(v) },
                                       title: { display: true, text: g.eixos.y, color: texto } },
                    };
                    this.grafico = new Chart(this.$el.querySelector('canvas'), {
                        type: g.tipo,
                        data: {
                            labels: g.rotulos,
                            datasets: g.series.map((s) => ({
                                label: s.nome, data: s.valores,
                                backgroundColor: s.cor, borderColor: s.cor,
                                ...(barras
                                    ? { borderRadius: 4, borderSkipped: 'start', borderWidth: 0, maxBarThickness: 28,
                                        barPercentage: g.series.length > 1 ? 0.85 : 0.9 }
                                    : { borderWidth: 2, pointRadius: 4, pointHoverRadius: 6, tension: 0, spanGaps: false }),
                            })),
                        },
                        options: {
                            indexAxis: g.horizontal ? 'y' : 'x',
                            maintainAspectRatio: false,
                            animation: false,
                            interaction: { mode: 'index', intersect: false },
                            scales: escalas,
                            plugins: {
                                legend: { display: g.series.length > 1, position: 'top', align: 'start',
                                          labels: { color: texto, boxWidth: 12, boxHeight: 12 } },
                                tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${fmt(c.raw)}` } },
                            },
                        },
                    });
                },
                destroy() { this.grafico?.destroy(); },
            }));
        });
    </script>
    @livewireScripts
</body>
</html>
