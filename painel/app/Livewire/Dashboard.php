<?php

namespace App\Livewire;

use App\Servicos\Dashboard\EstoqueDashboard;
use App\Servicos\Dashboard\Periodo;
use App\Servicos\Dashboard\ProdutosDashboard;
use App\Servicos\Dashboard\VendasDashboard;
use App\Servicos\GraficoChartJs;
use Carbon\CarbonImmutable;
use Illuminate\Database\QueryException;
use Illuminate\Support\Facades\Validator;
use Livewire\Attributes\Layout;
use Livewire\Attributes\Title;
use Livewire\Attributes\Url;
use Livewire\Component;

/**
 * Dashboard fixo (RF05), para dono e equipe, em abas. SQL direto, sem IA.
 *  - Vendas (M7): indicadores do período, comparação com o período anterior,
 *    faturamento por dia, por canal e por vendedor (VendasDashboard).
 *  - Estoque (M8): posição atual; abaixo do mínimo, zerados e parados (EstoqueDashboard).
 *  - Produtos (M9): mais e menos vendidos do período e margem, onde há custo (ProdutosDashboard).
 */
#[Layout('layouts.app')]
#[Title('Dashboard')]
class Dashboard extends Component
{
    public const MAX_DIAS = 366;

    public const ABAS = ['vendas' => 'Vendas', 'produtos' => 'Produtos', 'estoque' => 'Estoque'];

    #[Url]
    public string $aba = 'vendas';

    /** Estoque: dias sem venda para um produto contar como parado. */
    #[Url]
    public int $parado = 60;

    #[Url]
    public string $periodo = 'este_mes';

    #[Url]
    public string $inicio = '';

    #[Url]
    public string $fim = '';

    /** Ao escolher "intervalo", começa do período que estava na tela. */
    public function updatingPeriodo(string $novo): void
    {
        if ($novo === 'intervalo' && $this->periodo !== 'intervalo') {
            $atual = Periodo::predefinido(isset(Periodo::PREDEFINIDOS[$this->periodo]) ? $this->periodo : 'este_mes', $this->hoje());
            $this->inicio = $atual->inicio->toDateString();
            $this->fim = $atual->fim->toDateString();
        }
    }

    public function render()
    {
        return match ($this->aba) {
            'estoque' => $this->renderEstoque(app(EstoqueDashboard::class)),
            'produtos' => $this->renderProdutos(app(ProdutosDashboard::class)),
            default => $this->renderVendas(app(VendasDashboard::class)),
        };
    }

    private function renderProdutos(ProdutosDashboard $produtos)
    {
        $periodo = $this->periodoEscolhido();
        $dados = null;
        $erro = null;

        if ($periodo) {
            try {
                $dados = $produtos->resumo($periodo, $this->hoje());
            } catch (QueryException $e) {
                report($e);
                $erro = 'Não consegui ler os dados de produtos agora. Tente de novo em instantes.';
            }
        }

        $grafico = $dados && $dados['mais_vendidos'] ? GraficoChartJs::configurar([
            'tipo' => 'barras',
            'eixos' => ['x' => 'produto', 'y' => 'quantidade'],
            'series' => ['quantidade'],
            'dados' => array_map(fn ($p) => ['rotulo' => $p['nome'], 'quantidade' => $p['quantidade']], $dados['mais_vendidos']),
        ]) : null;

        return view('livewire.dashboard-produtos', [
            'abas' => self::ABAS,
            'opcoes' => Periodo::PREDEFINIDOS + ['intervalo' => 'Intervalo'],
            'dados' => $dados,
            'erro' => $erro,
            'grafico' => $grafico,
            'chave' => $periodo ? $periodo->inicio->toDateString().'_'.$periodo->fim->toDateString() : '',
        ]);
    }

    private function renderEstoque(EstoqueDashboard $estoque)
    {
        if (! in_array($this->parado, EstoqueDashboard::DIAS_PARADO, true)) {
            $this->parado = 60;
        }
        $dados = null;
        $erro = null;
        try {
            $dados = $estoque->resumo($this->hoje(), $this->parado);
        } catch (QueryException $e) {
            report($e);
            $erro = 'Não consegui ler os dados de estoque agora. Tente de novo em instantes.';
        }

        $grafico = $dados && $dados['abaixo'] ? GraficoChartJs::configurar([
            'tipo' => 'barras',
            'eixos' => ['x' => 'produto', 'y' => 'quantidade'],
            'series' => ['quantidade_atual', 'estoque_minimo'],
            'dados' => array_map(fn ($p) => ['rotulo' => $p['nome'], 'quantidade_atual' => $p['atual'], 'estoque_minimo' => $p['minimo']], $dados['abaixo']),
        ]) : null;

        return view('livewire.dashboard-estoque', [
            'abas' => self::ABAS,
            'opcoesParado' => EstoqueDashboard::DIAS_PARADO,
            'dados' => $dados,
            'erro' => $erro,
            'grafico' => $grafico,
        ]);
    }

    private function renderVendas(VendasDashboard $vendas)
    {
        $this->aba = 'vendas';
        $periodo = $this->periodoEscolhido();
        $dados = null;
        $erro = null;

        if ($periodo) {
            try {
                $dados = $vendas->resumo($periodo, $this->hoje());
            } catch (QueryException $e) {
                report($e);
                $erro = 'Não consegui ler os dados de vendas agora. Tente de novo em instantes.';
            }
        }

        return view('livewire.dashboard-vendas', [
            'abas' => self::ABAS,
            'opcoes' => Periodo::PREDEFINIDOS + ['intervalo' => 'Intervalo'],
            'dados' => $dados,
            'erro' => $erro,
            'graficos' => $dados && $dados['vendas'] ? $this->graficos($dados) : [],
            // Chave dos gráficos: muda com o período para o Livewire trocar o canvas (wire:ignore).
            'chave' => $periodo ? $periodo->inicio->toDateString().'_'.$periodo->fim->toDateString() : '',
        ]);
    }

    private function periodoEscolhido(): ?Periodo
    {
        if ($this->periodo !== 'intervalo') {
            return Periodo::predefinido(isset(Periodo::PREDEFINIDOS[$this->periodo]) ? $this->periodo : 'este_mes', $this->hoje());
        }

        $validador = Validator::make(
            ['inicio' => $this->inicio, 'fim' => $this->fim],
            ['inicio' => 'required|date_format:Y-m-d', 'fim' => 'required|date_format:Y-m-d|after_or_equal:inicio'],
            [
                'inicio.required' => 'Escolha a data de início.',
                'fim.required' => 'Escolha a data de fim.',
                '*.date_format' => 'Data inválida.',
                'fim.after_or_equal' => 'O fim precisa ser depois do início.',
            ],
        );
        if ($validador->fails()) {
            $this->setErrorBag($validador->errors());

            return null;
        }

        $periodo = Periodo::intervalo($this->inicio, $this->fim);
        if ($periodo->dias() > self::MAX_DIAS) {
            $this->addError('fim', 'O intervalo pode ter até '.self::MAX_DIAS.' dias.');

            return null;
        }
        $this->resetErrorBag();

        return $periodo;
    }

    /** Specs no mesmo formato do agente, desenhadas pelo mesmo GraficoChartJs do chat. */
    private function graficos(array $dados): array
    {
        $spec = fn (string $tipo, string $x, array $pontos) => GraficoChartJs::configurar([
            'tipo' => $tipo,
            'eixos' => ['x' => $x, 'y' => 'faturamento'],
            'series' => ['faturamento'],
            'dados' => $pontos,
        ]);

        return [
            'dia' => $spec('linha', 'dia', array_map(fn ($d) => ['rotulo' => $d['dia'], 'faturamento' => $d['faturamento']], $dados['por_dia'])),
            'canal' => $spec('barras', 'canal', array_map(fn ($d) => ['rotulo' => $d['nome'], 'faturamento' => $d['faturamento']], $dados['por_canal'])),
            'vendedor' => $spec('barras', 'vendedor', array_map(fn ($d) => ['rotulo' => $d['nome'], 'faturamento' => $d['faturamento']], $dados['por_vendedor'])),
        ];
    }

    private function hoje(): CarbonImmutable
    {
        return CarbonImmutable::now(config('database.connections.negocio.timezone'))->startOfDay();
    }
}
