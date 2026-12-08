-- Papéis de banco do Company Copilot.
--   copilot_agente:   só leitura (o agente nunca escreve).
--   copilot_conector: lê e grava (INSERT/UPDATE), sem DELETE e sem DDL.
-- Os papéis nascem sem LOGIN e sem senha; o db/migrar.py ativa o login quando
-- AGENTE_DB_PASSWORD / CONECTOR_DB_PASSWORD estão definidas.
-- Toda tabela de negócio nova precisa receber os GRANTs abaixo na própria migration.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'copilot_agente') THEN
        CREATE ROLE copilot_agente NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'copilot_conector') THEN
        CREATE ROLE copilot_conector NOLOGIN;
    END IF;
END
$$;

-- Ninguém além do dono cria objetos no schema.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO copilot_agente, copilot_conector;

GRANT SELECT
    ON produtos, clientes, vendedores, vendas, itens_venda, estoque
    TO copilot_agente;

GRANT SELECT, INSERT, UPDATE
    ON produtos, clientes, vendedores, vendas, itens_venda, estoque
    TO copilot_conector;

GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO copilot_conector;

-- Defesa extra para conexões feitas com login do agente.
ALTER ROLE copilot_agente SET default_transaction_read_only = on;
ALTER ROLE copilot_agente SET statement_timeout = '5s';
