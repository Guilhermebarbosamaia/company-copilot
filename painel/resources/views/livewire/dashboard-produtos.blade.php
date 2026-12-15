@php
    $moeda = fn (?float $v) => $v === null ? '—' : 'R$ '.number_format($v, 2, ',', '.');
    $qtd = fn (float $v) => number_format($v, fmod($v, 1) ? 3 : 0, ',', '.');
    $pct = fn (?float $v) => $v === null ? '—' : number_format($v, 1, ',', '.').'%';
@endphp
<div class="dashboard">
    <div class="topo-chat">
        @include('livewire.partials.abas-dashboard')
        @include('livewire.partials.filtro-periodo')
    </div>
    @error('inicio') <p class="erro">{{ $message }}</p> @enderror
    @error('fim') <p class="erro">{{ $message }}</p> @enderror

    @if ($erro)
        <p class="mensagem erro">{{ $erro }}</p>
    @elseif ($dados)
        <p class="nota">{{ $dados['periodo'] }} · comparado a {{ $dados['periodo_anterior'] }}</p>

        <div class="indicadores">
            <div class="indicador">
                <span>Produtos vendidos</span>
                <strong>{{ $dados['produtos_vendidos'] }}</strong>
                <small>produtos diferentes no período</small>
            </div>
            <div class="indicador">
                <span>Itens vendidos</span>
                <strong>{{ $qtd($dados['itens']) }}</strong>
                <small>{{ $moeda($dados['faturamento']) }} em itens</small>
            </div>
            <div class="indicador">
                <span>Margem bruta</span>
                <strong>{{ $moeda($dados['margem']) }}</strong>
                <small>{{ $dados['margem'] === null ? 'sem custo cadastrado nos produtos vendidos' : $pct($dados['margem_percentual']).' do faturamento com custo' }}</small>
            </div>
        </div>

        @if ($dados['sem_custo'] && $dados['margem'] !== null)
            <p class="nota aviso">{{ $dados['sem_custo'] }} {{ $dados['sem_custo'] === 1 ? 'produto vendido não tem' : 'produtos vendidos não têm' }} custo cadastrado ({{ $moeda($dados['faturamento_sem_custo']) }} em itens) e {{ $dados['sem_custo'] === 1 ? 'ficou' : 'ficaram' }} fora da margem.</p>
        @endif

        <section>
            <h2>Mais vendidos</h2>
            @if (! $dados['mais_vendidos'])
                <p class="vazio">Nenhuma venda concluída neste período.</p>
            @else
                @if ($grafico)
                    <div wire:key="mais-{{ $chave }}"><x-grafico :g="$grafico" /></div>
                @endif
                <table class="tabela-produtos">
                    <thead>
                        <tr><th class="num">#</th><th>Produto</th><th>Categoria</th><th class="num">Qtd.</th><th class="num">Período anterior</th><th class="num">Faturamento</th><th class="num">Margem</th></tr>
                    </thead>
                    <tbody>
                        @foreach ($dados['mais_vendidos'] as $p)
                            <tr>
                                <td class="num">{{ $p['posicao'] }}</td>
                                <td>{{ $p['nome'] }}</td>
                                <td>{{ $p['categoria'] ?? '—' }}</td>
                                <td class="num">{{ $qtd($p['quantidade']) }}</td>
                                <td class="num">{{ $qtd($p['quantidade_anterior']) }}</td>
                                <td class="num">{{ $moeda($p['faturamento']) }}</td>
                                <td class="num">{{ $p['margem'] === null ? 'sem custo' : $moeda($p['margem']).' ('.$pct($p['margem_percentual']).')' }}</td>
                            </tr>
                        @endforeach
                    </tbody>
                </table>
            @endif
        </section>

        <section>
            <h2>Menos vendidos</h2>
            @if (! $dados['menos_vendidos'])
                <p class="vazio">Nenhum produto ativo cadastrado.</p>
            @else
                <table class="tabela-produtos">
                    <thead>
                        <tr><th>Produto</th><th>Categoria</th><th class="num">Qtd.</th><th class="num">Faturamento</th></tr>
                    </thead>
                    <tbody>
                        @foreach ($dados['menos_vendidos'] as $p)
                            <tr>
                                <td>{{ $p['nome'] }}</td>
                                <td>{{ $p['categoria'] ?? '—' }}</td>
                                <td class="num">{{ $p['quantidade'] > 0 ? $qtd($p['quantidade']) : 'não vendeu' }}</td>
                                <td class="num">{{ $moeda($p['faturamento']) }}</td>
                            </tr>
                        @endforeach
                    </tbody>
                </table>
            @endif
        </section>

        <p class="nota">Fonte: tabelas itens_venda, vendas e produtos, só vendas concluídas. Valor do item = quantidade × preço − desconto + acréscimo; margem = valor − quantidade × custo, só para produtos com custo cadastrado. "Menos vendidos" considera só produtos ativos.</p>
    @endif
</div>
