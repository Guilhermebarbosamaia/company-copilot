<div class="chat">
    <div class="topo-chat">
        <h1>Chat</h1>
        @if ($mensagens)
            <button class="secundario" wire:click="novaConversa">Nova conversa</button>
        @endif
    </div>

    <div class="mensagens">
        @forelse ($mensagens as $i => $m)
            <div class="mensagem {{ $m['papel'] }}" wire:key="msg-{{ $i }}">
                @if ($m['papel'] === 'assistente')
                    <div class="texto">{!! \Illuminate\Support\Str::markdown($m['texto'], ['html_input' => 'strip', 'allow_unsafe_links' => false]) !!}</div>

                    @if (! empty($m['grafico']))
                        @php($g = \App\Servicos\GraficoChartJs::configurar($m['grafico']))
                        @if ($g)
                            <figure class="grafico">
                                <div class="area-grafico" wire:ignore x-data="graficoChat(@js($g))"
                                     style="height: {{ $g['horizontal'] ? max(240, count($g['rotulos']) * 26 + 60) : 280 }}px">
                                    <canvas role="img" aria-label="Gráfico: {{ collect($g['series'])->pluck('nome')->join(', ') }} por {{ mb_strtolower($g['eixos']['x']) }}"></canvas>
                                </div>
                                <details class="dados-grafico">
                                    <summary>Ver dados</summary>
                                    <table>
                                        <thead>
                                            <tr>
                                                <th>{{ $g['eixos']['x'] }}</th>
                                                @foreach ($g['series'] as $serie) <th class="num">{{ $serie['nome'] }}</th> @endforeach
                                            </tr>
                                        </thead>
                                        <tbody>
                                            @foreach ($g['rotulos'] as $j => $rotulo)
                                                <tr>
                                                    <td>{{ $rotulo }}</td>
                                                    @foreach ($g['series'] as $serie)
                                                        @php($v = $serie['valores'][$j])
                                                        <td class="num">{{ $v === null ? '—' : ($g['formato'] === 'moeda' ? 'R$ '.number_format($v, 2, ',', '.') : number_format($v, fmod($v, 1) ? 2 : 0, ',', '.')) }}</td>
                                                    @endforeach
                                                </tr>
                                            @endforeach
                                        </tbody>
                                    </table>
                                </details>
                            </figure>
                        @else
                            <p class="nota">Esta resposta veio com um gráfico que o painel não sabe desenhar.</p>
                        @endif
                    @endif

                    @foreach ($m['avisos'] ?? [] as $aviso)
                        <p class="nota aviso">{{ $aviso }}</p>
                    @endforeach

                    @if (! empty($m['fonte']))
                        <details class="fonte">
                            <summary>Fonte</summary>
                            <ul>
                                @foreach ($m['fonte'] as $f)
                                    <li>
                                        {{ implode(', ', (array) ($f['tabelas'] ?? [])) ?: 'banco do cliente' }}
                                        @isset($f['periodo']) · {{ $f['periodo'] }} @endisset
                                        @if (! empty($f['filtros']) && is_scalar($f['filtros'])) · {{ $f['filtros'] }} @endif
                                    </li>
                                @endforeach
                            </ul>
                        </details>
                    @endif
                @else
                    <div class="texto">{{ $m['texto'] }}</div>
                @endif
            </div>
        @empty
            <p class="vazio">Pergunte sobre produtos, vendas ou estoque. Ex.: "Quais os 5 produtos mais vendidos este mês?"</p>
        @endforelse

        <div class="mensagem assistente pensando" wire:loading wire:target="enviar">Pensando…</div>
    </div>

    <form wire:submit="enviar" class="entrada">
        <textarea wire:model="pergunta" rows="2" maxlength="2000" placeholder="Escreva sua pergunta"
                  x-on:keydown.enter.prevent="if (! $event.shiftKey) $el.form.requestSubmit()"></textarea>
        <button type="submit" wire:loading.attr="disabled" wire:target="enviar">Enviar</button>
    </form>
    @error('pergunta') <p class="erro">{{ $message }}</p> @enderror
</div>
