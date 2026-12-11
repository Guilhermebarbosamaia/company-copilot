@php
    $moeda = fn (?float $v) => $v === null ? '—' : 'R$ '.number_format($v, 2, ',', '.');
    $inteiro = fn (int $v) => number_format($v, 0, ',', '.');
@endphp
<div class="dashboard">
    <div class="topo-chat">
        @include('livewire.partials.abas-dashboard')
        <div class="filtros">
            <label>Período
                <select wire:model.live="periodo">
                    @foreach ($opcoes as $valor => $rotulo)
                        <option value="{{ $valor }}">{{ $rotulo }}</option>
                    @endforeach
                </select>
            </label>
            @if ($periodo === 'intervalo')
                <label>De <input type="date" wire:model.live="inicio"></label>
                <label>Até <input type="date" wire:model.live="fim"></label>
            @endif
        </div>
    </div>
    @error('inicio') <p class="erro">{{ $message }}</p> @enderror
    @error('fim') <p class="erro">{{ $message }}</p> @enderror

    @if ($erro)
        <p class="mensagem erro">{{ $erro }}</p>
    @elseif ($dados)
        <p class="nota">{{ $dados['periodo'] }} · comparado a {{ $dados['periodo_anterior'] }}</p>

        <div class="indicadores">
            <div class="indicador">
                <span>Faturamento</span>
                <strong>{{ $moeda($dados['faturamento']) }}</strong>
                @if ($dados['variacao_percentual'] === null)
                    <small>sem faturamento no período anterior</small>
                @else
                    @php($v = $dados['variacao_percentual'])
                    <small @class(['ok' => $v > 0, 'erro' => $v < 0])>
                        {{ $v > 0 ? '▲ +' : ($v < 0 ? '▼ ' : '') }}{{ number_format($v, 1, ',', '.') }}% vs. {{ $moeda($dados['faturamento_anterior']) }}
                    </small>
                @endif
            </div>
            <div class="indicador">
                <span>Vendas</span>
                <strong>{{ $inteiro($dados['vendas']) }}</strong>
                <small>{{ $inteiro($dados['vendas_anterior']) }} no período anterior</small>
            </div>
            <div class="indicador">
                <span>Ticket médio</span>
                <strong>{{ $moeda($dados['ticket_medio']) }}</strong>
                <small>faturamento ÷ vendas</small>
            </div>
        </div>

        @if (! $dados['vendas'])
            <p class="vazio">Nenhuma venda concluída neste período.</p>
        @else
            <section>
                <h2>Faturamento por dia</h2>
                <div wire:key="dia-{{ $chave }}"><x-grafico :g="$graficos['dia']" /></div>
            </section>
            <div class="lado-a-lado">
                <section>
                    <h2>Por canal</h2>
                    <div wire:key="canal-{{ $chave }}"><x-grafico :g="$graficos['canal']" /></div>
                </section>
                <section>
                    <h2>Por vendedor</h2>
                    <div wire:key="vendedor-{{ $chave }}"><x-grafico :g="$graficos['vendedor']" /></div>
                </section>
            </div>
        @endif

        <p class="nota">Fonte: tabela vendas, só vendas concluídas (canceladas e pendentes ficam de fora).</p>
    @endif
</div>
