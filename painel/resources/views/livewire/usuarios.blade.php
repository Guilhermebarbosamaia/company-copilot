<div>
    <h1>Usuários</h1>

    @if (session('aviso')) <p class="ok">{{ session('aviso') }}</p> @endif
    @error('lista') <p class="erro">{{ $message }}</p> @enderror

    <table>
        <thead><tr><th>Nome</th><th>E-mail</th><th>Papel</th><th></th></tr></thead>
        <tbody>
        @foreach ($usuarios as $u)
            <tr wire:key="usuario-{{ $u->id }}">
                <td>{{ $u->name }}</td>
                <td>{{ $u->email }}</td>
                <td>
                    <select wire:change="mudarPapel({{ $u->id }}, $event.target.value)">
                        @foreach ($papeis as $p)
                            <option value="{{ $p->value }}" @selected($u->papel === $p)>{{ $p->rotulo() }}</option>
                        @endforeach
                    </select>
                </td>
                <td>
                    @unless ($u->is(auth()->user()))
                        <button class="secundario" wire:click="remover({{ $u->id }})"
                                wire:confirm="Remover {{ $u->name }}?">Remover</button>
                    @endunless
                </td>
            </tr>
        @endforeach
        </tbody>
    </table>

    <h2>Novo usuário</h2>
    <form wire:submit="criar" class="cartao">
        <label>Nome <input type="text" wire:model="nome"></label>
        @error('nome') <p class="erro">{{ $message }}</p> @enderror
        <label>E-mail <input type="email" wire:model="email"></label>
        @error('email') <p class="erro">{{ $message }}</p> @enderror
        <label>Senha inicial <input type="password" wire:model="senha" autocomplete="new-password"></label>
        @error('senha') <p class="erro">{{ $message }}</p> @enderror
        <label>Papel
            <select wire:model="papel">
                @foreach ($papeis as $p)
                    <option value="{{ $p->value }}">{{ $p->rotulo() }}</option>
                @endforeach
            </select>
        </label>
        <button type="submit">Criar</button>
    </form>
</div>
