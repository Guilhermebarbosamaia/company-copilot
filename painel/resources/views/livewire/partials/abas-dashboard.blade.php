<nav class="abas" aria-label="Dashboard">
    @foreach ($abas as $chave => $rotulo)
        <button type="button" wire:click="$set('aba', '{{ $chave }}')"
                @class(['aba', 'atual' => $aba === $chave]) @if ($aba === $chave) aria-current="page" @endif>{{ $rotulo }}</button>
    @endforeach
</nav>
