<div class="cartao estreito">
    <h1>Entrar</h1>
    <form wire:submit="entrar">
        <label>E-mail
            <input type="email" wire:model="email" autocomplete="username" autofocus>
        </label>
        @error('email') <p class="erro">{{ $message }}</p> @enderror

        <label>Senha
            <input type="password" wire:model="senha" autocomplete="current-password">
        </label>
        @error('senha') <p class="erro">{{ $message }}</p> @enderror

        <label class="linha"><input type="checkbox" wire:model="lembrar"> Manter conectado</label>

        <button type="submit" wire:loading.attr="disabled">Entrar</button>
    </form>
</div>
