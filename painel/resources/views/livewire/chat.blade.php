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
                            <x-grafico :g="$g" />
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
