{{-- Gráfico Chart.js + tabela "Ver dados". $g vem de App\Servicos\GraficoChartJs::configurar(). Usado no chat e no dashboard. --}}
@props(['g'])
<figure {{ $attributes->merge(['class' => 'grafico']) }}>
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
