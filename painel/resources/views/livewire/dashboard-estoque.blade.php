@php
    $qtd = fn (float $v) => number_format($v, fmod($v, 1) ? 3 : 0, ',', '.');
@endphp
<div class="dashboard">
    <div class="topo-chat">
        @include('livewire.partials.abas-dashboard')
        <div class="filtros">
            <label>Parado há
                <select wire:model.live="parado">
                    @foreach ($opcoesParado as $dias)
                        <option value="{{ $dias }}">{{ $dias }} dias</option>
                    @endforeach
                </select>
            </label>
        </div>
    </div>

    @if ($erro)
        <p class="mensagem erro">{{ $erro }}</p>
    @elseif ($dados)
        <p class="nota">Posição atual do estoque{{ $dados['atualizado_em'] ? ' · atualizado em '.$dados['atualizado_em'] : '' }}</p>

        <div class="indicadores">
            <div class="indicador">
                <span>Produtos ativos</span>
                <strong>{{ $dados['ativos'] }}</strong>
                <small>com estoque cadastrado</small>
            </div>
            <div class="indicador">
                <span>Zerados</span>
                <strong>{{ $dados['zerados'] }}</strong>
                <small @class(['erro' => $dados['zerados'] > 0])>{{ $dados['zerados'] ? 'sem nada para vender' : 'nenhum produto zerado' }}</small>
            </div>
            <div class="indicador">
                <span>Abaixo do mínimo</span>
                <strong>{{ count($dados['abaixo']) }}</strong>
                <small>quantidade ≤ estoque mínimo</small>
            </div>
            <div class="indicador">
                <span>Parados</span>
                <strong>{{ count($dados['parados']) }}</strong>
                <small>sem venda há {{ $dados['dias_parado'] }} dias ou mais</small>
            </div>
        </div>

        @if ($dados['sem_minimo'])
            <p class="nota aviso">{{ $dados['sem_minimo'] }} {{ $dados['sem_minimo'] === 1 ? 'produto ativo não tem' : 'produtos ativos não têm' }} estoque mínimo cadastrado e não {{ $dados['sem_minimo'] === 1 ? 'foi avaliado' : 'foram avaliados' }} em "abaixo do mínimo".</p>
        @endif

        <section>
            <h2>Para repor</h2>
            @if (! $dados['abaixo'])
                <p class="vazio">Nenhum produto ativo está abaixo do estoque mínimo.</p>
            @else
                @if ($grafico)
                    <div wire:key="repor-{{ md5(json_encode($dados['abaixo'])) }}"><x-grafico :g="$grafico" /></div>
                @endif
                <table class="tabela-estoque">
                    <thead>
                        <tr><th>Produto</th><th>Categoria</th><th class="num">Atual</th><th class="num">Mínimo</th><th class="num">Falta</th></tr>
                    </thead>
                    <tbody>
                        @foreach ($dados['abaixo'] as $p)
                            <tr>
                                <td>{{ $p['nome'] }}</td>
                                <td>{{ $p['categoria'] ?? '—' }}</td>
                                <td @class(['num', 'alerta' => $p['atual'] <= 0])>{{ $p['atual'] <= 0 ? 'zerado' : $qtd($p['atual']) }}</td>
                                <td class="num">{{ $qtd($p['minimo']) }}</td>
                                <td class="num">{{ $qtd($p['falta']) }}</td>
                            </tr>
                        @endforeach
                    </tbody>
                </table>
            @endif
        </section>

        <section>
            <h2>Parados há {{ $dados['dias_parado'] }} dias ou mais</h2>
            @if (! $dados['parados'])
                <p class="vazio">Todo produto com estoque vendeu nos últimos {{ $dados['dias_parado'] }} dias.</p>
            @else
                <table class="tabela-estoque">
                    <thead>
                        <tr><th>Produto</th><th>Categoria</th><th class="num">Em estoque</th><th>Última venda</th><th class="num">Dias parado</th></tr>
                    </thead>
                    <tbody>
                        @foreach ($dados['parados'] as $p)
                            <tr>
                                <td>{{ $p['nome'] }}</td>
                                <td>{{ $p['categoria'] ?? '—' }}</td>
                                <td class="num">{{ $qtd($p['atual']) }}</td>
                                <td>{{ $p['ultima_venda'] ?? 'nunca vendeu' }}</td>
                                <td class="num">{{ $p['dias'] ?? '—' }}</td>
                            </tr>
                        @endforeach
                    </tbody>
                </table>
            @endif
        </section>

        <p class="nota">Fonte: tabelas estoque, produtos, vendas e itens_venda. Só produtos ativos; "parado" considera só vendas concluídas.</p>
    @endif
</div>
