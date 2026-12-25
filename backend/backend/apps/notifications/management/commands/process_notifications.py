import time
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections, DatabaseError
from apps.notifications.services import process_batch

class Command(BaseCommand):
    help='Deliver committed booking and complaint events to the persistent notification inbox.'
    def add_arguments(self,parser):
        parser.add_argument('--once',action='store_true',help='Process one bounded batch then exit.')
        parser.add_argument('--interval',type=float,default=2.0,help='Polling seconds (default 2).')
        parser.add_argument('--limit',type=int,default=100,help='Maximum ready events per source per batch.')
    def handle(self,*args,**options):
        limit,interval=options['limit'],options['interval']
        if not 1<=limit<=1000 or not 0.2<=interval<=60:
            raise CommandError('Use --limit 1..1000 and --interval 0.2..60.')
        while True:
            try:
                close_old_connections()
                processed,failed=process_batch(limit)
                if processed or failed or options['once']:
                    self.stdout.write(f'Processed {processed} events; {failed} failed.')
                if options['once']:
                    if failed: raise CommandError('Some events failed; they remain pending for retry.')
                    return
            except DatabaseError as exc:
                if options['once']: raise CommandError('Notification database unavailable.') from exc
                self.stderr.write('Notification database unavailable; retrying.')
            finally:
                close_old_connections()
            time.sleep(interval)
