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
