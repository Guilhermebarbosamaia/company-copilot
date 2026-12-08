<?php

namespace App\Servicos;

use RuntimeException;

/** Falha ao falar com o agente. A mensagem já é própria para mostrar ao usuário. */
class AgenteIndisponivel extends RuntimeException {}
