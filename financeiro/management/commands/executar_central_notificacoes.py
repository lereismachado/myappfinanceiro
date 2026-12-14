import logging
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.utils import timezone

from financeiro.services.notificacoes import executar_ciclo_notificacoes, tipos_notificacoes_habilitados


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Executa o agendador da central de notificacoes financeiras."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Verifica o agendamento apenas uma vez.")
        parser.add_argument(
            "--forcar",
            action="store_true",
            help="Reprocessa imediatamente a data atual, mesmo que ja tenha sido concluida.",
        )

    def handle(self, *args, **options):
        if options["forcar"] and not options["once"]:
            raise CommandError("Use --forcar junto com --once para evitar reprocessamento continuo.")

        while True:
            agora = timezone.now()
            falha = None
            for tipo in tipos_notificacoes_habilitados():
                try:
                    execucao = executar_ciclo_notificacoes(agora=agora, forcar=options["forcar"], tipo=tipo)
                    if execucao:
                        self.stdout.write(
                            "Central processada: "
                            f"tipo={execucao.tipo}, data={execucao.data_referencia}, "
                            f"status={execucao.status}, usuarios={execucao.usuarios_processados}, "
                            f"criadas={execucao.notificacoes_criadas}, "
                            f"atualizadas={execucao.notificacoes_atualizadas}, "
                            f"arquivadas={execucao.notificacoes_arquivadas}, erros={len(execucao.erros)}."
                        )
                except DatabaseError as exc:
                    logger.error("Falha de banco na rotina %s: %s", tipo, type(exc).__name__)
                    falha = exc
                except Exception as exc:
                    logger.error("Falha técnica na rotina %s: %s", tipo, type(exc).__name__)
                    falha = exc

            if options["once"]:
                if falha:
                    raise CommandError("Uma ou mais rotinas da central de notificações falharam.") from falha
                return
            time.sleep(settings.CENTRAL_NOTIFICACOES_INTERVALO_VERIFICACAO)
