-- Registro das sincronizações dos conectores (RF06): quando rodou, o que entrou e o que deu errado.
-- Uma linha por importação feita. Quando os arquivos não mudaram, o sincronizador só atualiza
-- verificada_em da última linha, em vez de criar uma nova a cada intervalo.
CREATE TABLE sincronizacoes (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conector       text NOT NULL,
    origem         text NOT NULL,
    iniciada_em    timestamptz NOT NULL,
    terminada_em   timestamptz NOT NULL,
    verificada_em  timestamptz NOT NULL,
    assinatura     text,
    status         text NOT NULL CHECK (status IN ('ok', 'com_rejeicoes', 'erro')),
    inseridas      integer NOT NULL DEFAULT 0,
    atualizadas    integer NOT NULL DEFAULT 0,
    rejeitadas     integer NOT NULL DEFAULT 0,
    detalhes       text NOT NULL DEFAULT '',
    extras         jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX sincronizacoes_conector_origem_idx ON sincronizacoes (conector, origem, id DESC);

-- O agente lê (pode responder "quando os dados foram atualizados?"); o conector registra.
GRANT SELECT ON sincronizacoes TO copilot_agente;
GRANT SELECT, INSERT, UPDATE ON sincronizacoes TO copilot_conector;
GRANT USAGE, SELECT ON SEQUENCE sincronizacoes_id_seq TO copilot_conector;
