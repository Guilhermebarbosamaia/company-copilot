<div class="tela-chat">
<aside class="lateral" aria-label="Conversas">
    <button type="button" class="nova" wire:click="novaConversa">
        <span class="icone" aria-hidden="true">+</span> Nova conversa
    </button>

    <h2 class="titulo-lista">Conversas</h2>
    <ul class="lista-conversas">
        @forelse ($this->conversas as $c)
            <li class="item-conversa {{ $c->id === $conversaId ? 'atual' : '' }}" wire:key="conversa-{{ $c->id }}"
                x-data="{ menu: false }" x-on:click.outside="menu = false" x-on:keydown.escape="menu = false">
                <button type="button" class="abrir" title="{{ $c->titulo }}"
                        @if ($c->id === $conversaId) aria-current="true" @endif
                        wire:click="abrir({{ $c->id }})">@if ($c->canal === 'whatsapp')<span class="canal">WhatsApp</span> @endif{{ $c->titulo }}</button>
                <button type="button" class="tres-pontos" aria-haspopup="menu" x-bind:aria-expanded="menu"
                        aria-label="Opções da conversa “{{ $c->titulo }}”" x-on:click="menu = ! menu">⋯</button>
                <div class="menu-conversa" role="menu" x-show="menu" x-cloak>
                    <button type="button" role="menuitem" class="excluir"
                            wire:click="apagar({{ $c->id }})"
                            wire:confirm="Excluir esta conversa? Ela some do histórico e não dá para recuperar.">Excluir</button>
                </div>
            </li>
        @empty
            <li class="sem-conversas">Suas conversas aparecem aqui.</li>
        @endforelse
    </ul>
</aside>

<div class="chat">
    <div class="topo-chat">
        <h1>{{ $titulo }}</h1>
    </div>
    @if ($aviso) <p class="nota aviso" role="status">{{ $aviso }}</p> @endif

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
</div>
