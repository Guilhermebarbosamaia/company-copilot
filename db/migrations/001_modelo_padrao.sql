-- Modelo de dados padrão do Company Copilot (tabelas de negócio).
-- Um banco por cliente: não há tenant_id. Campos específicos do cliente vão em `extras`.
-- Tabelas do painel (users, sessions, cache, jobs) são do Laravel, não deste diretório.

CREATE TABLE produtos (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo        text NOT NULL UNIQUE,
    nome          text NOT NULL,
    categoria     text,
    unidade       text,
    preco_venda   numeric(14, 2),
    custo         numeric(14, 2),
    ativo         boolean NOT NULL DEFAULT true,
    extras        jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE clientes (
    id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo  text NOT NULL UNIQUE,
    nome    text NOT NULL,
    cidade  text,
    extras  jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE vendedores (
    id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo  text NOT NULL UNIQUE,
    nome    text NOT NULL,
    extras  jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE vendas (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    numero       text NOT NULL UNIQUE,
    data_hora    timestamptz NOT NULL,
    cliente_id   bigint REFERENCES clientes (id),
    vendedor_id  bigint REFERENCES vendedores (id),
    canal        text,
    valor_total  numeric(14, 2) NOT NULL,
    desconto     numeric(14, 2) NOT NULL DEFAULT 0,
    acrescimo    numeric(14, 2) NOT NULL DEFAULT 0,
    status       text NOT NULL DEFAULT 'concluida'
                 CHECK (status IN ('concluida', 'cancelada', 'pendente')),
    extras       jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE itens_venda (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    venda_id        bigint NOT NULL REFERENCES vendas (id),
    produto_id      bigint NOT NULL REFERENCES produtos (id),
    quantidade      numeric(14, 3) NOT NULL,
    preco_unitario  numeric(14, 4) NOT NULL,
    desconto        numeric(14, 2) NOT NULL DEFAULT 0,
    acrescimo       numeric(14, 2) NOT NULL DEFAULT 0,
    extras          jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE estoque (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    produto_id        bigint NOT NULL UNIQUE REFERENCES produtos (id),
    quantidade_atual  numeric(14, 3) NOT NULL,
    estoque_minimo    numeric(14, 3),
    atualizado_em     timestamptz NOT NULL DEFAULT now(),
    extras            jsonb NOT NULL DEFAULT '{}'::jsonb
);

-- Índices das consultas comuns (vendas por período, por produto, por cliente/vendedor).
CREATE INDEX vendas_data_hora_idx     ON vendas (data_hora);
CREATE INDEX vendas_cliente_idx       ON vendas (cliente_id);
CREATE INDEX vendas_vendedor_idx      ON vendas (vendedor_id);
CREATE INDEX itens_venda_venda_idx    ON itens_venda (venda_id);
CREATE INDEX itens_venda_produto_idx  ON itens_venda (produto_id);
CREATE INDEX produtos_categoria_idx   ON produtos (categoria);
